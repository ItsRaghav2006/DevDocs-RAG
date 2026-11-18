"""Tests for Phase 1 API behavior."""

from types import SimpleNamespace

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
        "llm_provider": "ollama",
    }


def test_config_ignores_legacy_provider_override(monkeypatch: MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")

    response = TestClient(app).get("/config")

    assert response.status_code == 200
    assert response.json()["llm_provider"] == "ollama"


def test_search_returns_clear_error_when_index_is_missing(monkeypatch: MonkeyPatch) -> None:
    """Vector search should not pretend to be available before indexing completes."""
    monkeypatch.setenv("VECTOR_INDEX_DIR", "missing-index-directory")
    from src.api.main import _get_vector_searcher

    _get_vector_searcher.cache_clear()
    client = TestClient(app)

    response = client.post("/search", json={"query": "How do dependencies work?"})

    assert response.status_code == 503
    assert response.json() == {"detail": "Vector index is not built"}


def test_global_ask_uses_explicit_source_citations(monkeypatch: MonkeyPatch) -> None:
    source = {
        "chunk_id": "chunk-1",
        "doc_id": "doc-1",
        "source": "guide.md",
        "heading_path": [],
        "text": "Dependencies are declared with Depends.",
        "token_count": 6,
        "score": 0.9,
    }

    class FakeProvider:
        def __init__(self) -> None:
            self.prompts: list[str] = []
            self.responses = [
                "Declare dependencies with Depends.",
                "Declare dependencies with Depends. [S1]",
            ]

        def generate(self, prompt: str, *, deadline: float) -> str:
            self.prompts.append(prompt)
            return self.responses.pop(0)

    provider = FakeProvider()
    monkeypatch.setattr(
        "src.api.main._get_hybrid_searcher",
        lambda: SimpleNamespace(
            search=lambda question, top_k: SimpleNamespace(
                results=[source], timings_ms={}
            )
        ),
    )
    monkeypatch.setattr("src.api.main._get_llm_provider", lambda: provider)

    response = TestClient(app).post(
        "/ask",
        json={"question": "How do dependencies work?"},
    )

    assert response.status_code == 200
    assert response.json()["answerable"] is True
    assert response.json()["answer"] == "Declare dependencies with Depends. [S1]"
    assert len(provider.prompts) == 2
    assert "[S1] Dependencies are declared with Depends." in provider.prompts[0]
    assert "[S1] Dependencies are declared with Depends." in provider.prompts[1]
    assert "Previous response:\nDeclare dependencies with Depends." in provider.prompts[1]
