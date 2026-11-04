"""Tests for Phase 1 API behavior."""

from fastapi.testclient import TestClient
from pytest import MonkeyPatch

from src.api.main import app


def test_health_endpoint_returns_healthy_status() -> None:
    """The liveness endpoint should remain dependency-free and stable."""
    client = TestClient(app)

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "healthy"}


def test_config_endpoint_returns_safe_default_configuration(monkeypatch: MonkeyPatch) -> None:
    """The public config endpoint must expose defaults without secret settings."""
    for setting in (
        "EMBEDDING_MODEL",
        "RERANK_MODEL",
        "CHUNK_SIZE",
        "CHUNK_OVERLAP",
        "TOP_N_CANDIDATES",
        "RERANK_CANDIDATES",
        "FINAL_TOP_K",
        "RRF_K",
        "LLM_PROVIDER",
    ):
        monkeypatch.delenv(setting, raising=False)

    client = TestClient(app)

    response = client.get("/config")

    assert response.status_code == 200
    assert response.json() == {
        "embedding_model": "BAAI/bge-small-en-v1.5",
        "rerank_model": "cross-encoder/ms-marco-MiniLM-L-6-v2",
        "chunk_size": 400,
        "chunk_overlap": 50,
        "top_n_candidates": 50,
        "rerank_candidates": 30,
        "final_top_k": 5,
        "rrf_k": 60,
        "llm_provider": "anthropic",
    }


def test_search_returns_clear_error_when_index_is_missing(monkeypatch: MonkeyPatch) -> None:
    """Vector search should not pretend to be available before indexing completes."""
    monkeypatch.setenv("VECTOR_INDEX_DIR", "missing-index-directory")
    from src.api.main import _get_vector_searcher

    _get_vector_searcher.cache_clear()
    client = TestClient(app)

    response = client.post("/search", json={"query": "How do dependencies work?"})

    assert response.status_code == 503
    assert response.json() == {"detail": "Vector index is not built"}
