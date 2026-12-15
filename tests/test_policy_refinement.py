"""Matched depths, conservative escalation and completed-work accounting fixtures."""
from threading import get_ident
from types import SimpleNamespace

import numpy as np
import pytest

from src.evaluation.baselines import RetrievalBaseline
from src.retrieval.adaptive import AdaptiveConfig, AdaptiveSearcher, PolicyRefinement
from src.retrieval.fusion import reciprocal_rank_fusion
from src.retrieval.reranker import CrossEncoderReranker
from src.retrieval.resources import (
    InferenceConfig,
    InferenceRuntime,
    InferenceTimeout,
    synchronous_inference,
)
from src.retrieval.tracing import CandidateLength, RetrievalTrace


def rows():
    return [{"chunk_id": str(i), "doc_id": str(i), "score": float(10-i),
             "text": f"alpha beta guide {i}"} for i in range(6)]


class Search:
    def __init__(self, results=None):
        self.results = results if results is not None else rows()
        self.calls = []

    def search(self, query, top_k):
        self.calls.append((query, top_k))
        return self.results[:top_k]


def policy(**kwargs):
    return AdaptiveConfig(initial_limit=2, candidate_limit=6, rerank_limit=6,
                          max_total_candidates=14,
                          refinement=kwargs.pop("refinement", PolicyRefinement()), **kwargs)


def test_hybrid_first_uses_full_equal_depth_and_preserves_rrf_for_sufficient_evidence():
    dense, sparse = Search(), Search(list(reversed(rows())))
    ranker = SimpleNamespace(rerank=lambda *_: pytest.fail("unnecessary model work"))
    trace = RetrievalTrace()
    result = AdaptiveSearcher(dense, sparse, ranker, policy()).search(
        "Explain alpha beta", 3, trace=trace)
    assert dense.calls == sparse.calls == [("Explain alpha beta", 6)]
    assert result.results == reciprocal_rank_fusion([dense.results, sparse.results], 60)[:3]
    assert trace.selective_reranking.reason == "hybrid_evidence_proxy_met"
    assert trace.routing.signals["result_depth"] == 3
    assert trace.schema_version == "1.6"
    assert RetrievalTrace.model_validate_json(trace.model_dump_json()) == trace


def test_unavailable_component_keeps_successful_baseline():
    trace = RetrievalTrace()
    result = AdaptiveSearcher(None, Search(), config=policy()).search("alpha beta guide", 2,
                                                                    trace=trace)
    assert result.results == rows()[:2]
    assert any(d.reason == "RuntimeError" for d in trace.routing.decisions)


def test_cost_admission_skips_scoring_and_tokenizer_without_relaxing_safeguards():
    ranker = SimpleNamespace(
        rerank=lambda *_: pytest.fail("unaffordable scoring"),
        inspect_lengths=lambda *_: pytest.fail("unnecessary tokenization"))
    trace = RetrievalTrace()
    AdaptiveSearcher(Search(), Search(), ranker, policy()).search(
        "Explain api.cache", 3, trace=trace)
    assert trace.selective_reranking.reason == "predicted_cost_exceeds_budget"
    assert not trace.selective_reranking.attempted
    assert trace.routing.resources.reranked_count == 0


def test_evidence_outside_returned_window_cannot_mask_weak_output():
    records = rows()
    for row in records[:2]:
        row["text"] = "unrelated passage " + row["chunk_id"]
    trace = RetrievalTrace()
    AdaptiveSearcher(Search(records), Search(records), config=policy()).search(
        "alpha beta guide", 2, trace=trace)
    assert trace.selective_reranking.reason == "predicted_cost_exceeds_budget"
    assert trace.routing.signals["potentially_insufficient"] is True


def test_recovery_requires_real_proxy_improvement_and_keeps_unresolved_evidence():
    query = "Explain api.cache"
    original = {**rows()[0], "text": "unrelated"}
    recovered = {**rows()[1], "text": query}
    class Recover(Search):
        def search(self, proposal, top_k):
            self.calls.append((proposal, top_k))
            return [recovered] if proposal == "api.cache" else [original]
    trace = RetrievalTrace()
    config = policy(recovery={}, max_stage_calls=4, selective_reranking=False)
    result = AdaptiveSearcher(Recover(), Recover(), config=config).search(query, 1, trace=trace)
    assert result.results[0]["chunk_id"] == recovered["chunk_id"]
    assert trace.recovery.attempts[0].outcome == "accepted"
    assert not trace.recovery.unresolved_reasons
    trace = RetrievalTrace()
    AdaptiveSearcher(Search([original]), Search([original]), config=config).search(
        query, 1, trace=trace)
    assert trace.recovery.unresolved_reasons
    assert not any(a.outcome == "accepted" for a in trace.recovery.attempts)


def test_refined_inference_runs_inline_and_accounts_for_completed_overrun(monkeypatch):
    import src.retrieval.adaptive as adaptive
    import src.retrieval.resources as resources

    clock = [0.0]
    monkeypatch.setattr(adaptive, "perf_counter", lambda: clock[0])
    monkeypatch.setattr(resources, "perf_counter", lambda: clock[0])
    monkeypatch.setattr(resources, "Thread", lambda **_: pytest.fail("background work started"))
    runtime = InferenceRuntime(InferenceConfig())
    caller = get_ident()
    class Tokenizer:
        model_max_length = 512
        def __call__(self, **kwargs):
            return {"input_ids": [[1]*10 for _ in kwargs["text"]]}
    def predict(pairs, **kwargs):
        assert get_ident() == caller
        clock[0] += 1
        return np.arange(len(pairs))
    ranker = CrossEncoderReranker(
        model=SimpleNamespace(tokenizer=Tokenizer(), predict=predict), resources=runtime)
    config = policy(refinement=PolicyRefinement(estimated_pair_ms=1))
    trace = RetrievalTrace()
    result = AdaptiveSearcher(Search(), Search(), ranker, config).search(
        "Explain api.cache", 2, trace=trace)
    assert result.results[0]["chunk_id"] == "0"
    assert trace.selective_reranking.reason == "RecoveryDeadlineExceeded"
    assert trace.routing.resources.inference_wall_ms == 1000
    assert trace.routing.resources.active_inference_at_return == 0
    assert trace.routing.resources.deadline_overrun_ms >= 500
    assert trace.inference_resources["reranker"]["consumption"]["completed"] == 2


def test_inline_runtime_timeout_finishes_and_releases_capacity(monkeypatch):
    import src.retrieval.resources as resources
    clock = [0.0]
    monkeypatch.setattr(resources, "perf_counter", lambda: clock[0])
    runtime = InferenceRuntime(InferenceConfig(timeout_seconds=.1))
    def work():
        clock[0] += 1
        return 1
    with synchronous_inference(), pytest.raises(InferenceTimeout):
        runtime.run(work)
    stats = runtime.snapshot()["consumption"]
    assert stats["active"] == 0 and stats["completed"] == stats["timeouts"] == 1
    assert stats["inference_wall_ms"] == 1000
    assert runtime.run(lambda: 2) == 2


@pytest.mark.parametrize("mode,reason", [
    ("truncation", "tokenizer_truncation_risk"),
    ("demotion", "leader_demotion_limit"),
    ("identity", "ValueError"),
])
def test_refinement_retains_token_identity_and_demotion_safeguards(mode, reason):
    def lengths(query, pool):
        return [CandidateLength(chunk_id=row["chunk_id"], pair_tokens=600 if mode ==
                                "truncation" else 10, model_limit=512,
                                would_truncate=mode == "truncation") for row in pool]
    def rerank(query, pool):
        assert mode != "truncation", "unsafe pairs must never be scored"
        if mode == "identity":
            return [{**row, "doc_id": "invented"} for row in pool]
        return list(reversed(pool))
    ranker = SimpleNamespace(inspect_lengths=lengths, rerank=rerank)
    config = policy(refinement=PolicyRefinement(estimated_pair_ms=1),
                    reranking_policy={"max_leader_demotion": 0})
    trace = RetrievalTrace()
    result = AdaptiveSearcher(Search(), Search(), ranker, config).search(
        "Explain api.cache", 2, trace=trace)
    assert trace.selective_reranking.reason == reason
    assert result.results[0]["chunk_id"] == "0"


@pytest.mark.parametrize("feature", [{}, {"recovery": {}}, {"reranking_policy": {}}])
def test_adapter_uses_explicit_result_depth_for_all_adaptive_variants(feature):
    backend = RetrievalBaseline.__new__(RetrievalBaseline)
    backend.strategy, backend.trace_enabled = "adaptive", True
    backend.vector, backend.bm25, backend.reranker = Search(), Search(), None
    backend.candidate_limit, backend.rerank_limit, backend.rrf_k = 6, 6, 60
    backend.adaptive_config = AdaptiveConfig(selective_reranking=False, **feature)
    backend.adaptive_top_k = 2
    result, _ = backend.search("alpha beta guide")
    assert len(result) == 2


def test_invalid_refined_budgets():
    with pytest.raises(ValueError, match="two full retrieval"):
        AdaptiveConfig(refinement={}, max_total_candidates=50)
    with pytest.raises(ValueError, match="candidate depth"):
        AdaptiveSearcher(Search(), Search(), config=policy()).search("alpha beta guide", 7)
