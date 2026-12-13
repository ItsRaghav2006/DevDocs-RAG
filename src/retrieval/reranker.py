"""Lazy cross-encoder reranking for fused candidate passages."""

from __future__ import annotations

from threading import RLock
from typing import Any

import numpy as np

from src.retrieval.resources import InferenceRuntime

DEFAULT_RERANK_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"


class CrossEncoderReranker:
    """Scores query-document pairs while deferring model download until needed."""

    def __init__(self, model_name: str = DEFAULT_RERANK_MODEL, model: Any | None = None,
                 resources: InferenceRuntime | None = None,
                 model_revision: str | None = None) -> None:
        self.model_name = model_name
        self._model = model
        self.resources = resources
        self.model_revision = model_revision
        self._model_lock = RLock()

    @property
    def model(self) -> Any:
        with self._model_lock:
            if self._model is None:
                from sentence_transformers import CrossEncoder

                kwargs = ({"revision": self.model_revision, "local_files_only": True}
                          if self.resources is not None else {})
                self._model = CrossEncoder(self.model_name, device="cpu", **kwargs)
        return self._model

    def rerank(self, query: str, candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not isinstance(query, str) or not query.strip():
            raise ValueError("query must be a non-empty string")
        if not candidates:
            return []
        if any(not isinstance(item.get("text"), str) for item in candidates):
            raise ValueError("every candidate must contain text")
        pairs = [(query, item["text"]) for item in candidates]
        def predict():
            kwargs = ({"batch_size": self.resources.config.rerank_batch_size}
                      if self.resources is not None else {})
            return self.model.predict(pairs, **kwargs)
        output = predict() if self.resources is None else self.resources.run(predict)
        scores = np.asarray(output)
        if scores.shape[0] != len(candidates):
            raise ValueError("reranker returned an unexpected score count")
        ranked = [
            {**item, "score": float(score)}
            for item, score in zip(candidates, scores, strict=True)
        ]
        return sorted(ranked, key=lambda item: -float(item["score"]))
