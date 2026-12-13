"""FAISS-backed normalized vector storage with paired metadata validation."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import faiss
import numpy as np
from numpy.typing import NDArray

from src.ingestion.structured import chunking_contract


class IndexArtifactError(RuntimeError):
    """Raised when a persisted index and its metadata cannot be trusted together."""


@dataclass(frozen=True)
class VectorSearchResult:
    """One metadata record returned from vector similarity search."""

    score: float
    metadata: dict[str, Any]


class VectorStore:
    """Exact cosine-similarity search over normalized vectors using FAISS IndexFlatIP."""

    def __init__(self, dimension: int, embedding_model: str) -> None:
        if dimension <= 0:
            raise ValueError("dimension must be greater than zero")
        if not embedding_model.strip():
            raise ValueError("embedding_model must not be empty")
        self.dimension = dimension
        self.embedding_model = embedding_model
        self.index = faiss.IndexFlatIP(dimension)
        self.metadata: list[dict[str, Any]] = []

    @property
    def vector_count(self) -> int:
        """Return the number of vectors and aligned metadata records."""
        return int(self.index.ntotal)

    def _validate_vectors(
        self,
        vectors: NDArray[np.float32],
    ) -> NDArray[np.float32]:
        values = np.asarray(vectors, dtype=np.float32)
        if values.ndim != 2 or values.shape[1] != self.dimension:
            raise ValueError(f"vectors must have shape (n, {self.dimension})")
        if values.shape[0] == 0:
            raise ValueError("vectors must not be empty")
        if not np.isfinite(values).all():
            raise ValueError("vectors must contain only finite values")
        norms = np.linalg.norm(values, axis=1, keepdims=True)
        if np.any(norms == 0):
            raise ValueError("vectors must not contain zero vectors")
        return (values / norms).astype(np.float32)

    @staticmethod
    def _validate_metadata(
        records: Sequence[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        required = {"chunk_id", "doc_id", "source", "heading_path", "text", "token_count"}
        values = [dict(record) for record in records]
        if any(not required.issubset(record) for record in values):
            raise ValueError(f"metadata records must contain: {sorted(required)}")
        return values

    def add(self, vectors: NDArray[np.float32], records: Sequence[dict[str, Any]]) -> None:
        """Add vectors and metadata atomically after validating positional alignment."""
        normalized = self._validate_vectors(vectors)
        metadata = self._validate_metadata(records)
        contract = chunking_contract(metadata)
        if self.metadata and contract != chunking_contract(self.metadata[:1]):
            raise ValueError("index cannot mix chunking configurations")
        if normalized.shape[0] != len(metadata):
            raise ValueError("vector count must match metadata record count")
        self.index.add(normalized)
        self.metadata.extend(metadata)

    def search(self, query_vector: NDArray[np.float32], top_k: int = 5) -> list[VectorSearchResult]:
        """Return highest inner-product matches with their complete metadata."""
        if top_k <= 0:
            raise ValueError("top_k must be greater than zero")
        query = np.asarray(query_vector, dtype=np.float32)
        if query.ndim == 1:
            query = query.reshape(1, -1)
        if query.shape != (1, self.dimension):
            raise ValueError(f"query vector must have shape (1, {self.dimension})")
        if not np.isfinite(query).all():
            raise ValueError("query vector must contain only finite values")
        norm = np.linalg.norm(query)
        if norm == 0:
            raise ValueError("query vector must not be zero")
        if self.vector_count == 0:
            return []

        scores, positions = self.index.search(query / norm, min(top_k, self.vector_count))
        return [
            VectorSearchResult(score=float(score), metadata=self.metadata[int(position)])
            for score, position in zip(scores[0], positions[0], strict=True)
            if position >= 0
        ]

    @staticmethod
    def _paths(directory: Path, name: str) -> tuple[Path, Path, Path]:
        return (
            directory / f"{name}.faiss",
            directory / f"{name}.metadata.jsonl",
            directory / f"{name}.manifest.json",
        )

    @staticmethod
    def _metadata_digest(metadata_path: Path) -> str:
        return hashlib.sha256(metadata_path.read_bytes()).hexdigest()

    def save(self, directory: Path, name: str = "fastapi") -> None:
        """Persist index, aligned metadata, and a manifest that validates the artifact set."""
        if not name or Path(name).name != name:
            raise ValueError("name must be a simple file stem")
        contract = chunking_contract(self.metadata)
        directory.mkdir(parents=True, exist_ok=True)
        index_path, metadata_path, manifest_path = self._paths(directory, name)
        faiss.write_index(self.index, str(index_path))
        with metadata_path.open("w", encoding="utf-8") as metadata_file:
            for record in self.metadata:
                metadata_file.write(json.dumps(record, ensure_ascii=False) + "\n")
        manifest = {
            "schema_version": 1,
            "embedding_model": self.embedding_model,
            "dimension": self.dimension,
            "vector_count": self.vector_count,
            "metadata_sha256": self._metadata_digest(metadata_path),
        }
        if contract["strategy"] != "fixed":
            manifest["chunking"] = contract
        manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    @classmethod
    def load(
        cls,
        directory: Path,
        name: str = "fastapi",
        expected_embedding_model: str | None = None,
        expected_chunking: dict[str, Any] | None = None,
    ) -> VectorStore:
        """Load an index only when its count, dimension, model, and metadata agree."""
        index_path, metadata_path, manifest_path = cls._paths(directory, name)
        artifacts = (index_path, metadata_path, manifest_path)
        missing = [path for path in artifacts if not path.is_file()]
        if missing:
            missing_paths = ", ".join(map(str, missing))
            raise FileNotFoundError(f"Missing index artifact(s): {missing_paths}")
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            metadata = [
                json.loads(line)
                for line in metadata_path.read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
            index = faiss.read_index(str(index_path))
        except (OSError, json.JSONDecodeError, RuntimeError) as error:
            raise IndexArtifactError("Unable to read vector index artifacts") from error

        required = {"embedding_model", "dimension", "vector_count", "metadata_sha256"}
        if not required.issubset(manifest):
            raise IndexArtifactError("Index manifest is missing required fields")
        if manifest["metadata_sha256"] != cls._metadata_digest(metadata_path):
            raise IndexArtifactError("Index metadata checksum does not match its manifest")
        try:
            contract = chunking_contract(metadata)
        except (ValueError, TypeError) as error:
            raise IndexArtifactError("Invalid index chunking metadata") from error
        stored_contract = manifest.get(
            "chunking", {"strategy": "fixed", "schema_version": "legacy"}
        )
        if contract != stored_contract or (
            expected_chunking is not None and contract != expected_chunking
        ):
            raise IndexArtifactError("Index chunking configuration is incompatible")
        if expected_embedding_model and manifest["embedding_model"] != expected_embedding_model:
            raise IndexArtifactError(
                "Index embedding model does not match the active configuration"
            )
        if index.d != manifest["dimension"]:
            raise IndexArtifactError("Index dimension does not match its manifest")
        if index.ntotal != manifest["vector_count"] or index.ntotal != len(metadata):
            raise IndexArtifactError("Index vector count does not match metadata")

        store = cls(
            dimension=int(manifest["dimension"]),
            embedding_model=manifest["embedding_model"],
        )
        store.index = index
        store.metadata = cls._validate_metadata(metadata)
        return store
