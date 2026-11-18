"""Tests for document status validation and knowledge-base deletion locking."""

from pathlib import Path
from threading import Event, Thread

import pytest

from src.knowledge_base_records import DocumentStore
from src.knowledge_bases import KnowledgeBaseRegistry


def test_document_status_transitions_are_validated(tmp_path: Path) -> None:
    """Only the documented document status graph is accepted."""
    store = DocumentStore(tmp_path)
    record = store.create("guide.md", ".md", "digest", 10)

    with pytest.raises(ValueError, match="invalid document status transition"):
        store.update(record.id, "ready")
    with pytest.raises(ValueError, match="unknown document status"):
        store.update(record.id, "bogus")

    store.update(record.id, "processing")
    assert store.get(record.id).status == "processing"
    store.update(record.id, "ready", chunk_count=4)
    assert store.get(record.id).chunk_count == 4


def test_document_error_and_chunk_count_survive_unrelated_updates(tmp_path: Path) -> None:
    """Omitting a field preserves it; passing it explicitly replaces it."""
    store = DocumentStore(tmp_path)
    record = store.create("guide.md", ".md", "digest", 10)
    store.update(record.id, "processing")
    store.update(record.id, "failed", chunk_count=2, error="extraction failed")

    store.update(record.id, "processing")

    preserved = store.get(record.id)
    assert preserved.error == "extraction failed"
    assert preserved.chunk_count == 2

    store.update(record.id, "ready", error=None)
    cleared = store.get(record.id)
    assert cleared.error is None
    assert cleared.chunk_count == 2


def test_registry_delete_waits_for_the_knowledge_base_lock(tmp_path: Path) -> None:
    """Deletion cannot race an indexing operation that holds the same RLock."""
    registry = KnowledgeBaseRegistry(tmp_path)
    registry.create("team-docs", "Team Docs")
    lock = registry.lock_for("team-docs")
    started = Event()
    finished = Event()

    def remove() -> None:
        started.set()
        registry.delete("team-docs")
        finished.set()

    thread = Thread(target=remove, daemon=True)
    with lock:
        thread.start()
        assert started.wait(1)
        assert not finished.wait(0.2)
    thread.join(timeout=5)

    assert finished.is_set()
    assert not (registry.root / "team-docs").exists()
    with pytest.raises(KeyError):
        registry.get("team-docs")
