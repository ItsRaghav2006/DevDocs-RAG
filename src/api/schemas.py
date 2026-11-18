"""Pydantic request and response contracts for the vector-search API."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class SearchRequest(BaseModel):
    """A vector-only search request."""

    query: str = Field(min_length=1, max_length=10_000)
    top_k: int = Field(default=5, ge=1, le=100)
    mode: Literal["vector", "hybrid"] = "hybrid"


class SearchResultResponse(BaseModel):
    """A retrieved chunk; score is cosine similarity or final reranker relevance."""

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


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=10_000)
    top_k: int = Field(default=5, ge=1, le=20)


class AskResponse(BaseModel):
    answer: str
    answerable: bool
    sources: list[SearchResultResponse]
    timings_ms: dict[str, float]


class KnowledgeBaseRequest(BaseModel):
    id: str
    name: str


class KnowledgeBaseResponse(BaseModel):
    id: str
    name: str
    built_in: bool


class DocumentResponse(BaseModel):
    id: str
    original_filename: str
    internal_filename: str
    extension: str
    sha256: str
    size_bytes: int
    uploaded_at: str
    status: str = "queued"
    chunk_count: int = 0
    error: str | None = None


class DocumentListResponse(BaseModel):
    id: str
    original_filename: str
    extension: str
    size_bytes: int
    uploaded_at: str
    status: str
    chunk_count: int
    error: str | None = None


class JobRequest(BaseModel):
    document_ids: list[str]


class JobResponse(BaseModel):
    id: str
    knowledge_base_id: str
    document_ids: list[str]
    status: str
    created_at: str
    updated_at: str
    error: str | None = None


class DocumentUploadResponse(BaseModel):
    document: DocumentResponse
    job: JobResponse


class SearchKBRequest(SearchRequest):
    kb_id: str = "fastapi"


class AskKBRequest(AskRequest):
    kb_id: str = "fastapi"