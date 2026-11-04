"""Lazy, normalized embeddings for documents and BGE-style search queries."""

from __future__ import annotations

from collections.abc import Sequence
from functools import lru_cache
from typing import Any

import numpy as np
from numpy.typing import NDArray

DEFAULT_EMBEDDING_MODEL = "BAAI/bge-small-en-v1.5"
BGE_QUERY_INSTRUCTION = "Represent this sentence for searching relevant passages: "


class EmbeddingError(ValueError):
    """Raised when text or embedding output cannot be used safely."""


class EmbeddingService:
    """Creates normalized embeddings while loading the model at most once per instance."""

    def __init__(
        self,
        model_name: str = DEFAULT_EMBEDDING_MODEL,
        model: Any | None = None,
    ) -> None:
        if not model_name.strip():
            raise EmbeddingError("model_name must not be empty")
        self.model_name = model_name
        self._model = model

    @property
    def model(self) -> Any:
        """Load SentenceTransformer lazily to keep import and test startup lightweight."""
        if self._model is None:
            from sentence_transformers import SentenceTransformer

            self._model = SentenceTransformer(self.model_name)
        return self._model

    @staticmethod
    def _validate_texts(texts: Sequence[str]) -> list[str]:
        if not texts:
            raise EmbeddingError("at least one text is required")
        normalized = list(texts)
        if any(not isinstance(text, str) or not text.strip() for text in normalized):
            raise EmbeddingError("texts must contain only non-empty strings")
        return normalized

    @staticmethod
    def _normalize(embeddings: NDArray[np.float32], expected_rows: int) -> NDArray[np.float32]:
        values = np.asarray(embeddings, dtype=np.float32)
        if values.ndim == 1:
            values = values.reshape(1, -1)
        if values.ndim != 2 or values.shape[0] != expected_rows or values.shape[1] == 0:
            raise EmbeddingError("embedding model returned an invalid shape")
        if not np.isfinite(values).all():
            raise EmbeddingError("embedding model returned non-finite values")
        norms = np.linalg.norm(values, axis=1, keepdims=True)
        if np.any(norms == 0):
            raise EmbeddingError("embedding model returned a zero vector")
        return (values / norms).astype(np.float32)

    def embed_documents(
        self, texts: Sequence[str], batch_size: int = 32
    ) -> NDArray[np.float32]:
        """Embed document chunks without adding a query instruction prefix."""
        if batch_size <= 0:
            raise EmbeddingError("batch_size must be greater than zero")
        validated_texts = self._validate_texts(texts)
        output = self.model.encode(
            validated_texts,
            batch_size=batch_size,
            convert_to_numpy=True,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return self._normalize(output, len(validated_texts))

    def embed_query(self, query: str) -> NDArray[np.float32]:
        """Embed a query with BGE's retrieval instruction, unlike document chunks."""
        if not isinstance(query, str) or not query.strip():
            raise EmbeddingError("query must be a non-empty string")
        return self.embed_documents([f"{BGE_QUERY_INSTRUCTION}{query.strip()}"], batch_size=1)[0]


@lru_cache(maxsize=4)
def get_embedding_service(model_name: str = DEFAULT_EMBEDDING_MODEL) -> EmbeddingService:
    """Share one lazy embedding service per configured model identity."""
    return EmbeddingService(model_name=model_name)
