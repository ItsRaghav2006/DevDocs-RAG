"""Exercise bounded recovery with synthetic retrieval and stalled backend fixtures."""
from threading import Event

import pytest

from src.retrieval.adaptive import AdaptiveConfig, AdaptiveRetrievalError, AdaptiveSearcher
from src.retrieval.context import assemble_context
from src.retrieval.recovery import RecoveryConfig, clauses, evidence_state
from src.retrieval.tracing import RetrievalTrace


def passage(key, text):
    return {"chunk_id": key, "doc_id": key, "score": 1.0, "text": text}


class Retriever:
    def __init__(self, answers=None):
        self.calls = []
        self.answers = answers or {}

    def search(self, query, top_k):
        self.calls.append((query, top_k))
        answer = self.answers.get(query, [])
        if isinstance(answer, Exception):
            raise answer
        return answer[:top_k]


def policy(route="hybrid", recovery=None, **kwargs):
    return AdaptiveConfig(
        category_routes={key: route for key in AdaptiveConfig().category_routes},
        initial_limit=kwargs.pop("initial_limit", 2),
        candidate_limit=kwargs.pop("candidate_limit", 3),
        rerank_limit=1,
        min_candidates=1,
        min_lexical_coverage=.5,
        selective_reranking=False,
        escalate=False,
        recovery=recovery if recovery is not None else RecoveryConfig(),
        **kwargs,
    )


def test_diagnoses_conflicting_values_missing_identifiers_and_redundancy():
    query = "Explain api.cache and api.timeout"
    rows = [passage("a", "api.cache = True"), passage("b", "api.cache = false"),
            passage("c", "api.cache   = True"), passage("d", "api.cache = True")]
    state = evidence_state(query, rows, RecoveryConfig(), weak=True)
    assert set(state["reasons"]) == {
        "weak", "redundant", "conflicting_identifier_values", "missing_technical_identifiers",
    }
    assert state["conflicts"] == ["api.cache"] and state["missing"] == ["api.timeout"]
    assert clauses("How to use \x60x\x60? How to stop?") == []


def test_reformulated_identifier_recovers_empty_query_without_retrying_original():
    query = "Explain how to use api.cache"
    sparse = Retriever({"api.cache": [passage("cache", "Explain how to use api.cache")]})
    dense = Retriever()
    controller = AdaptiveSearcher(dense, sparse, config=policy())
    trace = RetrievalTrace()
    result = controller.search(query, 1, trace=trace)
    assert [row["chunk_id"] for row in result.results] == ["cache"]
    assert sparse.calls == [(query, 2), ("api.cache", 3)]
    assert dense.calls == [(query, 2)]
    assert trace.recovery.initial_failures == ["empty", "missing_technical_identifiers"]
    assert trace.recovery.attempts[0].reformulation == "identifiers"
    assert trace.recovery.attempts[0].outcome == "accepted"
    assert not trace.recovery.unresolved_reasons
    assert trace.schema_version == "1.3"
    assemble_context(query, result.results, trace=trace)
    assert trace.schema_version == "1.3"
    assert RetrievalTrace.model_validate_json(trace.model_dump_json()) == trace


def test_missing_clause_recovery_preserves_evidence_for_first_clause():
    query = "How to start server? How to stop server?"
    dense = Retriever({query: [passage("start", "To start server")]})
    sparse = Retriever({"How to stop server": [passage("stop", "To stop server")]})
    trace = RetrievalTrace()
    controller = AdaptiveSearcher(
        dense, sparse, config=policy(
            recovery=RecoveryConfig(min_clause_coverage=.75)
        ),
    )
    result = controller.search(query, 2, trace=trace)
    assert {row["chunk_id"] for row in result.results} == {"start", "stop"}
    assert "incomplete_clause_coverage" in trace.recovery.initial_failures
    assert trace.recovery.attempts[-1].reformulation == "clause"


def test_keeps_existing_evidence_when_rewrite_cannot_improve():
    query = "Explain api.cache and api.timeout"
    original = passage("a", "Explain api.cache")
    sparse = Retriever({query: [original], "api.timeout": [passage("b", "api.timeout")]})
    trace = RetrievalTrace()
    result = AdaptiveSearcher(
        Retriever(), sparse, config=policy(max_stage_calls=4)
    ).search(query, 1, trace=trace)
    assert result.results == [{**original, "score": 1 / 61}]
    assert trace.recovery.unresolved_reasons
    assert all(attempt.outcome == "rejected" for attempt in trace.recovery.attempts)


def test_unchanged_conflict_is_reported_even_if_recovery_can_hide_it():
    query = "Explain api.cache"
    a, b = passage("a", "Explain api.cache = true"), passage("b", "api.cache = false")
    trace = RetrievalTrace()
    AdaptiveSearcher(
        Retriever({query: [a, b]}), Retriever(), config=policy(max_stage_calls=4)
    ).search(query, 2, trace=trace)
    assert "conflicting_identifier_values" in trace.recovery.unresolved_reasons
    assert trace.routing.signals["unresolved_evidence"]


def test_unavailable_backend_recovers_using_other_strategy():
    query = "Explain api.cache"
    sparse = Retriever({query: [passage("a", query)]})
    trace = RetrievalTrace()
    config = policy(route="dense", failure_fallback=False)
    result = AdaptiveSearcher(None, sparse, config=config).search(query, 1, trace=trace)
    assert result.results[0]["chunk_id"] == "a"
    assert trace.recovery.attempts[0].strategy == "bm25"
    assert trace.recovery.attempts[0].reformulation == "original"


def test_all_backends_unavailable_keep_failed_trace():
    trace = RetrievalTrace()
    with pytest.raises(AdaptiveRetrievalError):
        AdaptiveSearcher(None, None, config=policy()).search("Explain api.cache", trace=trace)
    assert "empty" in trace.recovery.unresolved_reasons
    assert trace.recovery.attempts == []


def test_candidate_budget_is_charged_for_empty_results():
    dense, sparse = Retriever(), Retriever()
    trace = RetrievalTrace()
    config = policy(max_total_candidates=4, max_stage_calls=7)
    AdaptiveSearcher(dense, sparse, config=config).search("Explain api.cache", trace=trace)
    assert trace.routing.signals["requested_candidates"] == 4
    assert trace.routing.resources.candidate_count == 0
    assert trace.recovery.stop_reason == "call_or_candidate_budget"
    assert trace.recovery.attempts == []


@pytest.mark.parametrize("kind", ["call", "attempt"])
def test_distinct_attempts_respect_global_and_recovery_budgets(kind):
    trace = RetrievalTrace()
    config = policy(max_stage_calls=3 if kind == "call" else 7,
                    recovery=RecoveryConfig(max_attempts=1 if kind == "attempt" else 4))
    dense, sparse = Retriever(), Retriever()
    AdaptiveSearcher(dense, sparse, config=config).search(
        "Why configure api.cache? How to start server?", trace=trace
    )
    assert trace.recovery.stop_reason == (
        "call_or_candidate_budget" if kind == "call" else "attempt_budget"
    )
    assert len(trace.recovery.attempts) == 1
    assert len(dense.calls) == len(set(dense.calls))
    assert len(sparse.calls) == len(set(sparse.calls))


def test_latency_deadline_returns_previous_evidence_and_blocks_further_calls():
    started, release, finished = Event(), Event(), Event()
    query = "Explain api.cache"

    class Stalled(Retriever):
        def search(self, query, top_k):
            started.set()
            try:
                release.wait(5)
                return [passage("late", query)]
            finally:
                finished.set()

    trace = RetrievalTrace()
    sparse = Retriever({query: [passage("original", "other details")]})
    config = policy(route="bm25", recovery=RecoveryConfig(latency_budget_ms=100))
    try:
        result = AdaptiveSearcher(Stalled(), sparse, config=config).search(query, 1, trace=trace)
        assert started.is_set() and not finished.is_set()
        assert result.results[0]["chunk_id"] == "original"
        assert trace.recovery.stop_reason == "latency_budget"
        assert trace.recovery.attempts[0].reason == "RecoveryDeadlineExceeded"
        assert trace.routing.resources.stage_calls == 2
    finally:
        release.set()
        assert finished.wait(2)


def test_policy_and_reformulations_are_deterministic():
    query = "Explain api.cache?"
    config = policy(max_stage_calls=5)
    traces = [RetrievalTrace(), RetrievalTrace()]
    for trace in traces:
        AdaptiveSearcher(Retriever(), Retriever(), config=config).search(query, trace=trace)
    excluded = {"attempts": {"__all__": {"latency_ms"}}}
    assert traces[0].recovery.model_dump(exclude=excluded) == (
        traces[1].recovery.model_dump(exclude=excluded)
    )
