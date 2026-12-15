"""Lazy, normalized embeddings for documents and BGE-style search queries."""

from __future__ import annotations

from collections.abc import Sequence
from functools import lru_cache
from threading import RLock
from typing import Any

import numpy as np
from numpy.typing import NDArray

from src.retrieval.resources import InferenceRuntime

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
        resources: InferenceRuntime | None = None,
        model_revision: str | None = None,
    ) -> None:
        if not model_name.strip():
            raise EmbeddingError("model_name must not be empty")
        self.model_name = model_name
        self._model = model
        self.resources = resources
        self.model_revision = model_revision
        self._model_lock = RLock()

    @property
    def model(self) -> Any:
        """Load SentenceTransformer lazily to keep import and test startup lightweight."""
        with self._model_lock:
            if self._model is None:
                from sentence_transformers import SentenceTransformer

                kwargs = ({"device": "cpu", "revision": self.model_revision,
                           "local_files_only": True}
                          if self.resources is not None else {})
                self._model = SentenceTransformer(self.model_name, **kwargs)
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
        self, texts: Sequence[str], batch_size: int | None = None
    ) -> NDArray[np.float32]:
        """Embed document chunks without adding a query instruction prefix."""
        batch_size = batch_size if batch_size is not None else (
            self.resources.config.embedding_batch_size if self.resources is not None else 32)
        if batch_size <= 0:
            raise EmbeddingError("batch_size must be greater than zero")
        validated_texts = self._validate_texts(texts)
        def encode():
            return self.model.encode(
                validated_texts, batch_size=batch_size, convert_to_numpy=True,
                normalize_embeddings=True, show_progress_bar=False,
            )
        output = encode() if self.resources is None else self.resources.run(encode)
        return self._normalize(output, len(validated_texts))

    def embed_query(self, query: str) -> NDArray[np.float32]:
        """Embed a query with BGE's retrieval instruction, unlike document chunks."""
        if not isinstance(query, str) or not query.strip():
            raise EmbeddingError("query must be a non-empty string")
        if self.resources is not None:
            return self.embed_queries([query])[0]
        return self.embed_documents([f"{BGE_QUERY_INSTRUCTION}{query.strip()}"], batch_size=1)[0]

    def embed_queries(self, queries: Sequence[str]) -> NDArray[np.float32]:
        validated = self._validate_texts(queries)
        if self.resources is None:
            return self.embed_documents(
                [BGE_QUERY_INSTRUCTION+query.strip() for query in validated]
            )
        if self._model is None:
            self.resources.run(lambda: self.model)
        model = self.model
        try:
            revision = model[0].auto_model.config._commit_hash or self.model_revision
        except (AttributeError, TypeError, KeyError, IndexError):
            revision = self.model_revision
        if self.model_revision is not None and revision != self.model_revision:
            raise EmbeddingError("model revision differs from the configured cache identity")
        identity = {"model": self.model_name, "revision": revision, "instance": id(model),
                    "max_seq_length": getattr(model, "max_seq_length", None),
                    "dtype": str(getattr(model, "dtype", None)),
                    "backend": str(getattr(model, "backend", "torch")),
                    "default_prompt": getattr(model, "default_prompt_name", None),
                    "prompts": getattr(model, "prompts", {}),
                    "instruction": BGE_QUERY_INSTRUCTION, "normalization": "float32-l2-v1"}
        keys = [self.resources.cache_key(identity, query.strip()) for query in validated]
        vectors, pending = {}, {}
        for key, query in zip(keys, validated, strict=True):
            if key in vectors or key in pending:
                continue
            value = self.resources.get_query(key) if revision else None
            if value is None:
                pending[key] = BGE_QUERY_INSTRUCTION+query.strip()
            else:
                vectors[key] = value
        if pending:
            encoded = self.embed_documents(list(pending.values()))
            for key, value in zip(pending, encoded, strict=True):
                vectors[key] = value
                if revision:
                    self.resources.put_query(key, value)
                else:
                    self.resources._increment(cache_bypasses=1)
        return np.stack([vectors[key] for key in keys])


@lru_cache(maxsize=4)
def get_embedding_service(model_name: str = DEFAULT_EMBEDDING_MODEL) -> EmbeddingService:
    """Share one lazy embedding service per configured model identity."""
    return EmbeddingService(model_name=model_name)
