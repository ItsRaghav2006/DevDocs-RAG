"""Offline tests for BM25, RRF, reranking, and hybrid orchestration."""

import numpy as np
import pytest

from src.retrieval.bm25_search import BM25Searcher, tokenize
from src.retrieval.fusion import reciprocal_rank_fusion
from src.retrieval.hybrid_search import HybridSearcher
from src.retrieval.reranker import CrossEncoderReranker


def _chunk(identifier: str, text: str) -> dict[str, object]:
    return {
        "chunk_id": identifier,
        "doc_id": "d",
        "source": "s",
        "heading_path": [],
        "text": text,
        "token_count": 2,
    }


def test_bm25_tokenization_ranking_and_metadata() -> None:
    searcher = BM25Searcher([_chunk("one", "FastAPI dependencies"), _chunk("two", "other topic")])
    assert tokenize("FastAPI, DEPENDENCIES!") == ["fastapi", "dependencies"]
    result = searcher.search("dependencies", 1)[0]
    assert result["chunk_id"] == "one"
    assert result["source"] == "s"


def test_rrf_deduplicates_and_breaks_ties_deterministically() -> None:
    fused = reciprocal_rank_fusion(
        [[{"chunk_id": "a", "text": "a"}], [{"chunk_id": "b", "text": "b"}]]
    )
    assert [item["chunk_id"] for item in fused] == ["a", "b"]
    duplicate = reciprocal_rank_fusion(
        [[{"chunk_id": "a", "text": "a"}], [{"chunk_id": "a", "text": "a"}]]
    )
    assert len(duplicate) == 1
    with pytest.raises(ValueError):
        reciprocal_rank_fusion([], 0)


class FakeCrossEncoder:
    def predict(self, pairs: list[tuple[str, str]]) -> np.ndarray:
        return np.asarray([len(pair[1]) for pair in pairs])


def test_reranker_preserves_metadata_and_orders_candidates() -> None:
    result = CrossEncoderReranker("fake", FakeCrossEncoder()).rerank(
        "q", [_chunk("a", "x"), _chunk("b", "long")]
    )
    assert [item["chunk_id"] for item in result] == ["b", "a"]


class FakeSearch:
    def __init__(self, results: list[dict[str, object]]) -> None:
        self.results = results

    def search(self, query: str, top_k: int) -> list[dict[str, object]]:
        return self.results[:top_k]


class FakeReranker:
    def rerank(self, query: str, candidates: list[dict[str, object]]) -> list[dict[str, object]]:
        return [{**candidate, "score": 1.0} for candidate in candidates]


def test_hybrid_search_uses_fake_dependencies() -> None:
    searcher = HybridSearcher(
        FakeSearch([_chunk("a", "one")]),
        FakeSearch([_chunk("b", "two")]),
        FakeReranker(),
    )
    response = searcher.search("q")
    assert {item["chunk_id"] for item in response.results} == {"a", "b"}
    assert set(response.timings_ms) == {"vector", "bm25", "fusion", "rerank", "total"}
