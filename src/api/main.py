"""FastAPI application entry point."""

import os
from functools import lru_cache
from pathlib import Path
from time import perf_counter

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from src.api.schemas import (
    AskRequest,
    AskResponse,
    SearchRequest,
    SearchResponse,
    SearchResultResponse,
)
from src.generation.grounded import build_prompt, validate_answer
from src.generation.ollama import OllamaError, OllamaProvider
from src.retrieval.bm25_search import BM25Searcher
from src.retrieval.embeddings import DEFAULT_EMBEDDING_MODEL, EmbeddingError
from src.retrieval.hybrid_search import HybridSearcher
from src.retrieval.reranker import DEFAULT_RERANK_MODEL, CrossEncoderReranker
from src.retrieval.search import VectorSearcher
from src.retrieval.vector_store import IndexArtifactError


class HealthResponse(BaseModel):
    """Response returned when the service is available."""

    status: str


class ConfigResponse(BaseModel):
    """Public, non-secret retrieval settings used by the application."""

    embedding_model: str
    rerank_model: str
    chunk_size: int
    chunk_overlap: int
    top_n_candidates: int
    rerank_candidates: int
    final_top_k: int
    rrf_k: int
    llm_provider: str


def _get_int_setting(name: str, default: int) -> int:
    """Read a non-secret integer setting, falling back to its documented default."""
    raw_value = os.getenv(name)
    return int(raw_value) if raw_value is not None else default


def get_public_config() -> ConfigResponse:
    """Return experiment settings while deliberately excluding credentials and URLs."""
    return ConfigResponse(
        embedding_model=os.getenv("EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5"),
        rerank_model=os.getenv("RERANK_MODEL", "cross-encoder/ms-marco-MiniLM-L-6-v2"),
        chunk_size=_get_int_setting("CHUNK_SIZE", 400),
        chunk_overlap=_get_int_setting("CHUNK_OVERLAP", 50),
        top_n_candidates=_get_int_setting("TOP_N_CANDIDATES", 50),
        rerank_candidates=_get_int_setting("RERANK_CANDIDATES", 30),
        final_top_k=_get_int_setting("FINAL_TOP_K", 5),
        rrf_k=_get_int_setting("RRF_K", 60),
        llm_provider=os.getenv("LLM_PROVIDER", "anthropic"),
    )


@lru_cache(maxsize=1)
def _get_vector_searcher() -> VectorSearcher:
    """Load the local vector search artifacts once, after they have been built."""
    index_directory = Path(os.getenv("VECTOR_INDEX_DIR", "data/index"))
    model_name = os.getenv("EMBEDDING_MODEL", DEFAULT_EMBEDDING_MODEL)
    return VectorSearcher.from_directory(index_directory, model_name=model_name)


@lru_cache(maxsize=1)
def _get_hybrid_searcher() -> HybridSearcher:
    corpus_path = Path(os.getenv("PROCESSED_CHUNKS_PATH", "data/processed/fastapi_chunks.jsonl"))
    return HybridSearcher(
        _get_vector_searcher(),
        BM25Searcher.from_jsonl(corpus_path),
        CrossEncoderReranker(os.getenv("RERANK_MODEL", DEFAULT_RERANK_MODEL)),
        candidate_limit=_get_int_setting("TOP_N_CANDIDATES", 50),
        rerank_limit=_get_int_setting("RERANK_CANDIDATES", 30),
        rrf_k=_get_int_setting("RRF_K", 60),
    )


@lru_cache(maxsize=1)
def _get_llm_provider() -> OllamaProvider:
    return OllamaProvider(
        os.getenv("OLLAMA_BASE_URL", "http://host.docker.internal:11434"),
        os.getenv("LLM_MODEL", "qwen2.5:3b"),
        _get_int_setting("LLM_TIMEOUT_SECONDS", 120),
    )


app = FastAPI(
    title="DevDocs RAG",
    version="0.1.0",
    description="Hybrid developer-documentation search and cited Q&A system.",
)


@app.get("/health", response_model=HealthResponse, tags=["system"])
def health_check() -> HealthResponse:
    """Return a lightweight liveness response without loading future indexes."""
    return HealthResponse(status="healthy")


@app.get("/config", response_model=ConfigResponse, tags=["system"])
def get_config() -> ConfigResponse:
    """Expose active, safe configuration for retrieval experiment reproducibility."""
    return get_public_config()


@app.post("/search", response_model=SearchResponse, tags=["search"])
def vector_search(request: SearchRequest) -> SearchResponse:
    """Run vector-only or Phase 4 hybrid retrieval."""
    start = perf_counter()
    try:
        if request.mode == "vector":
            results = _get_vector_searcher().search(request.query, top_k=request.top_k)
            timings = {"total": (perf_counter() - start) * 1_000}
        else:
            response = _get_hybrid_searcher().search(request.query, top_k=request.top_k)
            results = response.results
            timings = response.timings_ms
    except FileNotFoundError as error:
        raise HTTPException(status_code=503, detail="Vector index is not built") from error
    except IndexArtifactError as error:
        detail = f"Vector index is incompatible: {error}"
        raise HTTPException(status_code=503, detail=detail) from error
    except (EmbeddingError, ValueError) as error:
        raise HTTPException(status_code=422, detail=str(error)) from error

    return SearchResponse(
        results=[
            SearchResultResponse(score=result.score, **result.metadata)
            if hasattr(result, "metadata")
            else SearchResultResponse(**result)
            for result in results
        ],
        timings_ms=timings,
    )


@app.post("/ask", response_model=AskResponse, tags=["generation"])
def ask(request: AskRequest) -> AskResponse:
    """Retrieve evidence and generate a citation-validated local answer."""
    started = perf_counter()
    try:
        retrieval = _get_hybrid_searcher().search(request.question, top_k=request.top_k)
        sources = retrieval.results
        raw_answer = _get_llm_provider().generate(build_prompt(request.question, sources))
    except (FileNotFoundError, IndexArtifactError) as error:
        raise HTTPException(
            status_code=503, detail="Retrieval artifacts are unavailable"
        ) from error
    except OllamaError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    answer, answerable = validate_answer(raw_answer, len(sources))
    return AskResponse(
        answer=answer,
        answerable=answerable,
        sources=[SearchResultResponse(**source) for source in sources],
        timings_ms={**retrieval.timings_ms, "total": (perf_counter() - started) * 1_000},
    )
