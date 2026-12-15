"""Small deterministic routing fixtures; no models or indexes."""
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from src.evaluation.baselines import BASELINES, RetrievalBaseline
from src.retrieval.adaptive import (
    AdaptiveConfig,
    AdaptiveRetrievalError,
    AdaptiveSearcher,
    analyze_query,
)
from src.retrieval.context import assemble_context
from src.retrieval.tracing import RetrievalTrace


class Search:
    def __init__(self, prefix, text="alpha beta", fail=False):
        self.prefix, self.text, self.fail = prefix, text, fail
        self.calls = []

    def search(self, query, top_k):
        self.calls.append(top_k)
        if self.fail:
            raise ConnectionError("private operational detail")
        return [{"chunk_id": f"{self.prefix}{i}", "doc_id": "doc", "text": self.text,
                 "source": "fixture", "heading_path": [], "token_count": 2,
                 "score": float(top_k-i)} for i in range(top_k)]


def config(**updates):
    return AdaptiveConfig(initial_limit=3, candidate_limit=5, rerank_limit=2,
                          max_total_candidates=8, **updates)


@pytest.mark.parametrize("query,label", [
    ("Explain dependency injection", "conceptual"), ("lookup path_params field", "identifier"),
    ("TypeError error message", "error"), ("def example(): return 1", "code"),
    ("fix it", "ambiguous"), ("ordinary search request", "generic"),
])
def test_query_features(query, label):
    assert label in analyze_query(query).labels


@pytest.mark.parametrize("label,query", [("identifier", "path_params field lookup"),
                                         ("conceptual", "Explain dependency injection")])
def test_initial_route_and_determinism(label, query):
    dense, sparse = Search("d", query), Search("s", query)
    controller = AdaptiveSearcher(dense, sparse, config=config(selective_reranking=False))
    a, b = RetrievalTrace(), RetrievalTrace()
    first = controller.search(query, trace=a)
    second = controller.search(query, trace=b)
    assert first.results == second.results
    assert a.routing.decisions == b.routing.decisions
    assert a.routing.signals == b.routing.signals
    assert a.routing.decisions[0].stage == ("bm25" if label == "identifier" else "dense")
    assert a.schema_version == "1.2"
    assert controller.last_routing.resources.stage_calls == 1


def test_escalates_missing_evidence_and_does_not_repeat_completed_stage():
    dense, sparse = Search("d", "unrelated"), Search("s", "Explain alpha beta")
    controller = AdaptiveSearcher(dense, sparse, config=config(selective_reranking=False))
    controller.search("Explain alpha beta")
    assert dense.calls == [3] and sparse.calls == [5]
    assert any(d.action == "escalate" for d in controller.last_routing.decisions)
    assert controller.last_routing.resources.candidate_count == 8


def test_selective_rerank_budget_and_rank_changes():
    calls = []

    def rerank(query, candidates):
        calls.append(len(candidates))
        return [{**row, "score": float(i)} for i, row in reversed(list(enumerate(candidates)))]

    controller = AdaptiveSearcher(
        Search("d"), Search("s"), SimpleNamespace(rerank=rerank), config()
    )
    trace = RetrievalTrace()
    response = controller.search("alpha beta()", top_k=1, trace=trace)
    assert len(response.results) == 1 and calls == [2]
    assert trace.routing.resources.stage_calls == 3
    assert trace.routing.resources.reranked_count == 2
    assert trace.stages[-1].name == "cross_encoder"
    assert trace.stages[-1].candidates[0].rank_change == 1
    assemble_context("alpha", response.results, trace=trace)
    assert trace.schema_version == "1.2" and trace.context_selection is not None
    assert RetrievalTrace.model_validate_json(trace.model_dump_json()) == trace


def test_single_call_budget_blocks_escalation_and_rerank():
    dense, sparse = Search("d", "unrelated"), Search("s")
    controller = AdaptiveSearcher(dense, sparse, config=config(max_stage_calls=1))
    assert controller.search("Explain alpha beta").results
    assert dense.calls == [3] and not sparse.calls
    assert controller.last_routing.resources.stage_calls == 1
    assert any(d.action == "budget" for d in controller.last_routing.decisions)


def test_failure_fallback_and_all_failed_are_explicit():
    controller = AdaptiveSearcher(Search("d", fail=True), Search("s"), config=config())
    assert controller.search("Explain alpha beta").results
    assert any(d.action == "fallback" for d in controller.last_routing.decisions)
    assert "private operational detail" not in controller.last_routing.model_dump_json()
    controller = AdaptiveSearcher(Search("d", fail=True), Search("s", fail=True), config=config())
    trace = RetrievalTrace()
    with pytest.raises(AdaptiveRetrievalError):
        controller.search("Explain alpha beta", trace=trace)
    assert trace.routing.resources.stage_calls == 2


def test_rerank_failure_preserves_original_fusion():
    def fail(query, candidates):
        raise RuntimeError("failed")

    dense, sparse = Search("d"), Search("s")
    plain = AdaptiveSearcher(dense, sparse, config=config(selective_reranking=False))
    controller = AdaptiveSearcher(dense, sparse, SimpleNamespace(rerank=fail), config())
    assert controller.search("alpha beta()").results == plain.search("alpha beta()").results
    assert any(d.stage == "cross_encoder" and d.action == "fallback"
               for d in controller.last_routing.decisions)


def test_candidate_cap_and_invalid_reranker_identity():
    controller = AdaptiveSearcher(Search("d"), Search("s"), config=AdaptiveConfig(
        initial_limit=2, candidate_limit=3, rerank_limit=1, max_total_candidates=3,
        selective_reranking=False))
    assert controller.search("alpha beta()").results
    assert controller.searchers["dense"].calls == [2]
    assert controller.searchers["bm25"].calls == [1]
    assert controller.last_routing.resources.candidate_count == 3
    bad = SimpleNamespace(rerank=lambda q, rows: [{**rows[0], "chunk_id": "invented"}])
    controller = AdaptiveSearcher(Search("d"), Search("s"), bad, config())
    assert all(row["chunk_id"] != "invented" for row in controller.search("alpha beta()").results)


def test_baselines_remain_four_and_adaptive_adapter_is_opt_in():
    assert BASELINES == ("bm25", "dense", "hybrid", "reranked")
    baseline = RetrievalBaseline.__new__(RetrievalBaseline)
    baseline.strategy, baseline.trace_enabled = "adaptive", True
    baseline.vector, baseline.bm25, baseline.reranker = Search("d"), Search("s"), None
    baseline.candidate_limit, baseline.rerank_limit, baseline.rrf_k = 5, 2, 60
    baseline.adaptive_config = config()
    results, timings = baseline.search("alpha beta()")
    assert results and timings["total"] >= 0 and baseline.last_trace.routing is not None


@pytest.mark.parametrize("updates", [{"max_stage_calls": 0}, {"initial_limit": 51},
                                     {"min_lexical_coverage": 1.1}, {"unknown": True}])
def test_invalid_policy(updates):
    with pytest.raises(ValidationError):
        AdaptiveConfig(**updates)


@pytest.mark.parametrize("route", ["bm25", "dense", "hybrid", "reranked"])
def test_configurable_route_policies(route):
    routes = {key: route for key in AdaptiveConfig().category_routes}
    dense, sparse = Search("same"), Search("same")
    rerank_calls = []
    def rerank(q, rows):
        rerank_calls.append(len(rows))
        return rows
    controller = AdaptiveSearcher(dense, sparse, SimpleNamespace(rerank=rerank),
                                 config(category_routes=routes, selective_reranking=False,
                                        escalate=False))
    assert controller.search("alpha beta regular").results
    assert bool(dense.calls) == (route != "bm25")
    assert bool(sparse.calls) == (route != "dense")
    assert bool(rerank_calls) == (route == "reranked")


def test_invalid_retrieval_records_and_empty_evidence():
    bad = SimpleNamespace(search=lambda q, top_k: [
        {"chunk_id": "x", "doc_id": "d", "text": "bad", "score": float("nan")}])
    controller = AdaptiveSearcher(bad, Search("s"), config=config())
    assert controller.search("Explain alpha beta").results
    assert any(d.action == "fallback" for d in controller.last_routing.decisions)
    empty = SimpleNamespace(search=lambda q, top_k: [])
    controller = AdaptiveSearcher(empty, empty, config=config())
    assert controller.search("alpha beta()").results == []
    assert controller.last_routing.signals["empty_evidence"] is True
    with pytest.raises(ValueError):
        controller.search("  ")
    assert controller.last_routing is None


def test_conflicting_cross_stage_metadata_is_rejected():
    controller = AdaptiveSearcher(Search("same", "alpha"), Search("same", "beta"), config=config())
    results = controller.search("alpha beta()").results
    assert results and all(row["text"] == "alpha" for row in results)
    assert any(d.action == "fallback" and d.stage == "bm25"
               for d in controller.last_routing.decisions)
