"""High-level vector-only query interface."""

from __future__ import annotations

from pathlib import Path

from src.retrieval.embeddings import DEFAULT_EMBEDDING_MODEL, EmbeddingService
from src.retrieval.vector_store import VectorSearchResult, VectorStore


class VectorSearcher:
    """Embeds a natural-language query and searches a compatible FAISS index."""

    def __init__(self, embedder: EmbeddingService, store: VectorStore) -> None:
        if embedder.model_name != store.embedding_model:
            raise ValueError("embedder model does not match the vector index model")
        self.embedder = embedder
        self.store = store

    @classmethod
    def from_directory(
        cls,
        directory: Path,
        index_name: str = "fastapi",
        model_name: str = DEFAULT_EMBEDDING_MODEL,
    ) -> VectorSearcher:
        """Load paired artifacts and create a lazy embedder for their declared model."""
        store = VectorStore.load(
            directory,
            name=index_name,
            expected_embedding_model=model_name,
        )
        return cls(EmbeddingService(model_name), store)

    def search(self, query: str, top_k: int = 5) -> list[VectorSearchResult]:
        """Return the vector-only top-K documentation passages for a query."""
        return self.store.search(self.embedder.embed_query(query), top_k=top_k)
