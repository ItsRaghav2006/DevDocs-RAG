"""Selective reranking decisions use fixture tokenizers and rankers."""
from threading import Event
from types import SimpleNamespace

import pytest

from src.retrieval.adaptive import AdaptiveConfig, AdaptiveSearcher
from src.retrieval.reranker import CrossEncoderReranker
from src.retrieval.selective_reranking import SelectiveRerankingConfig
from src.retrieval.tracing import CandidateLength, RetrievalTrace


def rows():
    return [{"chunk_id": str(i), "doc_id": str(i), "text": f"alpha beta passage{i}",
             "score": float(10-i)} for i in range(6)]


class Ranker:
    def __init__(self, tokens=10):
        self.calls, self.tokens = [], tokens

    def inspect_lengths(self, query, candidates):
        return [CandidateLength(chunk_id=row["chunk_id"], pair_tokens=self.tokens,
                                model_limit=512, would_truncate=self.tokens > 512)
                for row in candidates]

    def rerank(self, query, candidates):
        self.calls.append(len(candidates))
        return [{**row, "score": float(len(candidates)-i)} for i, row in enumerate(candidates)]


def fixture(policy=None, records=None, ranker=None, calls=3):
    records = records or rows()
    search = SimpleNamespace(search=lambda q, k: records[:k])
    config = AdaptiveConfig(
        initial_limit=6, candidate_limit=6, rerank_limit=6, max_total_candidates=12,
        max_stage_calls=calls, min_candidates=1, escalate=False,
        reranking_policy=policy or SelectiveRerankingConfig(min_candidates=2, max_candidates=4))
    return AdaptiveSearcher(search, search, ranker or Ranker(), config)


def test_bypass_strong_initial_results():
    data = rows()
    data[0]["score"], data[1]["score"] = 100, 1
    controller = fixture(records=data, policy=SelectiveRerankingConfig(
        min_candidates=2, max_candidates=4, strong_coverage=.6))
    trace = RetrievalTrace()
    controller.search("Explain alpha beta", 2, trace=trace)
    assert trace.selective_reranking.reason == "strong_initial_retrieval"
    assert controller.reranker.calls == [] and trace.schema_version == "1.5"


def test_dynamic_and_token_constrained_budgets():
    controller = fixture()
    trace = RetrievalTrace()
    controller.search("alpha beta guide", 2, trace=trace)
    assert controller.reranker.calls == [2]
    controller = fixture(policy=SelectiveRerankingConfig(
        min_candidates=2, max_candidates=5, total_pair_tokens=30))
    trace = RetrievalTrace()
    controller.search("alpha beta()", 2, trace=trace)
    assert controller.reranker.calls == [3]
    assert trace.selective_reranking.signals["selected_pair_tokens"] == 30


@pytest.mark.parametrize("tokens", [600, None])
def test_truncation_and_missing_diagnostics_preserve_rankings(tokens):
    ranker = Ranker(tokens=600) if tokens else SimpleNamespace(rerank=lambda q, r: r)
    controller = fixture(ranker=ranker)
    trace = RetrievalTrace()
    result = controller.search("alpha beta()", 2, trace=trace)
    assert result.results[0]["chunk_id"] == "0"
    assert trace.selective_reranking.reason == (
        "tokenizer_truncation_risk" if tokens else "tokenizer_diagnostics_unavailable")


def test_harmful_demotion_and_lost_identifier_revert():
    controller = fixture(policy=SelectiveRerankingConfig(
        min_candidates=2, max_candidates=4, max_leader_demotion=0))
    controller.reranker.rerank = lambda q, pool: list(reversed(pool))
    trace = RetrievalTrace()
    result = controller.search("alpha beta()", 2, trace=trace)
    assert result.results[0]["score"] == pytest.approx(2/61)
    assert trace.selective_reranking.reason == "leader_demotion_limit"
    data = rows()
    data[0]["text"] = "alpha api.cache"
    controller = fixture(records=data)
    controller.reranker.rerank = lambda q, pool: list(reversed(pool))
    trace = RetrievalTrace()
    assert controller.search("api.cache alpha usage", 1, trace=trace).results[0]["chunk_id"] == "0"
    assert trace.selective_reranking.reason == "lost_query_term_coverage"


def test_call_resource_and_failure_safeguards():
    trace = RetrievalTrace()
    controller = fixture(calls=2)
    assert controller.search("alpha beta()", 2, trace=trace).results
    assert trace.selective_reranking.reason == "reranking_call_budget"
    controller = fixture()
    controller.reranker.resources = SimpleNamespace(
        snapshot=lambda: {"consumption": {"active": 1}}, config=SimpleNamespace(max_concurrency=1))
    trace = RetrievalTrace()
    assert controller.search("alpha beta()", 2, trace=trace).results
    assert trace.selective_reranking.reason == "inference_capacity_occupied"
    del controller.reranker.resources
    def fail(query, pool):
        raise RuntimeError("private model detail")
    controller.reranker.rerank = fail
    trace = RetrievalTrace()
    assert controller.search("alpha beta()", 2, trace=trace).results
    assert trace.selective_reranking.outcome == "fallback"
    assert "private model detail" not in trace.model_dump_json()


def test_tokenizer_pair_length_without_model_prediction():
    seen = []
    class Tokenizer:
        model_max_length = 5
        def __call__(self, **kwargs):
            seen.append(kwargs)
            return {"input_ids": [[1]*7 for _ in kwargs["text"]]}
    diagnostics = CrossEncoderReranker(model=SimpleNamespace(
        tokenizer=Tokenizer(), max_length=None)).inspect_lengths("q", rows()[:2])
    assert seen[0]["truncation"] is False and seen[0]["add_special_tokens"] is True
    assert all(item.pair_tokens == 7 and item.would_truncate for item in diagnostics)


def test_determinism_and_output_budget():
    controller = fixture()
    a, b = RetrievalTrace(), RetrievalTrace()
    assert controller.search("alpha beta()", 2, trace=a).results == (
        controller.search("alpha beta()", 2, trace=b).results)
    assert a.selective_reranking.model_dump(exclude={"latency_ms"}) == (
        b.selective_reranking.model_dump(exclude={"latency_ms"}))
    trace = RetrievalTrace()
    controller.search("alpha beta()", 5, trace=trace)
    assert trace.selective_reranking.reason == "candidate_or_token_budget"


def test_deadline_fallback():
    started, release, done = Event(), Event(), Event()
    controller = fixture(policy=SelectiveRerankingConfig(
        min_candidates=2, max_candidates=4, latency_budget_ms=50))
    def block(query, pool):
        started.set()
        try:
            release.wait(3)
            return pool
        finally:
            done.set()
    controller.reranker.rerank = block
    trace = RetrievalTrace()
    try:
        result = controller.search("alpha beta()", 2, trace=trace)
        assert started.is_set() and not done.is_set() and result.results
        assert trace.selective_reranking.reason == "RecoveryDeadlineExceeded"
    finally:
        release.set()
        assert done.wait(2)



def test_tokenizer_budget_counts_query_repeated_for_every_pair():
    ranker = CrossEncoderReranker(model=SimpleNamespace())
    with pytest.raises(ValueError, match="character budget"):
        ranker.inspect_lengths("x"*3000, [rows()[0]]*100)
