"""End-to-end tests for isolated knowledge-base upload, indexing, search, and recovery."""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from threading import Event, Thread

import numpy as np
import pytest
from fastapi.testclient import TestClient

from src.api.main import (
    _get_kb_reranker,
    _get_registry,
    _load_kb_hybrid_searcher,
    app,
)
from src.knowledge_base_indexing import KnowledgeBaseIndexer
from src.knowledge_base_records import DocumentStore, JobStore
from src.knowledge_base_service import KnowledgeBaseService
from src.knowledge_bases import KnowledgeBaseRegistry
from src.retrieval.embeddings import EmbeddingService


class ControlledModel:
    def __init__(self) -> None:
        self.block_keyword: str | None = None
        self.started = Event()
        self.release = Event()
        self.release.set()

    def encode(
        self,
        texts: list[str],
        batch_size: int = 32,
        convert_to_numpy: bool = True,
        normalize_embeddings: bool = True,
        show_progress_bar: bool = False,
    ) -> np.ndarray:
        if self.block_keyword and any(
            self.block_keyword.lower() in text.lower() for text in texts
        ):
            self.started.set()
            if not self.release.wait(10):
                raise TimeoutError("test embedding block was not released")
        vectors = []
        for text in texts:
            lowered = text.lower()
            vectors.append(
                [
                    float("orbital" in lowered) + 0.01,
                    float("oceanic" in lowered) + 0.01,
                    float(len(text) % 7 + 1),
                ]
            )
        return np.asarray(vectors, dtype=np.float32)


class StableReranker:
    def rerank(self, query: str, candidates: list[dict[str, object]]):
        return candidates


@pytest.fixture
def backend(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    root = tmp_path / "kbs"
    monkeypatch.setenv("KB_ROOT", str(root))
    monkeypatch.setenv("EMBEDDING_MODEL", "integration-model")
    _get_registry.cache_clear()
    _load_kb_hybrid_searcher.cache_clear()
    _get_kb_reranker.cache_clear()
    registry = _get_registry()
    model = ControlledModel()
    embedder = EmbeddingService("integration-model", model=model)

    monkeypatch.setattr(
        "src.api.main.KnowledgeBaseService",
        lambda value: KnowledgeBaseService(value, embedding_service=embedder),
    )
    monkeypatch.setattr(
        "src.api.main.get_embedding_service",
        lambda model_name: embedder,
    )
    monkeypatch.setattr(
        "src.api.main.CrossEncoderReranker",
        lambda model_name: StableReranker(),
    )
    yield registry, model
    _load_kb_hybrid_searcher.cache_clear()
    _get_kb_reranker.cache_clear()
    _get_registry.cache_clear()


def _create_kb(client: TestClient, kb_id: str) -> None:
    response = client.post(
        "/knowledge-bases",
        json={"id": kb_id, "name": kb_id.title()},
    )
    assert response.status_code == 201


def _wait_for_status(
    client: TestClient,
    url: str,
    field: str,
    status: str,
    timeout: float = 10,
) -> dict[str, object]:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        response = client.get(url)
        if response.status_code == 200:
            payload = response.json()
            value = payload[0] if isinstance(payload, list) else payload
            if value[field] == status:
                return value
        time.sleep(0.02)
    raise AssertionError(f"{url} did not reach status {status}")


def _store_upload(
    registry: KnowledgeBaseRegistry,
    kb_id: str,
    filename: str,
    text: bytes,
) -> str:
    folder = registry.root / kb_id
    record = DocumentStore(folder).create(
        filename,
        Path(filename).suffix.lower(),
        hashlib.sha256(text).hexdigest(),
        len(text),
    )
    (folder / "documents" / record.internal_filename).write_bytes(text)
    return record.id


def test_upload_index_search_delete_and_concurrent_kb_isolation(
    backend,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    registry, model = backend
    model.release.clear()
    from src import knowledge_base_indexing

    original_chunking = knowledge_base_indexing.document_to_chunks

    def pause_team_chunking(*args: object, **kwargs: object):
        if kwargs.get("source") == "team.md":
            model.started.set()
            if not model.release.wait(10):
                raise TimeoutError("test chunking block was not released")
        return original_chunking(*args, **kwargs)

    monkeypatch.setattr(
        knowledge_base_indexing,
        "document_to_chunks",
        pause_team_chunking,
    )
    with TestClient(app) as client:
        _create_kb(client, "team-docs")
        _create_kb(client, "other-docs")

        team_upload = client.post(
            "/knowledge-bases/team-docs/documents",
            files={
                "file": (
                    "team.md",
                    b"# Team\n\nBLOCKING ORBITAL knowledge.\n",
                    "text/markdown",
                )
            },
        )
        assert team_upload.status_code == 201
        team_document_id = team_upload.json()["document"]["id"]
        team_job_id = team_upload.json()["job"]["id"]
        assert team_upload.json()["document"]["status"] == "queued"
        assert team_upload.json()["job"]["status"] == "queued"
        assert model.started.wait(5)

        team_folder = registry.root / "team-docs"
        persisted_document = json.loads(
            (team_folder / "documents.json").read_text(encoding="utf-8")
        )[0]
        persisted_job = json.loads(
            (team_folder / "jobs" / f"{team_job_id}.json").read_text(encoding="utf-8")
        )
        assert persisted_document["status"] == "processing"
        assert persisted_job["status"] == "processing"

        other_upload = client.post(
            "/knowledge-bases/other-docs/documents",
            files={
                "file": (
                    "other.md",
                    b"# Other\n\nOCEANIC documentation.\n",
                    "text/markdown",
                )
            },
        )
        assert other_upload.status_code == 201
        other_document_id = other_upload.json()["document"]["id"]
        other_job_id = other_upload.json()["job"]["id"]
        _wait_for_status(
            client,
            "/knowledge-bases/other-docs/documents",
            "status",
            "ready",
        )
        assert client.get(
            f"/knowledge-bases/other-docs/jobs/{other_job_id}"
        ).json()["status"] == "ready"

        other_search = client.post(
            "/knowledge-bases/other-docs/search",
            json={"query": "OCEANIC documentation"},
        )
        assert other_search.status_code == 200
        assert {item["doc_id"] for item in other_search.json()["results"]} == {
            other_document_id
        }

        search_started = Event()
        search_finished = Event()
        search_responses: list[object] = []

        def search_blocked_knowledge_base() -> None:
            search_started.set()
            search_responses.append(
                client.post(
                    "/knowledge-bases/team-docs/search",
                    json={"query": "ORBITAL knowledge"},
                )
            )
            search_finished.set()

        search_thread = Thread(target=search_blocked_knowledge_base, daemon=True)
        search_thread.start()
        assert search_started.wait(2)
        assert not search_finished.wait(0.1)
        model.release.set()
        search_thread.join(timeout=10)
        assert search_finished.is_set()
        team_search = search_responses[0]
        assert team_search.status_code == 200
        assert {item["doc_id"] for item in team_search.json()["results"]} == {
            team_document_id
        }
        team_record = _wait_for_status(
            client,
            "/knowledge-bases/team-docs/documents",
            "status",
            "ready",
        )
        assert team_record["chunk_count"] > 0
        assert client.get(
            f"/knowledge-bases/team-docs/jobs/{team_job_id}"
        ).json()["status"] == "ready"

        chunk_file = team_folder / "processed" / f"{team_document_id}.jsonl"
        stored_file = team_folder / "documents" / persisted_document["internal_filename"]
        deletion = client.delete(
            f"/knowledge-bases/team-docs/documents/{team_document_id}"
        )
        assert deletion.status_code == 204
        assert not chunk_file.exists()
        assert not stored_file.exists()
        assert client.get("/knowledge-bases/team-docs/documents").json() == []
        assert client.post(
            "/knowledge-bases/team-docs/search",
            json={"query": "ORBITAL knowledge"},
        ).status_code == 503
        still_isolated = client.post(
            "/knowledge-bases/other-docs/search",
            json={"query": "OCEANIC documentation"},
        )
        assert still_isolated.status_code == 200
        assert {item["doc_id"] for item in still_isolated.json()["results"]} == {
            other_document_id
        }


def test_queued_job_is_recovered_after_restart(backend) -> None:
    registry, _ = backend
    registry.create("recover-kb", "Recover KB")
    document_id = _store_upload(
        registry,
        "recover-kb",
        "recover.md",
        b"# Recovery\n\nQueued recovery content.\n",
    )
    job = JobStore(registry.root / "recover-kb").create(
        "recover-kb", [document_id]
    )

    with TestClient(app) as client:
        recovered = _wait_for_status(
            client,
            f"/knowledge-bases/recover-kb/jobs/{job.id}",
            "status",
            "ready",
        )
        assert recovered["document_ids"] == [document_id]
        listed = client.get("/knowledge-bases/recover-kb/documents").json()
        assert listed[0]["status"] == "ready"


def test_interrupted_processing_is_marked_failed_and_valid_index_survives(
    backend,
) -> None:
    registry, _ = backend
    registry.create("interrupted-kb", "Interrupted KB")
    document_id = _store_upload(
        registry,
        "interrupted-kb",
        "interrupted.md",
        b"# Existing\n\nPreviously indexed content.\n",
    )
    folder = registry.root / "interrupted-kb"
    embedder = EmbeddingService(
        "integration-model",
        model=ControlledModel(),
    )
    indexer = KnowledgeBaseIndexer(registry, embedding_service=embedder)
    indexer.index_documents("interrupted-kb", [document_id])
    docs = DocumentStore(folder)
    docs.update(document_id, "processing")
    jobs = JobStore(folder)
    job = jobs.create("interrupted-kb", [document_id])
    jobs.update(job.id, "processing")
    current_index = folder / "index" / "current"
    assert current_index.is_dir()

    with TestClient(app) as client:
        assert client.get(
            f"/knowledge-bases/interrupted-kb/jobs/{job.id}"
        ).json()["status"] == "failed"
        listed = client.get("/knowledge-bases/interrupted-kb/documents").json()
        assert listed[0]["status"] == "failed"
        assert "interrupted by restart" in listed[0]["error"]
        assert current_index.is_dir()
