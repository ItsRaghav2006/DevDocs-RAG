"""Transparent opt-in retrieval routing with bounded escalation and failure fallback."""
from __future__ import annotations

import math
import re
from copy import deepcopy
from statistics import mean
from time import perf_counter, process_time
from typing import Literal

from pydantic import ConfigDict, Field, model_validator

from src.retrieval.context import lexical_coverage
from src.retrieval.fusion import reciprocal_rank_fusion
from src.retrieval.hybrid_search import HybridSearcher, HybridSearchResponse
from src.retrieval.recovery import (
    RecoveryConfig,
    RecoveryDeadlineExceeded,
    evidence_improved,
    evidence_state,
    query_fingerprint,
    reformulations,
    technical_identifiers,
    within_deadline,
)
from src.retrieval.resources import record_resources, synchronous_inference
from src.retrieval.selective_reranking import (
    SelectiveRerankingConfig,
    candidate_budget,
    harmful_reranking,
    ranking_margins,
)
from src.retrieval.tracing import (
    AdaptiveRouting,
    RecoveryAttempt,
    RecoveryTrace,
    RetrievalTrace,
    RoutingDecision,
    RoutingResources,
    SelectiveRerankingTrace,
    TraceModel,
)

Route = Literal["bm25", "dense", "hybrid", "reranked"]
PRIORITY = ("error", "code", "identifier", "ambiguous", "conceptual", "generic")


class QueryAnalysis(TraceModel):
    labels: list[str]
    word_count: int
    identifier_count: int


def analyze_query(query: str) -> QueryAnalysis:
    if not isinstance(query, str) or not query.strip():
        raise ValueError("query must be a nonempty string")
    words = re.findall(r"\w+", query)
    identifiers = technical_identifiers(query, quoted=False)
    labels = set()
    if re.search(r"traceback|exception|\berror\b|\bfailed\b|\b[45]\d\d\b", query, re.I):
        labels.add("error")
    if re.search(r"```|\b(def |class |SELECT |import |return )|\w+\([^)]*\)|[{};]", query):
        labels.add("code")
    if identifiers or re.search(r"`[^`]+`", query):
        labels.add("identifier")
    if re.search(r"\b(why|explain|concept|difference|what is|how does)\b", query, re.I):
        labels.add("conceptual")
    if len(words) < 3 or re.search(r"\b(this|that|it|something)\b", query, re.I):
        labels.add("ambiguous")
    if not labels:
        labels.add("generic")
    return QueryAnalysis(labels=[label for label in PRIORITY if label in labels],
                         word_count=len(words), identifier_count=len(identifiers))


class PolicyRefinement(TraceModel):
    """Opt-in hybrid-first policy; admission estimates are not latency guarantees."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, frozen=True)
    schema_version: Literal["1.0"] = "1.0"
    estimated_pair_ms: float = Field(default=200, gt=0, le=60_000)


class AdaptiveConfig(TraceModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, frozen=True)
    schema_version: Literal["1.0"] = "1.0"
    category_routes: dict[str, Route] = Field(default_factory=lambda: {
        "error": "bm25", "identifier": "bm25", "code": "hybrid",
        "conceptual": "dense", "ambiguous": "hybrid", "generic": "hybrid",
    })
    initial_limit: int = Field(default=20, ge=1, le=1000)
    candidate_limit: int = Field(default=50, ge=1, le=1000)
    rerank_limit: int = Field(default=30, ge=1, le=1000)
    max_total_candidates: int = Field(default=100, ge=1, le=2000)
    max_stage_calls: int = Field(default=3, ge=1, le=7)
    min_candidates: int = Field(default=3, ge=1)
    min_lexical_coverage: float = Field(default=.2, ge=0, le=1)
    disagreement_threshold: float = Field(default=.25, ge=0, le=1)
    rrf_k: int = Field(default=60, gt=0)
    escalate: bool = True
    selective_reranking: bool = True
    failure_fallback: bool = True
    recovery: RecoveryConfig | None = None
    reranking_policy: SelectiveRerankingConfig | None = None
    refinement: PolicyRefinement | None = None

    @model_validator(mode="after")
    def coherent(self):
        if (set(self.category_routes) != set(PRIORITY)
                or self.initial_limit > self.candidate_limit
                or self.candidate_limit > self.max_total_candidates
                or self.rerank_limit > self.max_total_candidates
                or (self.recovery is None and self.max_stage_calls > 3)):
            raise ValueError("inconsistent routing categories or candidate budgets")
        if self.refinement is not None and (
            self.max_stage_calls < 2 or self.max_total_candidates < 2*self.candidate_limit
        ):
            raise ValueError("hybrid-first refinement requires two full retrieval budgets")
        return self


class AdaptiveRetrievalError(RuntimeError):
    """No retrieval stage succeeded; no fabricated results are returned."""


def retrieval_signals(query: str, rankings: dict[str, list[dict]], results: list[dict]) -> dict:
    distributions = {}
    for stage, rows in rankings.items():
        values = [float(row["score"]) for row in rows]
        distributions[stage] = {"count": len(values), "min": min(values) if values else None,
                                "max": max(values) if values else None,
                                "mean": mean(values) if values else None}
    a = {r["chunk_id"]: i for i, r in enumerate(rankings.get("dense", []), 1)}
    b = {r["chunk_id"]: i for i, r in enumerate(rankings.get("bm25", []), 1)}
    shared, union = a.keys() & b.keys(), a.keys() | b.keys()
    comparable = "dense" in rankings and "bm25" in rankings
    return {
        "heuristic_only": True, "score_distributions": distributions,
        "candidate_overlap": len(shared)/len(union) if comparable and union else None,
        "ranking_agreement": mean(1-abs(a[k]-b[k])/max(len(a), len(b), 1)
                                  for k in shared) if comparable and shared else None,
        "lexical_evidence_coverage": lexical_coverage(query, results),
        "candidate_count": len(results), "empty_evidence": not results,
        "score_flat": any(len(rows) > 1 and len({r["score"] for r in rows}) == 1
                          for rows in rankings.values()),
    }


class AdaptiveSearcher:
    def __init__(self, vector_searcher, bm25_searcher, reranker=None,
                 config: AdaptiveConfig | None = None):
        self.searchers = {"dense": vector_searcher, "bm25": bm25_searcher}
        self.reranker = reranker
        self.config = (config or AdaptiveConfig()).model_copy(deep=True)
        self.last_routing: AdaptiveRouting | None = None

    def search(self, query: str, top_k: int = 5, *,
               trace: RetrievalTrace | None = None) -> HybridSearchResponse:
        self.last_routing = None
        if top_k <= 0:
            raise ValueError("top_k must be positive")
        started, cpu = perf_counter(), process_time()
        config = self.config
        refinement = config.refinement
        if refinement is not None and top_k > config.candidate_limit:
            raise ValueError("top_k exceeds the refined candidate depth")
        recovery = config.recovery
        if recovery is not None and isinstance(query, str) and len(query) > 10_000:
            raise ValueError("recovery query exceeds the character limit")
        analysis = analyze_query(query)
        deadline = (started + recovery.latency_budget_ms / 1000
                    if recovery is not None and refinement is None else None)
        runtimes = {id(runtime): runtime for component in (
            getattr(self.searchers["dense"], "embedder", None), self.reranker
        ) if (runtime := getattr(component, "resources", None)) is not None}
        before_resources = {key: runtime.snapshot()["consumption"]
                            for key, runtime in runtimes.items()} if refinement else {}
        rankings, timings, decisions = {}, {}, []
        calls, candidate_count, requested_count, reranked_count = 0, 0, 0, 0
        call_overrun_ms = 0.0
        failed, attempted = set(), set()
        seen_queries: set[tuple[str, str]] = set()

        def run_call(operation, call_deadline=None):
            nonlocal call_overrun_ms
            effective = deadline
            if call_deadline is not None:
                effective = (min(effective, call_deadline)
                             if effective is not None else call_deadline)
            if refinement is None:
                return operation() if effective is None else within_deadline(operation, effective)
            if effective is not None and perf_counter() >= effective:
                raise RecoveryDeadlineExceeded
            try:
                with synchronous_inference():
                    value = operation()
            finally:
                if effective is not None:
                    call_overrun_ms = max(call_overrun_ms,
                                          max(0, perf_counter()-effective)*1000)
            if effective is not None and perf_counter() >= effective:
                raise RecoveryDeadlineExceeded
            return value

        def decision(action, reason, stage=None):
            decisions.append(RoutingDecision(action=action, reason=reason, stage=stage))

        def validate(rows, against=()):
            ids = [r["chunk_id"] for r in rows]
            if (len(ids) != len(set(ids)) or any(not isinstance(key, str) or not key for key in ids)
                    or any(not isinstance(r.get("text"), str) or not r["text"].strip()
                           or not isinstance(r.get("doc_id"), str) or not r["doc_id"]
                           or not math.isfinite(float(r["score"])) for r in rows)):
                raise ValueError("invalid candidate records")
            existing = {row["chunk_id"]: row for row in against}
            if any(row["chunk_id"] in existing and (
                row["doc_id"] != existing[row["chunk_id"]]["doc_id"]
                or row["text"] != existing[row["chunk_id"]]["text"]
            ) for row in rows):
                raise ValueError("retrievers disagree on candidate identity/content")

        def retrieve(stage, limit):
            nonlocal calls, candidate_count, requested_count
            if stage in attempted:
                return
            remaining = config.max_total_candidates - (
                requested_count if recovery is not None else candidate_count
            )
            if deadline is not None and perf_counter() >= deadline:
                decision("budget", "latency_deadline", stage)
                return
            if calls >= config.max_stage_calls or remaining <= 0:
                decision("budget", "retrieval_call_or_candidate_budget", stage)
                return
            attempted.add(stage)
            if recovery is not None:
                seen_queries.add((stage, query_fingerprint(query)))
            calls += 1
            limit = min(limit, remaining)
            requested_count += limit
            mark = perf_counter()
            try:
                if self.searchers[stage] is None:
                    raise RuntimeError("retriever unavailable")
                rows = run_call(
                    lambda: HybridSearcher._metadata(self.searchers[stage].search(query, limit))
                )
                candidate_count += len(rows)
                if len(rows) > limit:
                    raise ValueError("backend exceeded candidate budget")
                validate(rows, (row for ranking in rankings.values() for row in ranking))
                rankings[stage] = rows
                if trace is not None:
                    trace.record(stage, rows, (perf_counter()-mark)*1000)
            except Exception as error:
                failed.add(stage)
                decision("fallback", type(error).__name__, stage)
            finally:
                timings[stage] = (perf_counter()-mark)*1000

        def fused():
            if len(rankings) == 2:
                return reciprocal_rank_fusion([rankings["dense"], rankings["bm25"]], config.rrf_k)
            return next(iter(rankings.values()), [])

        route = "hybrid" if refinement else config.category_routes[analysis.labels[0]]
        decision("route", "hybrid_first" if refinement else "category:"+analysis.labels[0], route)
        stages = [route] if route in {"bm25", "dense"} else ["dense", "bm25"]
        for stage in stages:
            retrieve(stage, config.candidate_limit if refinement else config.initial_limit)
        results = fused()
        signals = retrieval_signals(query, rankings, results)
        def insufficient(observed, minimum):
            return (observed["candidate_count"] < minimum or observed["score_flat"]
                    or (observed["lexical_evidence_coverage"] is not None
                        and observed["lexical_evidence_coverage"] < config.min_lexical_coverage))

        weak = insufficient(signals, config.min_candidates)
        initial_weak = weak
        if (weak and config.escalate) or (failed and config.failure_fallback):
            decision("escalate", "stage_failure" if failed else "insufficient_evidence_heuristic")
            for stage in ("dense", "bm25"):
                if stage not in attempted:
                    retrieve(stage, config.candidate_limit)
        mark = perf_counter()
        results = fused()
        timings["fusion"] = (perf_counter()-mark)*1000
        signals = retrieval_signals(query, rankings, results)
        if trace is not None and len(rankings) == 2:
            trace.record("rrf", results, timings["fusion"], rankings=rankings, rrf_k=config.rrf_k)
        if refinement is not None:
            timings["baseline"] = (perf_counter()-started)*1000
            if recovery is not None:
                deadline = perf_counter() + recovery.latency_budget_ms / 1000
        weak = insufficient(signals, config.min_candidates)
        overlap = signals["candidate_overlap"]
        rerank = route == "reranked" or (config.selective_reranking and (
            weak or "ambiguous" in analysis.labels or "code" in analysis.labels
            or (overlap is not None and overlap < config.disagreement_threshold)))
        smart = config.reranking_policy or (
            SelectiveRerankingConfig() if refinement and config.selective_reranking else None
        )
        smart_report = None
        smart_started = perf_counter()
        smart_deadline = smart_started + smart.latency_budget_ms / 1000 if smart else None
        pool_limit = config.rerank_limit
        if smart is not None:
            pool_limit, reason, detail = candidate_budget(
                query, analysis.labels, rankings, results, signals, top_k,
                config.rerank_limit, smart
            )
            rerank = pool_limit > 0
            smart_report = SelectiveRerankingTrace(
                outcome="bypass", reason=reason, candidate_budget=pool_limit, signals=detail
            )
            decision("selective_rerank_plan", reason, "cross_encoder")
        if refinement is not None:
            output_weak = insufficient(
                retrieval_signals(query, rankings, results[:top_k]),
                min(config.min_candidates, top_k),
            )
            state = evidence_state(query, results[:top_k], recovery or RecoveryConfig(),
                                   weak=output_weak)
            needs_rerank = bool(set(state["reasons"]) & {
                "empty", "weak", "missing_technical_identifiers", "incomplete_clause_coverage",
            }) and not state["conflicts"]
            if not needs_rerank or smart is None:
                rerank = False
                decision("skip", "hybrid_evidence_proxy_met" if not state["reasons"]
                         else "no_safe_rerank_escalation", "cross_encoder")
                if smart_report is not None:
                    smart_report.reason = decisions[-1].reason
            elif rerank:
                available_ms = max(0, min(
                    value for value in (deadline, smart_deadline) if value is not None
                )-perf_counter())*1000
                if pool_limit * refinement.estimated_pair_ms > available_ms:
                    rerank = False
                    decision("skip", "predicted_cost_exceeds_budget", "cross_encoder")
                    smart_report.reason = "predicted_cost_exceeds_budget"
        if (recovery is not None and rerank and calls == config.max_stage_calls - 1
                and evidence_state(query, results[:top_k], recovery, weak=weak)["reasons"]):
            decision("skip", "reserve_recovery_call", "cross_encoder")
            rerank = False
            if smart_report is not None:
                smart_report.reason = "reserve_recovery_call"
        if rerank and results and self.reranker is not None:
            if deadline is not None and perf_counter() >= deadline:
                decision("budget", "latency_deadline", "cross_encoder")
                if smart_report is not None:
                    smart_report.reason = "latency_deadline"
            elif calls < config.max_stage_calls:
                pool = results[:pool_limit]
                mark = perf_counter()
                try:
                    if smart is not None:
                        runtime = getattr(self.reranker, "resources", None)
                        if runtime is not None:
                            consumption = runtime.snapshot()["consumption"]
                            if consumption["active"] >= runtime.config.max_concurrency:
                                raise ValueError("inference_capacity_occupied")
                        if not hasattr(self.reranker, "inspect_lengths"):
                            raise ValueError("tokenizer_diagnostics_unavailable")
                        inspect_started = perf_counter()
                        lengths = run_call(
                            lambda: self.reranker.inspect_lengths(query, deepcopy(pool)),
                            smart_deadline,
                        )
                        timings["tokenizer_diagnostics"] = (perf_counter()-inspect_started)*1000
                        if [entry.chunk_id for entry in lengths] != [r["chunk_id"] for r in pool]:
                            raise ValueError("tokenizer_candidate_identity_mismatch")
                        smart_report.lengths = lengths
                        if any(entry.pair_tokens is None or entry.would_truncate is None
                               or entry.model_limit is None
                               for entry in lengths):
                            raise ValueError("tokenizer_limit_unknown")
                        if any(entry.would_truncate != (entry.pair_tokens > entry.model_limit)
                               for entry in lengths):
                            raise ValueError("tokenizer_diagnostics_inconsistent")
                        kept, total = 0, 0
                        for entry in lengths:
                            if (entry.pair_tokens > smart.max_pair_tokens
                                    or total + entry.pair_tokens > smart.total_pair_tokens):
                                break
                            kept += 1
                            total += entry.pair_tokens
                        minimum = max(min(top_k, len(results)),
                                      min(smart.min_candidates, len(results)))
                        if kept < minimum:
                            raise ValueError("candidate_or_token_budget")
                        if sum(entry.would_truncate for entry in lengths[:kept]) / kept > (
                            smart.max_truncated_fraction
                        ):
                            raise ValueError("tokenizer_truncation_risk")
                        pool = pool[:kept]
                        smart_report.candidate_budget = kept
                        smart_report.signals["selected_pair_tokens"] = total
                    calls += 1
                    reranked_count = len(pool)
                    if smart_report is not None:
                        smart_report.attempted = True
                    inputs = deepcopy(pool) if recovery is not None or smart is not None else pool
                    ranked = run_call(lambda: self.reranker.rerank(query, inputs), smart_deadline)
                    validate(ranked)
                    original = {row["chunk_id"]: row for row in pool}
                    if (set(original) != {row["chunk_id"] for row in ranked}
                            or any(row["text"] != original[row["chunk_id"]]["text"]
                                   or row.get("doc_id") != original[row["chunk_id"]].get("doc_id")
                                   for row in ranked)):
                        raise ValueError("reranker changed candidate identity/content")
                    if recovery is not None or smart is not None:
                        ranked = [{**original[row["chunk_id"]], "score": row["score"]}
                                  for row in ranked]
                    if trace is not None:
                        trace.record("cross_encoder", ranked, (perf_counter()-mark)*1000,
                                     previous=pool)
                    harm = (harmful_reranking(query, results, ranked, top_k, smart)
                            if smart else None)
                    if smart_report is not None:
                        smart_report.signals["reranked_relative_margin"] = ranking_margins(
                            {"cross_encoder": ranked}
                        )["cross_encoder"]
                        acceptance_deadline = (min(smart_deadline, deadline)
                                               if deadline is not None else smart_deadline)
                        if perf_counter() >= acceptance_deadline:
                            raise RecoveryDeadlineExceeded
                    if harm is not None:
                        decision("fallback", harm, "cross_encoder")
                        smart_report.outcome, smart_report.reason = "fallback", harm
                    else:
                        decision("rerank", "policy_or_evidence_disagreement", "cross_encoder")
                        if trace is not None:
                            trace.reject(results[len(pool):], "rrf", "rerank_limit")
                        results = ranked
                        if smart_report is not None:
                            smart_report.outcome = "accepted"
                            smart_report.reason = "safeguards_passed"
                except Exception as error:
                    if isinstance(error, ValueError) and smart_report is not None:
                        known = {
                            "inference_capacity_occupied", "tokenizer_diagnostics_unavailable",
                            "tokenizer_candidate_identity_mismatch", "tokenizer_limit_unknown",
                            "tokenizer_diagnostics_inconsistent",
                            "candidate_or_token_budget", "tokenizer_truncation_risk",
                        }
                        reason = str(error) if str(error) in known else type(error).__name__
                    else:
                        reason = type(error).__name__
                    decision("fallback", reason, "cross_encoder")
                    if smart_report is not None:
                        smart_report.outcome = "fallback" if smart_report.attempted else "bypass"
                        smart_report.reason = reason
                timings["rerank"] = (perf_counter()-mark)*1000
            else:
                decision("budget", "reranking_call_budget", "cross_encoder")
                if smart_report is not None:
                    smart_report.reason = "reranking_call_budget"
        elif rerank and results:
            decision("fallback", "reranker_unavailable", "cross_encoder")
            if smart_report is not None:
                smart_report.reason = "reranker_unavailable"
        if smart_report is not None:
            smart_report.latency_ms = (perf_counter()-smart_started)*1000

        recovery_trace = None
        recovered = False
        if recovery is not None:
            mark = perf_counter()
            current = evidence_state(
                query, results[:top_k], recovery,
                weak=insufficient(retrieval_signals(query, rankings, results[:top_k]),
                                  min(config.min_candidates, top_k)),
            )
            initial_failures = list(current["reasons"])
            initial_coverage = current["lexical_coverage"]
            attempt_log: list[RecoveryAttempt] = []
            stop = "evidence_proxy_met" if not initial_failures else "no_novel_query_or_strategy"
            for kind, proposal in reformulations(query, current) if initial_failures else []:
                if kind == "identifiers" or current["missing"]:
                    preferred = ("bm25", "dense")
                else:
                    preferred = sorted(
                        ("dense", "bm25"),
                        key=lambda stage: lexical_coverage(proposal, rankings.get(stage, [])) or 0,
                    )
                for stage in preferred:
                    fingerprint = query_fingerprint(proposal)
                    if (stage, fingerprint) in seen_queries or stage in failed:
                        continue
                    if self.searchers[stage] is None:
                        continue
                    remaining = config.max_total_candidates - requested_count
                    if perf_counter() >= deadline:
                        stop = "latency_budget"
                        break
                    if calls >= config.max_stage_calls or remaining <= 0:
                        stop = "call_or_candidate_budget"
                        break
                    if len(attempt_log) >= recovery.max_attempts:
                        stop = "attempt_budget"
                        break
                    seen_queries.add((stage, fingerprint))
                    limit = min(recovery.per_attempt_candidates, config.candidate_limit, remaining)
                    calls += 1
                    requested_count += limit
                    attempt_start = perf_counter()
                    returned, outcome, reason = 0, "rejected", "no_evidence_improvement"
                    try:
                        rows = run_call(lambda: HybridSearcher._metadata(
                            self.searchers[stage].search(proposal, limit)
                        ))
                        returned = len(rows)
                        candidate_count += returned
                        if returned > limit:
                            raise ValueError("backend exceeded candidate budget")
                        validate(rows, results)
                        merged = reciprocal_rank_fusion([results, rows], config.rrf_k)
                        for variant, proposed in (("fused", merged), ("alternative", rows)):
                            top = proposed[:top_k]
                            proposed_state = evidence_state(
                                query, top, recovery,
                                weak=insufficient(retrieval_signals(query, rankings, top),
                                                  min(config.min_candidates, top_k)),
                            )
                            # A narrower list cannot resolve contradictory evidence already seen.
                            if current["conflicts"]:
                                proposed_state["conflicts"] = sorted(
                                    set(current["conflicts"]) | set(proposed_state["conflicts"])
                                )
                                if "conflicting_identifier_values" not in proposed_state["reasons"]:
                                    proposed_state["reasons"].append("conflicting_identifier_values")
                            if perf_counter() >= deadline:
                                stop = reason = "latency_budget"
                                break
                            if evidence_improved(current, proposed_state):
                                results, current, recovered = proposed, proposed_state, True
                                outcome, reason = "accepted", f"original_query_{variant}_improved"
                                break
                        if trace is not None:
                            trace.record(f"recovery_{len(attempt_log)+1}_{stage}", rows,
                                         (perf_counter()-attempt_start)*1000)
                    except Exception as error:
                        failed.add(stage)
                        outcome, reason = "failed", type(error).__name__
                        if perf_counter() >= deadline:
                            stop = "latency_budget"
                    attempt_log.append(RecoveryAttempt(
                        reformulation=kind, query_fingerprint=fingerprint, strategy=stage,
                        outcome=outcome, reason=reason, requested_candidates=limit,
                        returned_candidates=returned,
                        latency_ms=(perf_counter()-attempt_start)*1000,
                    ))
                    decision("recovery_" + outcome, reason, stage)
                    if not current["reasons"]:
                        stop = "evidence_proxy_met"
                    if stop != "no_novel_query_or_strategy":
                        break
                if stop != "no_novel_query_or_strategy":
                    break
            if current["reasons"] and perf_counter() >= deadline:
                stop = "latency_budget"
            recovery_trace = RecoveryTrace(
                initial_failures=initial_failures, unresolved_reasons=current["reasons"],
                initial_lexical_coverage=initial_coverage,
                final_lexical_coverage=current["lexical_coverage"],
                attempts=attempt_log, stop_reason=stop,
            )
            timings["recovery"] = (perf_counter()-mark)*1000
            if trace is not None and recovered:
                trace.record("recovery_selected", results[:top_k], timings["recovery"])

        final_reason = "policy_complete" if rankings or recovered else "all_retrieval_stages_failed"
        decision("stop", final_reason)
        signals = retrieval_signals(query, rankings, results[:top_k])
        signals["query_word_count"] = analysis.word_count
        signals["query_identifier_count"] = analysis.identifier_count
        signals["initial_evidence_insufficient"] = initial_weak
        signals["potentially_insufficient"] = insufficient(
            signals, min(config.min_candidates, top_k)) or not results
        if recovery_trace is not None:
            signals["unresolved_evidence"] = bool(recovery_trace.unresolved_reasons)
            signals["potentially_insufficient"] = signals["unresolved_evidence"]
            signals["requested_candidates"] = requested_count
        routing = AdaptiveRouting(labels=analysis.labels, configuration=config.model_dump(),
                                  signals=signals, decisions=decisions, resources=RoutingResources(
                                      stage_calls=calls, candidate_count=candidate_count,
                                      reranked_count=reranked_count,
                                      wall_ms=(perf_counter()-started)*1000,
                                      cpu_ms=(process_time()-cpu)*1000))
        if refinement is not None:
            after = {key: runtime.snapshot()["consumption"] for key, runtime in runtimes.items()}
            routing.resources.inference_wall_ms = sum(
                value["inference_wall_ms"]-before_resources[key]["inference_wall_ms"]
                for key, value in after.items()
            )
            routing.resources.inference_cpu_ms = sum(
                value["process_cpu_ms"]-before_resources[key]["process_cpu_ms"]
                for key, value in after.items()
            )
            routing.resources.active_inference_at_return = sum(v["active"] for v in after.values())
            routing.resources.deadline_overrun_ms = call_overrun_ms
            routing.signals["execution_mode"] = "synchronous_cooperative_deadline"
            routing.signals["result_depth"] = top_k
        self.last_routing = routing
        if trace is not None:
            trace.schema_version = "1.3" if recovery_trace is not None else "1.2"
            if smart_report is not None:
                trace.schema_version = "1.5"
                trace.selective_reranking = smart_report
            if refinement is not None:
                trace.schema_version = "1.6"
            trace.routing = routing
            trace.recovery = recovery_trace
            trace.reject(results[top_k:], "adaptive", "top_k")
            record_resources(trace, getattr(self.searchers["dense"], "embedder", None),
                             self.reranker)
        if not rankings and not recovered:
            raise AdaptiveRetrievalError("All adaptive retrieval stages failed or unavailable")
        timings["total"] = (perf_counter()-started)*1000
        return HybridSearchResponse(results[:top_k], timings)
