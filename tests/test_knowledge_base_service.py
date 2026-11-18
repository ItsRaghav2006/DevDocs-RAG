"""Tests for per-knowledge-base job routing, recovery, and safe deletion."""

from __future__ import annotations

import os
import time
from pathlib import Path

import numpy as np
import pytest

from src.ingestion.extractors import sha256_bytes
from src.knowledge_base_indexing import KnowledgeBaseIndexer
from src.knowledge_base_records import DocumentStore, JobStore
from src.knowledge_base_service import (
    DocumentBusyError,
    JobDispatchError,
    KnowledgeBaseBusyError,
    KnowledgeBaseService,
)
from src.knowledge_bases import KnowledgeBaseRegistry
from src.retrieval.embeddings import EmbeddingService
from src.retrieval.vector_store import VectorStore


class FakeModel:
    """Deterministic stand-in for a Sentence Transformer model."""

    def encode(
        self,
        texts: list[str],
        batch_size: int = 32,
        convert_to_numpy: bool = True,
        normalize_embeddings: bool = True,
        show_progress_bar: bool = False,
    ) -> np.ndarray:
        return np.asarray(
            [[1.0, float(len(text) % 5 + 1)] for text in texts],
            dtype=np.float32,
        )


def _registry(tmp_path: Path) -> KnowledgeBaseRegistry:
    registry = KnowledgeBaseRegistry(tmp_path / "kbs")
    registry.create("team-docs", "Team Docs")
    registry.create("other-kb", "Other KB")
    return registry


def _service(
    registry: KnowledgeBaseRegistry, **kwargs: object
) -> KnowledgeBaseService:
    embedder = EmbeddingService(model_name="test-model", model=FakeModel())
    indexer = KnowledgeBaseIndexer(registry, embedding_service=embedder)
    return KnowledgeBaseService(registry, indexer=indexer, **kwargs)


def _upload(
    registry: KnowledgeBaseRegistry, kb_id: str, filename: str, content: bytes
) -> str:
    folder = registry.root / kb_id
    store = DocumentStore(folder)
    record = store.create(
        filename,
        Path(filename).suffix.lower(),
        sha256_bytes(content),
        len(content),
    )
    (folder / "documents" / record.internal_filename).write_bytes(content)
    return record.id


def _wait_for(
    store: JobStore, job_id: str, statuses: tuple[str, ...] = ("ready", "failed")
) -> str:
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        status = store.get(job_id).status
        if status in statuses:
            return status
        time.sleep(0.02)
    raise AssertionError(f"job {job_id} did not reach {statuses}")


def _vector_count(registry: KnowledgeBaseRegistry, kb_id: str) -> int:
    return VectorStore.load(
        registry.root / kb_id / "index" / "current", name=kb_id
    ).vector_count


def test_jobs_are_routed_to_their_own_knowledge_base(tmp_path: Path) -> None:
    """Each worker uses the bound knowledge base's job store and index."""
    registry = _registry(tmp_path)
    first = _upload(registry, "team-docs", "one.md", b"# One\n\nTeam content.\n")
    second = _upload(registry, "other-kb", "two.md", b"# Two\n\nOther content.\n")
    service = _service(registry)
    service.start()
    try:
        team_job = service.create_job("team-docs", [first])
        other_job = service.create_job("other-kb", [second])

        assert _wait_for(JobStore(registry.root / "team-docs"), team_job.id) == "ready"
        assert _wait_for(JobStore(registry.root / "other-kb"), other_job.id) == "ready"
        assert _vector_count(registry, "team-docs") == 1
        assert _vector_count(registry, "other-kb") == 1
        assert [job.id for job in JobStore(registry.root / "team-docs").list()] == [
            team_job.id
        ]
        assert [job.id for job in JobStore(registry.root / "other-kb").list()] == [
            other_job.id
        ]
    finally:
        service.stop()


def test_startup_recovers_interrupted_jobs_documents_and_index(tmp_path: Path) -> None:
    """Restart recovery fails stuck work but restores the last valid index."""
    registry = _registry(tmp_path)
    document = _upload(registry, "team-docs", "one.md", b"# One\n\nContent.\n")
    folder = registry.root / "team-docs"
    _service(registry).indexer.index_documents("team-docs", [document])
    index_root = folder / "index"
    os.replace(index_root / "current", index_root / ".previous-interrupted")
    (index_root / ".staging-abandoned").mkdir()
    DocumentStore(folder).update(document, "processing")
    jobs = JobStore(folder)
    job = jobs.create("team-docs", [document]).id
    jobs.update(job, "processing")

    service = _service(registry)
    service.start()
    try:
        recovered_job = jobs.get(job)
        assert recovered_job.status == "failed"
        assert "interrupted by restart" in (recovered_job.error or "")
        recovered_document = DocumentStore(folder).get(document)
        assert recovered_document.status == "failed"
        assert not (index_root / ".staging-abandoned").exists()
        assert _vector_count(registry, "team-docs") == 1
    finally:
        service.stop()


def test_startup_reenqueues_jobs_that_never_reached_a_worker(tmp_path: Path) -> None:
    """A queued job left over from a previous process is executed on startup."""
    registry = _registry(tmp_path)
    document = _upload(registry, "team-docs", "one.md", b"# One\n\nContent.\n")
    folder = registry.root / "team-docs"
    jobs = JobStore(folder)
    job = jobs.create("team-docs", [document])

    service = _service(registry)
    service.start()
    try:
        assert _wait_for(jobs, job.id) == "ready"
        assert _vector_count(registry, "team-docs") == 1
    finally:
        service.stop()


def test_create_job_requires_a_running_service(tmp_path: Path) -> None:
    """Jobs cannot be queued before startup recovery has run."""
    registry = _registry(tmp_path)
    document = _upload(registry, "team-docs", "one.md", b"# One\n\nContent.\n")
    service = _service(registry)

    with pytest.raises(JobDispatchError, match="not running"):
        service.create_job("team-docs", [document])
    assert JobStore(registry.root / "team-docs").list() == []


class _FullWorker:
    """Worker stub whose bounded queue always rejects new work."""

    def submit(self, job_id: str) -> bool:
        return False


def test_job_is_failed_when_it_cannot_be_dispatched(tmp_path: Path) -> None:
    """A job that never reaches the queue cannot linger as permanently queued."""
    registry = _registry(tmp_path)
    document = _upload(registry, "team-docs", "one.md", b"# One\n\nContent.\n")
    service = _service(registry)
    service.start()
    worker = service._worker_for("team-docs")
    worker.shutdown()
    service._pool["team-docs"] = _FullWorker()
    try:
        with pytest.raises(JobDispatchError, match="queue is full"):
            service.create_job("team-docs", [document])
        stored = JobStore(registry.root / "team-docs").list()
        assert [job.status for job in stored] == ["failed"]
        assert "unable to enqueue" in (stored[0].error or "")
    finally:
        service._pool.pop("team-docs", None)
        service.stop()


def test_delete_document_is_refused_while_it_is_busy(tmp_path: Path) -> None:
    """Active jobs and in-flight documents block deletion."""
    registry = _registry(tmp_path)
    document = _upload(registry, "team-docs", "one.md", b"# One\n\nContent.\n")
    folder = registry.root / "team-docs"
    jobs = JobStore(folder)
    job = jobs.create("team-docs", [document])
    service = _service(registry)

    with pytest.raises(DocumentBusyError, match="active job"):
        service.delete_document("team-docs", document)

    jobs.update(job.id, "failed")
    DocumentStore(folder).update(document, "processing")
    with pytest.raises(DocumentBusyError, match="being processed"):
        service.delete_document("team-docs", document)
    assert DocumentStore(folder).get(document).status == "processing"


def test_delete_document_rebuilds_the_remaining_index(tmp_path: Path) -> None:
    """Removing one upload rebuilds the knowledge base from its remaining documents."""
    registry = _registry(tmp_path)
    first = _upload(registry, "team-docs", "one.md", b"# One\n\nFirst.\n")
    second = _upload(registry, "team-docs", "two.md", b"# Two\n\nSecond.\n")
    service = _service(registry)
    service.indexer.index_documents("team-docs", [first, second])
    assert _vector_count(registry, "team-docs") == 2

    service.delete_document("team-docs", first)

    assert _vector_count(registry, "team-docs") == 1
    assert DocumentStore(registry.root / "team-docs").get(second).status == "ready"
    with pytest.raises(KeyError):
        DocumentStore(registry.root / "team-docs").get(first)
    assert not any((registry.root / "team-docs" / "documents").glob(f"{first}*"))


def test_delete_knowledge_base_refuses_active_jobs(tmp_path: Path) -> None:
    """A knowledge base with queued or processing jobs is never torn down."""
    registry = _registry(tmp_path)
    document = _upload(registry, "team-docs", "one.md", b"# One\n\nContent.\n")
    folder = registry.root / "team-docs"
    jobs = JobStore(folder)
    job = jobs.create("team-docs", [document])
    service = _service(registry)

    with pytest.raises(KnowledgeBaseBusyError, match="active jobs"):
        service.delete_knowledge_base("team-docs")
    assert folder.is_dir()

    jobs.update(job.id, "failed")
    service.delete_knowledge_base("team-docs")

    assert not folder.exists()
    assert (registry.root / "other-kb").is_dir()
    with pytest.raises(KeyError):
        registry.get("team-docs")


def test_stop_drains_accepted_jobs_and_rejects_new_work(tmp_path: Path) -> None:
    """Shutdown completes in-flight jobs and closes the service to new ones."""
    registry = _registry(tmp_path)
    document = _upload(registry, "team-docs", "one.md", b"# One\n\nContent.\n")
    folder = registry.root / "team-docs"
    service = _service(registry)
    service.start()
    service.start()
    job = service.create_job("team-docs", [document])

    service.stop()
    service.stop()

    assert not service.started
    assert JobStore(folder).get(job.id).status == "ready"
    with pytest.raises(JobDispatchError, match="not running"):
        service.create_job("team-docs", [document])
