"""Tests for KB-isolated hybrid search API behavior."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from src.api.main import (
    _get_kb_reranker,
    _get_registry,
    _load_kb_hybrid_searcher,
    app,
)
from src.generation.grounded import REFUSAL
from src.generation.ollama import OllamaError
from src.ingestion.extractors import sha256_bytes
from src.knowledge_base_indexing import IndexingError, KnowledgeBaseIndexer
from src.knowledge_base_records import DocumentStore
from src.knowledge_bases import KnowledgeBaseRegistry
from src.retrieval.embeddings import EmbeddingService


class FakeModel:
    def encode(
        self,
        texts: list[str],
        batch_size: int = 32,
        convert_to_numpy: bool = True,
        normalize_embeddings: bool = True,
        show_progress_bar: bool = False,
    ) -> np.ndarray:
        vectors = []
        for text in texts:
            lowered = text.lower()
            vectors.append(
                [
                    float("orbital" in lowered) + 0.01,
                    float("oceanic" in lowered) + 0.01,
                    float(len(text) % 5 + 1),
                ]
            )
        return np.asarray(vectors, dtype=np.float32)


class FakeReranker:
    def rerank(self, query: str, candidates: list[dict[str, object]]):
        token = query.lower().split()[-1]
        return sorted(
            candidates,
            key=lambda item: token not in str(item["text"]).lower(),
        )


class RecordingProvider:
    def __init__(self) -> None:
        self.prompts: list[str] = []

    def generate(self, prompt: str, *, deadline: float) -> str:
        self.prompts.append(prompt)
        question = prompt.partition("Question:")[2].partition("\n\nPassages:")[0].lower()
        if "orbital" in question:
            return "ORBITAL navigation uses star charts [S1]."
        if "oceanic" in question:
            return REFUSAL
        return "This unsupported statement has no citation."


class UnavailableProvider:
    def generate(self, prompt: str, *, deadline: float) -> str:
        raise OllamaError("Ollama is unavailable")


def _add_document(
    registry: KnowledgeBaseRegistry,
    kb_id: str,
    filename: str,
    content: bytes,
) -> str:
    folder = registry.root / kb_id
    store = DocumentStore(folder, lock=registry.lock_for(kb_id))
    record = store.create(
        filename,
        Path(filename).suffix.lower(),
        sha256_bytes(content),
        len(content),
    )
    (folder / "documents" / record.internal_filename).write_bytes(content)
    return record.id


@pytest.fixture
def indexed_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    root = tmp_path / "kbs"
    monkeypatch.setenv("KB_ROOT", str(root))
    monkeypatch.setenv("EMBEDDING_MODEL", "test-model")
    _get_registry.cache_clear()
    _load_kb_hybrid_searcher.cache_clear()
    _get_kb_reranker.cache_clear()
    registry = _get_registry()
    registry.create("team-docs", "Team Docs")
    registry.create("other-docs", "Other Docs")
    team_id = _add_document(
        registry,
        "team-docs",
        "orbital-guide.md",
        b"# Orbital Guide\n\nORBITAL navigation uses star charts.\n",
    )
    other_id = _add_document(
        registry,
        "other-docs",
        "ocean-guide.md",
        b"# Ocean Guide\n\nOCEANIC navigation uses tide tables.\n",
    )
    embedder = EmbeddingService("test-model", model=FakeModel())
    indexer = KnowledgeBaseIndexer(registry, embedding_service=embedder)
    indexer.index_documents("team-docs", [team_id])
    indexer.index_documents("other-docs", [other_id])

    monkeypatch.setattr("src.api.main.get_embedding_service", lambda model: embedder)
    monkeypatch.setattr(
        "src.api.main.CrossEncoderReranker",
        lambda model: FakeReranker(),
    )
    with TestClient(app) as client:
        yield client, registry, team_id, other_id
    _load_kb_hybrid_searcher.cache_clear()
    _get_kb_reranker.cache_clear()
    _get_registry.cache_clear()


def test_search_returns_only_selected_knowledge_base_chunks(indexed_client) -> None:
    client, _, team_id, other_id = indexed_client

    team_response = client.post(
        "/knowledge-bases/team-docs/search",
        json={"query": "ORBITAL navigation", "top_k": 5},
    )
    other_response = client.post(
        "/knowledge-bases/other-docs/search",
        json={"query": "OCEANIC navigation", "top_k": 5},
    )

    assert team_response.status_code == other_response.status_code == 200
    team_results = team_response.json()["results"]
    other_results = other_response.json()["results"]
    assert {result["doc_id"] for result in team_results} == {team_id}
    assert {result["doc_id"] for result in other_results} == {other_id}
    assert not {result["doc_id"] for result in team_results} & {
        result["doc_id"] for result in other_results
    }


def test_vector_mode_uses_the_selected_knowledge_base(indexed_client) -> None:
    client, _, team_id, other_id = indexed_client

    response = client.post(
        "/knowledge-bases/team-docs/search",
        json={"query": "ORBITAL navigation", "mode": "vector"},
    )

    assert response.status_code == 200
    assert {item["doc_id"] for item in response.json()["results"]} == {team_id}
    assert other_id not in {item["doc_id"] for item in response.json()["results"]}


def test_ask_answers_from_selected_kb_and_cites_its_source(
    indexed_client,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, _, team_id, other_id = indexed_client
    provider = RecordingProvider()
    monkeypatch.setattr("src.api.main._get_llm_provider", lambda: provider)

    response = client.post(
        "/knowledge-bases/team-docs/ask",
        json={"question": "How does ORBITAL navigation work?"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["answerable"] is True
    assert payload["answer"] == "ORBITAL navigation uses star charts [S1]."
    assert {source["doc_id"] for source in payload["sources"]} == {team_id}
    assert other_id not in {source["doc_id"] for source in payload["sources"]}
    assert "[S1] ORBITAL navigation uses star charts." in provider.prompts[0]
    assert "OCEANIC navigation uses tide tables" not in provider.prompts[0]


def test_ask_retries_uncited_answer_with_same_kb_sources(
    indexed_client,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, _, team_id, _ = indexed_client

    class RetryingProvider:
        def __init__(self) -> None:
            self.prompts: list[str] = []
            self.responses = [
                "ORBITAL navigation uses star charts.",
                "ORBITAL navigation uses star charts [S1].",
            ]

        def generate(self, prompt: str, *, deadline: float) -> str:
            self.prompts.append(prompt)
            return self.responses.pop(0)

    provider = RetryingProvider()
    monkeypatch.setattr("src.api.main._get_llm_provider", lambda: provider)

    response = client.post(
        "/knowledge-bases/team-docs/ask",
        json={"question": "How does ORBITAL navigation work?"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["answerable"] is True
    assert payload["answer"] == "ORBITAL navigation uses star charts [S1]."
    assert {source["doc_id"] for source in payload["sources"]} == {team_id}
    assert len(provider.prompts) == 2
    passage = "[S1] ORBITAL navigation uses star charts."
    assert passage in provider.prompts[0]
    assert passage in provider.prompts[1]
    assert "Previous response:\nORBITAL navigation uses star charts." in provider.prompts[1]


def test_ask_refuses_when_evidence_exists_only_in_another_kb(
    indexed_client,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, _, team_id, other_id = indexed_client
    provider = RecordingProvider()
    monkeypatch.setattr("src.api.main._get_llm_provider", lambda: provider)

    response = client.post(
        "/knowledge-bases/team-docs/ask",
        json={"question": "How does OCEANIC navigation work?"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["answerable"] is False
    assert payload["answer"] == REFUSAL
    assert {source["doc_id"] for source in payload["sources"]} == {team_id}
    assert other_id not in {source["doc_id"] for source in payload["sources"]}
    passages = provider.prompts[0].partition("Passages:")[2]
    assert "OCEANIC navigation uses tide tables" not in passages


def test_ask_refuses_unsupported_uncited_generation(
    indexed_client,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, _, _, _ = indexed_client
    monkeypatch.setattr(
        "src.api.main._get_llm_provider",
        lambda: RecordingProvider(),
    )

    response = client.post(
        "/knowledge-bases/team-docs/ask",
        json={"question": "Explain quantum teleportation."},
    )

    assert response.status_code == 200
    assert response.json()["answerable"] is False
    assert response.json()["answer"] == REFUSAL


def test_ask_maps_ollama_failure_to_service_unavailable(
    indexed_client,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, _, _, _ = indexed_client
    monkeypatch.setattr(
        "src.api.main._get_llm_provider",
        lambda: UnavailableProvider(),
    )

    response = client.post(
        "/knowledge-bases/team-docs/ask",
        json={"question": "How does ORBITAL navigation work?"},
    )

    assert response.status_code == 503
    assert response.json() == {"detail": "Ollama is unavailable"}


def test_failed_document_delete_invalidates_cached_search_results(
    indexed_client,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, _, team_id, _ = indexed_client
    initial = client.post(
        "/knowledge-bases/team-docs/search",
        json={"query": "ORBITAL navigation"},
    )
    assert initial.status_code == 200
    service = client.app.state.kb_service

    def failed_rebuild(kb_id: str, document_ids: list[str]):
        corpus = _get_registry().root / kb_id / "processed" / "chunks.jsonl"
        corpus.write_text("", encoding="utf-8")
        raise IndexingError("test rebuild failure")

    monkeypatch.setattr(service.indexer, "index_documents", failed_rebuild)
    deletion = client.delete(
        f"/knowledge-bases/team-docs/documents/{team_id}"
    )

    assert deletion.status_code == 503
    unavailable = client.post(
        "/knowledge-bases/team-docs/search",
        json={"query": "ORBITAL navigation"},
    )
    assert unavailable.status_code == 503


def test_search_reports_unknown_or_unbuilt_knowledge_bases(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("KB_ROOT", str(tmp_path / "kbs"))
    _get_registry.cache_clear()
    _load_kb_hybrid_searcher.cache_clear()
    registry = _get_registry()
    registry.create("empty-kb", "Empty KB")

    with TestClient(app) as client:
        unknown = client.post(
            "/knowledge-bases/missing/search",
            json={"query": "content"},
        )
        unbuilt = client.post(
            "/knowledge-bases/empty-kb/search",
            json={"query": "content"},
        )

    assert unknown.status_code == 404
    assert unbuilt.status_code == 503
    _load_kb_hybrid_searcher.cache_clear()
    _get_registry.cache_clear()
