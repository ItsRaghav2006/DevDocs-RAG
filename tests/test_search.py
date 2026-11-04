"""Tests for the high-level vector-only search boundary."""

import numpy as np

from src.retrieval.search import VectorSearcher
from src.retrieval.vector_store import VectorStore


class FakeEmbedder:
    """A deterministic query embedder with the expected public contract."""

    model_name = "test-model"

    def embed_query(self, query: str) -> np.ndarray:
        assert query == "dependency question"
        return np.asarray([1.0, 0.0], dtype=np.float32)


def test_vector_searcher_returns_relevant_chunk() -> None:
    """The search boundary combines a mocked query vector and stored metadata."""
    store = VectorStore(2, "test-model")
    store.add(
        np.asarray([[1.0, 0.0], [0.0, 1.0]], dtype=np.float32),
        [
            {
                "chunk_id": "dependency",
                "doc_id": "doc",
                "source": "dependency.md",
                "heading_path": ["Dependencies"],
                "text": "Use Depends.",
                "token_count": 2,
            },
            {
                "chunk_id": "other",
                "doc_id": "doc",
                "source": "other.md",
                "heading_path": ["Other"],
                "text": "Other text.",
                "token_count": 2,
            },
        ],
    )

    result = VectorSearcher(FakeEmbedder(), store).search("dependency question", top_k=1)

    assert len(result) == 1
    assert result[0].metadata["chunk_id"] == "dependency"
