"""Hybrid vector plus BM25 search with RRF and cross-encoder reranking."""

from __future__ import annotations

from dataclasses import dataclass
from time import perf_counter
from typing import Any, Protocol

from src.retrieval.fusion import reciprocal_rank_fusion
from src.retrieval.resources import record_resources
from src.retrieval.tracing import RetrievalTrace


class QuerySearcher(Protocol):
    def search(self, query: str, top_k: int = 5) -> Any: ...


class CandidateReranker(Protocol):
    def rerank(self, query: str, candidates: list[dict[str, Any]]) -> list[dict[str, Any]]: ...


@dataclass(frozen=True)
class HybridSearchResponse:
    results: list[dict[str, Any]]
    timings_ms: dict[str, float]


class HybridSearcher:
    """Orchestrates independent retrieval stages without mixing raw ranker scores."""

    def __init__(
        self,
        vector_searcher: QuerySearcher,
        bm25_searcher: QuerySearcher,
        reranker: CandidateReranker,
        candidate_limit: int = 50,
        rerank_limit: int = 30,
        rrf_k: int = 60,
    ) -> None:
        if candidate_limit <= 0 or rerank_limit <= 0 or rrf_k <= 0:
            raise ValueError("hybrid search limits and rrf_k must be greater than zero")
        self.vector_searcher = vector_searcher
        self.bm25_searcher = bm25_searcher
        self.reranker = reranker
        self.candidate_limit = candidate_limit
        self.rerank_limit = rerank_limit
        self.rrf_k = rrf_k

    @staticmethod
    def _metadata(results: Any) -> list[dict[str, Any]]:
        return [
            {**result.metadata, "score": result.score}
            if hasattr(result, "metadata")
            else dict(result)
            for result in results
        ]

    def search(
        self, query: str, top_k: int = 5, *, trace: RetrievalTrace | None = None
    ) -> HybridSearchResponse:
        if not isinstance(query, str) or not query.strip():
            raise ValueError("query must be a non-empty string")
        if top_k <= 0:
            raise ValueError("top_k must be greater than zero")
        started = perf_counter()
        mark = started
        vector = self._metadata(self.vector_searcher.search(query, self.candidate_limit))
        vector_ms = (perf_counter() - mark) * 1_000
        mark = perf_counter()
        bm25 = self._metadata(self.bm25_searcher.search(query, self.candidate_limit))
        bm25_ms = (perf_counter() - mark) * 1_000
        if trace is not None:
            trace.configuration.update(candidate_limit=self.candidate_limit,
                                       rerank_limit=self.rerank_limit, rrf_k=self.rrf_k,
                                       top_k=top_k, strategy="reranked")
            trace.record("dense", vector, vector_ms)
            trace.record("bm25", bm25, bm25_ms)
        mark = perf_counter()
        all_fused = reciprocal_rank_fusion([vector, bm25], self.rrf_k)
        fused = all_fused[: self.rerank_limit]
        fusion_ms = (perf_counter() - mark) * 1_000
        if trace is not None:
            trace.record("rrf", all_fused, fusion_ms,
                         rankings={"dense": vector, "bm25": bm25}, rrf_k=self.rrf_k)
            trace.reject(all_fused[self.rerank_limit:], "rrf", "rerank_limit")
        mark = perf_counter()
        all_reranked = self.reranker.rerank(query, fused)
        reranked = all_reranked[:top_k]
        rerank_ms = (perf_counter() - mark) * 1_000
        if trace is not None:
            trace.record("cross_encoder", all_reranked, rerank_ms, previous=fused)
            trace.reject(all_reranked[top_k:], "cross_encoder", "top_k")
            record_resources(trace, getattr(self.vector_searcher, "embedder", None), self.reranker)
        return HybridSearchResponse(
            results=reranked,
            timings_ms={
                "vector": vector_ms,
                "bm25": bm25_ms,
                "fusion": fusion_ms,
                "rerank": rerank_ms,
                "total": (perf_counter() - started) * 1_000,
            },
        )
