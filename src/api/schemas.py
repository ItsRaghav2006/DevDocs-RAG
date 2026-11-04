"""Pydantic request and response contracts for the vector-search API."""

from __future__ import annotations

from pydantic import BaseModel, Field


class SearchRequest(BaseModel):
    """A vector-only search request."""

    query: str = Field(min_length=1, max_length=10_000)
    top_k: int = Field(default=5, ge=1, le=100)


class SearchResultResponse(BaseModel):
    """A retrieved chunk and its cosine similarity score."""

    chunk_id: str
    doc_id: str
    source: str
    heading_path: list[str]
    text: str
    token_count: int
    score: float


class SearchResponse(BaseModel):
    """Vector-only retrieval response with elapsed stage timings."""

    results: list[SearchResultResponse]
    timings_ms: dict[str, float]
