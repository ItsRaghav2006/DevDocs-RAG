"""FastAPI application entry point."""

import os

from fastapi import FastAPI
from pydantic import BaseModel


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
