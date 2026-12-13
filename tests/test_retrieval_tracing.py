"""Tracing observes the same ranking decisions with no models or indexes."""
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from src.evaluation.baselines import RetrievalBaseline
from src.retrieval.hybrid_search import HybridSearcher
from src.retrieval.tracing import RetrievalTrace, TraceCandidate


def row(key, score):
    return {"chunk_id": key, "doc_id": "doc-"+key, "score": score,
            "text": "passage", "source": "fixture.md", "heading_path": ["Heading"], "page": 2}


def searcher():
    dense = SimpleNamespace(search=lambda q, k: [row("a", .9), row("b", .8)])
    sparse = SimpleNamespace(search=lambda q, k: [row("b", 8), row("c", 7)])
    rerank = SimpleNamespace(rerank=lambda q, rows: [{**r, "score": float(i)}
                                                    for i, r in reversed(list(enumerate(rows)))])
    return HybridSearcher(dense, sparse, rerank, candidate_limit=3, rerank_limit=2)


def test_trace_preserves_results_and_explains_fusion_and_limits():
    search = searcher()
    plain = search.search("query", 1)
    trace = RetrievalTrace()
    observed = search.search("query", 1, trace=trace)
    assert observed.results == plain.results
    assert list(observed.timings_ms) == list(plain.timings_ms)
    assert [s.name for s in trace.stages] == ["dense", "bm25", "rrf", "cross_encoder"]
    fused = trace.stages[2].candidates
    assert fused[0].chunk_id == "b"
    assert fused[0].score == pytest.approx(1/62+1/61)
    assert fused[0].rrf_contributions == {"dense": 1/62, "bm25": 1/61}
    assert trace.stages[3].candidates[0].previous_rank == 2
    assert trace.stages[3].candidates[0].rank_change == 1
    assert {r.reason for r in trace.rejections} == {"rerank_limit", "top_k"}
    assert trace.stages[0].candidates[0].metadata["page"] == 2
    assert "text" not in trace.stages[0].candidates[0].metadata
    assert all(s.latency_ms >= 0 and s.candidate_count == len(s.candidates) for s in trace.stages)
    assert RetrievalTrace.model_validate_json(trace.model_dump_json()) == trace


def test_default_does_not_construct_trace(monkeypatch):
    import src.retrieval.hybrid_search as module

    monkeypatch.setattr(module, "RetrievalTrace", lambda: pytest.fail("trace allocated"))
    assert searcher().search("query").results


@pytest.mark.parametrize("strategy", ["bm25", "dense", "hybrid", "reranked"])
def test_evaluation_baseline_exports_trace_for_each_strategy(strategy):
    search = searcher()
    baseline = RetrievalBaseline.__new__(RetrievalBaseline)
    baseline.strategy = strategy
    baseline.trace_enabled = True
    baseline.vector = search.vector_searcher if strategy != "bm25" else None
    baseline.bm25 = search.bm25_searcher if strategy != "dense" else None
    baseline.reranker = search.reranker
    baseline.candidate_limit, baseline.rerank_limit, baseline.rrf_k = 3, 2, 60
    # Dense production results use metadata/score objects; dict results also remain supported.
    ranked, _ = baseline.search("query")
    assert ranked and baseline.last_trace.stages
    baseline.trace_enabled = False
    assert baseline.search("query")[0] == ranked
    assert baseline.last_trace is None


def test_schema_rejects_bad_rank_and_nonfinite_score():
    with pytest.raises(ValidationError):
        TraceCandidate(chunk_id="a", rank=0, score=1)
    with pytest.raises(ValidationError):
        TraceCandidate(chunk_id="a", rank=1, score=float("nan"))


def test_empty_candidates_and_duplicate_rrf_contributions():
    trace = RetrievalTrace()
    trace.record("rrf", [row("a", 2/61)], 0, rankings={"dense": [row("a", 1), row("a", 0)]})
    assert trace.stages[0].candidates[0].rrf_contributions["dense"] == pytest.approx(1/61+1/62)
    empty = SimpleNamespace(search=lambda q, k: [])
    rerank = SimpleNamespace(rerank=lambda q, rows: rows)
    trace = RetrievalTrace()
    assert HybridSearcher(empty, empty, rerank).search("q", trace=trace).results == []
    assert all(stage.candidate_count == 0 for stage in trace.stages)


def test_partial_trace_survives_reranker_error():
    search = searcher()

    def fail(query, rows):
        raise RuntimeError("reranker unavailable")

    search.reranker = SimpleNamespace(rerank=fail)
    trace = RetrievalTrace()
    with pytest.raises(RuntimeError, match="unavailable"):
        search.search("query", trace=trace)
    assert [stage.name for stage in trace.stages] == ["dense", "bm25", "rrf"]
    assert trace.rejections[0].reason == "rerank_limit"
