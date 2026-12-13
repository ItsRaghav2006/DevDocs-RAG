"""Build a FAISS vector index from Phase 2 JSONL chunks."""

from __future__ import annotations

import argparse
import json
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from src.ingestion.structured import chunking_contract
from src.retrieval.embeddings import DEFAULT_EMBEDDING_MODEL, EmbeddingService
from src.retrieval.vector_store import VectorStore


def read_chunks(input_path: Path) -> list[dict[str, Any]]:
    """Read chunk records without modifying the source JSONL corpus."""
    if not input_path.is_file():
        raise FileNotFoundError(f"Processed chunk file does not exist: {input_path}")
    chunks: list[dict[str, Any]] = []
    lines = input_path.read_text(encoding="utf-8").splitlines()
    for line_number, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError as error:
            raise ValueError(f"Invalid JSONL record at line {line_number}") from error
        if not isinstance(record, dict):
            raise ValueError(f"JSONL record at line {line_number} must be an object")
        chunks.append(record)
    if not chunks:
        raise ValueError("Processed chunk file contains no chunk records")
    chunking_contract(chunks)
    return chunks


def _batches(values: list[dict[str, Any]], batch_size: int) -> Iterable[list[dict[str, Any]]]:
    for start in range(0, len(values), batch_size):
        yield values[start : start + batch_size]


def build_vector_index(
    input_path: Path,
    output_directory: Path,
    embedding_service: EmbeddingService | None = None,
    batch_size: int = 32,
    index_name: str = "fastapi",
) -> VectorStore:
    """Embed JSONL chunks in batches and persist a validated FAISS artifact set."""
    if batch_size <= 0:
        raise ValueError("batch_size must be greater than zero")
    chunks = read_chunks(input_path)
    embedder = embedding_service or EmbeddingService()
    store: VectorStore | None = None

    for batch in _batches(chunks, batch_size):
        texts: list[str] = []
        for chunk in batch:
            text = chunk.get("text")
            if not isinstance(text, str) or not text.strip():
                raise ValueError("Every chunk record must contain non-empty text")
            texts.append(text)
        vectors = embedder.embed_documents(
            texts,
            batch_size=batch_size,
        )
        if store is None:
            store = VectorStore(vectors.shape[1], embedder.model_name)
        store.add(vectors, batch)

    if store is None:
        raise ValueError("Processed chunk file contains no chunk records")
    store.save(output_directory, index_name)
    return store


def main() -> None:
    """Build a vector index from command-line arguments."""
    parser = argparse.ArgumentParser(description="Build a FAISS vector index from JSONL chunks.")
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("data/processed/fastapi_chunks.jsonl"),
    )
    parser.add_argument("--output-dir", type=Path, default=Path("data/index"))
    parser.add_argument("--index-name", default="fastapi")
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--embedding-model", default=DEFAULT_EMBEDDING_MODEL)
    arguments = parser.parse_args()

    store = build_vector_index(
        arguments.input,
        arguments.output_dir,
        embedding_service=EmbeddingService(arguments.embedding_model),
        batch_size=arguments.batch_size,
        index_name=arguments.index_name,
    )
    print(
        f"Built {arguments.index_name} index with {store.vector_count} vectors "
        f"of dimension {store.dimension}."
    )


if __name__ == "__main__":
    main()
