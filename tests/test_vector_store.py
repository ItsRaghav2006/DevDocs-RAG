"""Deterministic unit tests for FAISS storage and artifact validation."""

from pathlib import Path

import numpy as np
import pytest

from src.retrieval.vector_store import IndexArtifactError, VectorStore


def _metadata(identifier: str) -> dict[str, object]:
    return {
        "chunk_id": identifier,
        "doc_id": "document-1",
        "source": "example.md",
        "heading_path": ["Example"],
        "text": f"text for {identifier}",
        "token_count": 3,
    }


def test_vector_store_returns_ranked_complete_metadata() -> None:
    """Normalized inner product should return the closest synthetic vector first."""
    store = VectorStore(2, "test-model")
    store.add(
        np.asarray([[1.0, 0.0], [0.0, 1.0]], dtype=np.float32),
        [_metadata("first"), _metadata("second")],
    )

    results = store.search(np.asarray([0.9, 0.1], dtype=np.float32), top_k=2)

    assert [result.metadata["chunk_id"] for result in results] == ["first", "second"]
    assert results[0].score > results[1].score
    assert results[0].metadata["text"] == "text for first"


def test_vector_store_handles_empty_and_invalid_vectors() -> None:
    """An empty valid index returns no results; incompatible dimensions are rejected."""
    store = VectorStore(2, "test-model")

    assert store.search(np.asarray([1.0, 0.0], dtype=np.float32)) == []
    with pytest.raises(ValueError, match="shape"):
        store.add(np.asarray([[1.0, 0.0, 0.0]], dtype=np.float32), [_metadata("bad")])
    with pytest.raises(ValueError, match="shape"):
        store.search(np.asarray([1.0, 0.0, 0.0], dtype=np.float32))


def test_saved_index_validates_count_dimension_model_and_metadata(tmp_path: Path) -> None:
    """Persisted index and metadata must retain a verifiable shared identity."""
    store = VectorStore(2, "test-model")
    store.add(np.asarray([[1.0, 0.0]], dtype=np.float32), [_metadata("first")])
    store.save(tmp_path, "unit")

    loaded = VectorStore.load(tmp_path, "unit", expected_embedding_model="test-model")

    assert loaded.dimension == 2
    assert loaded.vector_count == 1
    assert loaded.embedding_model == "test-model"
    with pytest.raises(IndexArtifactError, match="embedding model"):
        VectorStore.load(tmp_path, "unit", expected_embedding_model="other-model")

    metadata_path = tmp_path / "unit.metadata.jsonl"
    metadata_path.write_text(metadata_path.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    with pytest.raises(IndexArtifactError, match="checksum"):
        VectorStore.load(tmp_path, "unit")
