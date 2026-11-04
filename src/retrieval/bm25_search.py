"""Deterministic BM25 keyword retrieval over processed chunk JSONL."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from rank_bm25 import BM25Okapi

_TOKEN = re.compile(r"\w+", re.UNICODE)


def tokenize(text: str) -> list[str]:
    """Lowercase word tokenization shared by indexing and querying."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    return _TOKEN.findall(text.lower())


class BM25Searcher:
    """In-memory BM25 index that preserves original chunk metadata."""

    def __init__(self, chunks: list[dict[str, Any]]) -> None:
        if not chunks:
            raise ValueError("BM25 corpus must not be empty")
        if any(
            not isinstance(item.get("text"), str) or not item["text"].strip()
            for item in chunks
        ):
            raise ValueError("every BM25 chunk must contain non-empty text")
        self.chunks = [dict(chunk) for chunk in chunks]
        self.index = BM25Okapi([tokenize(chunk["text"]) for chunk in self.chunks])

    @classmethod
    def from_jsonl(cls, path: Path) -> BM25Searcher:
        """Load chunks once from the Phase 2 JSONL corpus."""
        if not path.is_file():
            raise FileNotFoundError(f"Processed chunk file does not exist: {path}")
        chunks: list[dict[str, Any]] = []
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if not line.strip():
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError as error:
                raise ValueError(f"Invalid JSONL record at line {number}") from error
            if not isinstance(record, dict):
                raise ValueError(f"JSONL record at line {number} must be an object")
            chunks.append(record)
        return cls(chunks)

    def search(self, query: str, top_k: int = 50) -> list[dict[str, Any]]:
        """Return deterministic rank order and original metadata with BM25 scores."""
        if not isinstance(query, str) or not query.strip():
            raise ValueError("query must be a non-empty string")
        if top_k <= 0:
            raise ValueError("top_k must be greater than zero")
        scores = self.index.get_scores(tokenize(query))
        order = sorted(range(len(self.chunks)), key=lambda index: (-float(scores[index]), index))
        return [
            {**self.chunks[index], "score": float(scores[index])}
            for index in order[:top_k]
        ]
