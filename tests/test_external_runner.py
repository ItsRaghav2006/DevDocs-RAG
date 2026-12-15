"""Training isolation, deterministic selection and shared-index strategy routing."""
from types import SimpleNamespace

import pytest

from src.evaluation.external_runner import search_strategy, select_queries


def test_selection_is_seeded_and_training_only():
    benchmark = SimpleNamespace(provenance=SimpleNamespace(split="train"),
                                evaluation_query_ids=[str(i) for i in range(1000)])
    first = select_queries(benchmark, 200, 0)
    assert len(first) == len(set(first)) == 200
    assert first == select_queries(benchmark, 200, 0)
    assert first != select_queries(benchmark, 200, 1)
    benchmark.provenance.split = "test"
    with pytest.raises(ValueError, match="training"):
        select_queries(benchmark, 200, 0)


@pytest.mark.parametrize("strategy", ["bm25", "dense", "hybrid", "reranked"])
def test_shared_indexes_and_state_restored(strategy):
    vector, sparse = object(), object()
    engine = SimpleNamespace(strategy="reranked", vector=vector, bm25=sparse)

    def search(query):
        assert engine.strategy == strategy
        assert (engine.vector is None) == (strategy == "bm25")
        assert (engine.bm25 is None) == (strategy == "dense")
        raise RuntimeError("fixture failure")

    engine.search = search
    with pytest.raises(RuntimeError, match="fixture failure"):
        search_strategy(engine, strategy, "question")
    assert (engine.strategy, engine.vector, engine.bm25) == ("reranked", vector, sparse)
