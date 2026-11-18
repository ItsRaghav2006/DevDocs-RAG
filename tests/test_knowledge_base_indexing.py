"""Tests for per-knowledge-base indexing, isolation, and index recovery."""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

import numpy as np
import pytest

from src.ingestion.extractors import sha256_bytes
from src.knowledge_base_indexing import (
    IndexingError,
    KnowledgeBaseIndexer,
    recover_index_directory,
)
from src.knowledge_base_records import DocumentStore, JobStore
from src.knowledge_base_service import KnowledgeBaseService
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


def _indexer(registry: KnowledgeBaseRegistry, **kwargs: object) -> KnowledgeBaseIndexer:
    embedder = EmbeddingService(model_name="test-model", model=FakeModel())
    return KnowledgeBaseIndexer(registry, embedding_service=embedder, **kwargs)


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


def _chunk_ids(folder: Path) -> set[str]:
    path = folder / "processed" / "chunks.jsonl"
    return {
        json.loads(line)["chunk_id"]
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    }


def _load(registry: KnowledgeBaseRegistry, kb_id: str) -> VectorStore:
    return VectorStore.load(registry.root / kb_id / "index" / "current", name=kb_id)


def test_index_builds_isolated_persistent_indexes(tmp_path: Path) -> None:
    """Each knowledge base keeps its own chunks, vectors, and reloadable artifacts."""
    registry = _registry(tmp_path)
    content = b"# Guide\n\nFastAPI dependency injection.\n"
    first = _upload(registry, "team-docs", "guide.md", content)
    second = _upload(registry, "other-kb", "guide.md", content)

    indexer = _indexer(registry)
    first_result = indexer.index_documents("team-docs", [first])
    second_result = indexer.index_documents("other-kb", [second])

    assert first_result.vector_count == first_result.chunk_count == 1
    assert second_result.vector_count == second_result.chunk_count == 1
    assert _chunk_ids(registry.root / "team-docs").isdisjoint(
        _chunk_ids(registry.root / "other-kb")
    )

    team_index = _load(registry, "team-docs")
    other_index = _load(registry, "other-kb")
    assert {record["doc_id"] for record in team_index.metadata} == {first}
    assert {record["doc_id"] for record in other_index.metadata} == {second}
    assert (registry.root / "team-docs" / "processed" / f"{first}.jsonl").is_file()


def test_documents_become_ready_and_failures_stay_isolated(tmp_path: Path) -> None:
    """One broken upload must not discard the documents that did process."""
    registry = _registry(tmp_path)
    good = _upload(registry, "team-docs", "notes.txt", b"First paragraph.\n\nSecond.\n")
    broken = _upload(registry, "team-docs", "broken.docx", b"PKnot-a-real-docx")

    result = _indexer(registry).index_documents("team-docs", [good, broken])

    store = DocumentStore(registry.root / "team-docs")
    assert store.get(good).status == "ready"
    assert store.get(good).chunk_count == 1
    assert store.get(broken).status == "failed"
    assert store.get(broken).error
    assert set(result.failed_documents) == {broken}
    assert result.vector_count == 1
    assert _load(registry, "team-docs").vector_count == 1


def test_reindex_is_idempotent_and_includes_earlier_documents(tmp_path: Path) -> None:
    """Rebuilding keeps stable chunk ids and retains previously indexed documents."""
    registry = _registry(tmp_path)
    first = _upload(registry, "team-docs", "one.md", b"# One\n\nFirst document.\n")
    second = _upload(registry, "team-docs", "two.md", b"# Two\n\nSecond document.\n")
    indexer = _indexer(registry)

    indexer.index_documents("team-docs", [first])
    after_first = _chunk_ids(registry.root / "team-docs")
    indexer.index_documents("team-docs", [second])
    after_second = _chunk_ids(registry.root / "team-docs")
    indexer.index_documents("team-docs", [first, second])
    rebuilt = _chunk_ids(registry.root / "team-docs")

    assert after_first < after_second
    assert rebuilt == after_second
    assert _load(registry, "team-docs").vector_count == 2


def test_job_callback_uses_the_bound_knowledge_base(tmp_path: Path) -> None:
    """A job is resolved through its own knowledge base and cannot be misrouted."""
    registry = _registry(tmp_path)
    document = _upload(registry, "team-docs", "one.md", b"# One\n\nContent.\n")
    indexer = _indexer(registry)
    job = JobStore(registry.root / "team-docs").create("team-docs", [document])

    result = indexer.index_job("team-docs", job.id)
    assert result.failed_documents == {}
    assert _load(registry, "team-docs").vector_count == 1

    foreign = JobStore(registry.root / "team-docs").create("other-kb", [document])
    with pytest.raises(IndexingError, match="does not belong"):
        indexer.index_job("team-docs", foreign.id)


def test_failed_document_makes_the_job_fail_with_its_reason(tmp_path: Path) -> None:
    """The worker records a failed job while the healthy document stays indexed."""
    registry = _registry(tmp_path)
    good = _upload(registry, "team-docs", "notes.txt", b"Working text.\n")
    broken = _upload(registry, "team-docs", "broken.docx", b"PKnot-a-real-docx")
    job = JobStore(registry.root / "team-docs").create("team-docs", [good, broken])

    with pytest.raises(IndexingError, match="failed to index"):
        _indexer(registry).index_job("team-docs", job.id)

    assert _load(registry, "team-docs").vector_count == 1
    assert DocumentStore(registry.root / "team-docs").get(good).status == "ready"


def test_unknown_document_is_reported_as_a_failure(tmp_path: Path) -> None:
    """A stale document id fails cleanly instead of corrupting the corpus."""
    registry = _registry(tmp_path)

    result = _indexer(registry).index_documents("team-docs", ["missing-document"])

    assert result.failed_documents == {"missing-document": "document does not exist"}
    assert result.vector_count == 0
    assert result.index_path is None


def test_built_in_knowledge_base_is_read_only(tmp_path: Path) -> None:
    """The FastAPI corpus can never be rewritten by the upload pipeline."""
    registry = _registry(tmp_path)

    with pytest.raises(PermissionError, match="read-only"):
        _indexer(registry).index_documents("fastapi", [])


def test_empty_rebuild_retires_the_index_and_invalidates_caches(tmp_path: Path) -> None:
    """Removing every document leaves a recoverable backup and no stale index."""
    registry = _registry(tmp_path)
    document = _upload(registry, "team-docs", "one.md", b"# One\n\nContent.\n")
    changes: list[str] = []
    indexer = _indexer(registry, on_index_changed=changes.append)
    index_root = registry.root / "team-docs" / "index"
    indexer.index_documents("team-docs", [document])

    DocumentStore(registry.root / "team-docs").delete(document)
    result = indexer.index_documents("team-docs", [])

    assert result.vector_count == 0
    assert result.index_path is None
    assert not (index_root / "current").exists()
    assert not (registry.root / "team-docs" / "processed" / "chunks.jsonl").exists()
    retired = list(index_root.glob(".retired-*"))
    assert len(retired) == 1
    assert VectorStore.load(retired[0], name="team-docs").vector_count == 1
    assert changes == ["team-docs", "team-docs"]


def test_recovery_restores_previous_index_after_interrupted_swap(tmp_path: Path) -> None:
    """A swap interrupted after the backup rename must restore that index."""
    registry = _registry(tmp_path)
    document = _upload(registry, "team-docs", "one.md", b"# One\n\nContent.\n")
    _indexer(registry).index_documents("team-docs", [document])
    index_root = registry.root / "team-docs" / "index"

    backup = index_root / ".previous-interrupted"
    os.replace(index_root / "current", backup)
    (index_root / ".staging-abandoned").mkdir()

    status = recover_index_directory(index_root, "team-docs")

    assert status == "restored-previous"
    assert not (index_root / ".staging-abandoned").exists()
    assert not backup.exists()
    assert _load(registry, "team-docs").vector_count == 1


def test_recovery_keeps_a_valid_current_index(tmp_path: Path) -> None:
    """A valid current index wins over leftover backups."""
    registry = _registry(tmp_path)
    document = _upload(registry, "team-docs", "one.md", b"# One\n\nContent.\n")
    _indexer(registry).index_documents("team-docs", [document])
    index_root = registry.root / "team-docs" / "index"
    shutil.copytree(index_root / "current", index_root / ".previous-old")

    assert recover_index_directory(index_root, "team-docs") == "unchanged"
    assert not (index_root / ".previous-old").exists()
    assert _load(registry, "team-docs").vector_count == 1


def test_recovery_quarantines_an_invalid_index_without_deleting_it(
    tmp_path: Path,
) -> None:
    """A damaged artifact set is preserved for inspection, never silently dropped."""
    registry = _registry(tmp_path)
    document = _upload(registry, "team-docs", "one.md", b"# One\n\nContent.\n")
    _indexer(registry).index_documents("team-docs", [document])
    index_root = registry.root / "team-docs" / "index"
    (index_root / "current" / "team-docs.manifest.json").unlink()

    assert recover_index_directory(index_root, "team-docs") == "index-invalid"
    assert not (index_root / "current").exists()
    assert len(list(index_root.glob(".corrupt-*"))) == 1


def test_document_is_failed_and_staging_is_cleaned_when_index_build_fails(
    tmp_path: Path,
) -> None:
    """A document is not reported ready until its index is installed."""

    class BrokenModel:
        def encode(
            self,
            texts: list[str],
            batch_size: int = 32,
            convert_to_numpy: bool = True,
            normalize_embeddings: bool = True,
            show_progress_bar: bool = False,
        ) -> np.ndarray:
            raise RuntimeError("embedding failed")

    registry = _registry(tmp_path)
    document = _upload(
        registry,
        "team-docs",
        "one.md",
        b"# One\n\nContent that cannot be indexed.\n",
    )
    index_root = registry.root / "team-docs" / "index"
    indexer = KnowledgeBaseIndexer(
        registry,
        embedding_service=EmbeddingService(
            model_name="test-model",
            model=BrokenModel(),
        ),
    )

    with pytest.raises(IndexingError, match="Unable to build the index"):
        indexer.index_documents("team-docs", [document])

    record = DocumentStore(registry.root / "team-docs").get(document)
    assert record.status == "failed"
    assert record.error
    assert not (registry.root / "team-docs" / "processed" / f"{document}.jsonl").exists()
    assert not (registry.root / "team-docs" / "processed" / "chunks.jsonl").exists()
    assert not list(index_root.glob(".staging-*"))
    assert not (index_root / "current").exists()


def test_persisted_document_path_traversal_is_rejected_before_access(
    tmp_path: Path,
) -> None:
    registry = _registry(tmp_path)
    document = _upload(
        registry,
        "team-docs",
        "one.md",
        b"# One\n\nSafe content.\n",
    )
    outside_file = registry.root / "outside.txt"
    outside_file.write_text("must remain untouched", encoding="utf-8")
    store = DocumentStore(registry.root / "team-docs")
    records = json.loads(store.path.read_text(encoding="utf-8"))
    records[0]["internal_filename"] = "../../outside.txt"
    store.path.write_text(json.dumps(records), encoding="utf-8")

    result = _indexer(registry).index_documents("team-docs", [document])

    assert result.failed_documents == {
        document: "Invalid document storage path."
    }
    assert store.get(document).status == "failed"
    assert outside_file.read_text(encoding="utf-8") == "must remain untouched"

    service = KnowledgeBaseService(registry, indexer=_indexer(registry))
    with pytest.raises(ValueError, match="Invalid document storage path"):
        service.delete_document("team-docs", document)
    assert outside_file.read_text(encoding="utf-8") == "must remain untouched"
