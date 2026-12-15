"""Explainable policy helpers for optional selective reranking in AdaptiveSearcher."""
from __future__ import annotations

from typing import Literal

from pydantic import Field, model_validator

from src.retrieval.recovery import RecoveryConfig, evidence_state
from src.retrieval.tracing import TraceModel


class SelectiveRerankingConfig(TraceModel):
    schema_version: Literal["1.0"] = "1.0"
    min_candidates: int = Field(default=5, ge=1, le=100)
    max_candidates: int = Field(default=20, ge=1, le=100)
    strong_coverage: float = Field(default=1, ge=0, le=1)
    strong_agreement: float = Field(default=.8, ge=0, le=1)
    strong_margin: float = Field(default=.15, ge=0, le=1)
    max_pair_tokens: int = Field(default=1024, ge=1, le=8192)
    total_pair_tokens: int = Field(default=8192, ge=1, le=131072)
    max_truncated_fraction: float = Field(default=0, ge=0, le=1)
    max_leader_demotion: int = Field(default=3, ge=0, le=100)
    latency_budget_ms: int = Field(default=500, ge=1, le=30000)

    @model_validator(mode="after")
    def coherent(self):
        if self.min_candidates > self.max_candidates:
            raise ValueError("minimum rerank pool exceeds maximum")
        return self


def ranking_margins(rankings: dict[str, list[dict]]) -> dict[str, float | None]:
    margins = {}
    for stage, rows in rankings.items():
        if len(rows) < 2:
            margins[stage] = None
        else:
            first, second = (float(row["score"]) for row in rows[:2])
            margins[stage] = max(0, first-second)/(abs(first)+abs(second)+1e-12)
    return margins


def candidate_budget(query, labels, rankings, results, signals, top_k, hard_limit, config):
    margins = ranking_margins(rankings)
    state = evidence_state(query, results[:top_k], RecoveryConfig(), weak=False)
    agreement = signals["ranking_agreement"]
    coverage = state["lexical_coverage"]
    strong = (
        bool(results) and coverage is not None and coverage >= config.strong_coverage
        and not state["reasons"]
        and not ({"code", "ambiguous", "error"} & set(labels))
        and bool(margins) and all(value is not None and value >= config.strong_margin
                                  for value in margins.values())
        and (len(rankings) == 1 or (agreement is not None
                                   and agreement >= config.strong_agreement))
    )
    detail = {"relative_leading_margins": margins, "strong_initial_evidence": strong,
              "query_coverage": coverage, "ranking_agreement": agreement,
              "failure_flags": state["reasons"], "heuristic_only": True}
    if strong:
        return 0, "strong_initial_retrieval", detail
    uncertain = (bool(state["reasons"]) or bool({"code", "ambiguous", "error"} & set(labels))
                 or agreement is None or agreement < config.strong_agreement)
    target = config.max_candidates if uncertain else config.min_candidates
    limit = min(max(top_k, target), hard_limit, config.max_candidates, len(results))
    return limit, "uncertain_or_query_dependent" if uncertain else "small_confirmation_pool", detail


def harmful_reranking(query, original, ranked, top_k, config) -> str | None:
    before = evidence_state(query, original[:top_k], RecoveryConfig(), weak=False)
    after = evidence_state(query, ranked[:top_k], RecoveryConfig(), weak=False)
    if not before["matched_terms"] <= after["matched_terms"]:
        return "lost_query_term_coverage"
    if not set(after["missing"]) <= set(before["missing"]):
        return "lost_technical_identifier"
    if not set(after["conflicts"]) <= set(before["conflicts"]):
        return "introduced_conflicting_values"
    if not set(after["incomplete"]) <= set(before["incomplete"]):
        return "lost_clause_coverage"
    positions = {row["chunk_id"]: rank for rank, row in enumerate(ranked)}
    if original and (
        positions.get(original[0]["chunk_id"], len(ranked)) > config.max_leader_demotion
    ):
        return "leader_demotion_limit"
    return None
