"""Structure-aware chunking for parsed Markdown documentation."""

from __future__ import annotations

import hashlib
import re
from dataclasses import asdict, dataclass

from src.ingestion.parser import MarkdownBlock, MarkdownDocument

_TOKEN_PATTERN = re.compile(r"\S+")


@dataclass(frozen=True)
class ChunkingConfig:
    """Controls the whitespace-token budget and contextual overlap per chunk."""

    chunk_size: int = 400
    chunk_overlap: int = 50

    def __post_init__(self) -> None:
        if self.chunk_size <= 0:
            raise ValueError("chunk_size must be greater than zero")
        if self.chunk_overlap < 0 or self.chunk_overlap >= self.chunk_size:
            raise ValueError("chunk_overlap must be non-negative and less than chunk_size")


@dataclass(frozen=True)
class Chunk:
    """A serializable documentation passage and its retrieval metadata."""

    chunk_id: str
    doc_id: str
    source: str
    heading_path: list[str]
    text: str
    token_count: int

    def to_dict(self) -> dict[str, object]:
        """Return a JSON-serializable representation."""
        return asdict(self)


def count_tokens(text: str) -> int:
    """Count whitespace-delimited tokens consistently without a model dependency."""
    return len(_TOKEN_PATTERN.findall(text))


def _tokens(text: str) -> list[str]:
    return _TOKEN_PATTERN.findall(text)


def _overlap_text(text: str, overlap: int) -> str:
    """Return the final configured number of tokens as plain contextual overlap."""
    if overlap == 0:
        return ""
    return " ".join(_tokens(text)[-overlap:])


def _split_large_block(text: str, chunk_size: int, chunk_overlap: int) -> list[str]:
    """Split an unusually large block only when preserving it whole is impossible."""
    tokens = _tokens(text)
    parts: list[str] = []
    start = 0
    while start < len(tokens):
        end = min(start + chunk_size, len(tokens))
        parts.append(" ".join(tokens[start:end]))
        if end == len(tokens):
            break
        start = end - chunk_overlap
    return parts


def _chunk_section(blocks: list[MarkdownBlock], config: ChunkingConfig) -> list[str]:
    """Chunk one heading section, preferring complete paragraphs and code blocks."""
    chunks: list[str] = []
    current_parts: list[str] = []

    def current_text() -> str:
        return "\n\n".join(current_parts).strip()

    def flush() -> None:
        text = current_text()
        if text:
            chunks.append(text)
        current_parts.clear()

    for block in blocks:
        text = block.text.strip()
        if not text:
            continue
        block_tokens = count_tokens(text)

        if block_tokens > config.chunk_size:
            if current_parts:
                flush()
            chunks.extend(_split_large_block(text, config.chunk_size, config.chunk_overlap))
            continue

        combined_tokens = count_tokens(current_text()) + block_tokens
        if current_parts and combined_tokens > config.chunk_size:
            previous = current_text()
            flush()
            overlap_budget = config.chunk_size - block_tokens
            overlap = _overlap_text(previous, min(config.chunk_overlap, overlap_budget))
            if overlap:
                current_parts.append(overlap)
        current_parts.append(text)

    flush()
    return chunks


def _stable_chunk_id(doc_id: str, chunk_index: int, text: str) -> str:
    """Create a stable identifier tied to document, position, and chunk content."""
    material = f"{doc_id}:{chunk_index}:{text}".encode()
    return hashlib.sha256(material).hexdigest()[:20]


def chunk_document(
    document: MarkdownDocument, config: ChunkingConfig | None = None
) -> list[Chunk]:
    """Create non-empty chunks without crossing heading boundaries."""
    active_config = config or ChunkingConfig()
    sections: list[tuple[tuple[str, ...], list[MarkdownBlock]]] = []
    for block in document.blocks:
        if not block.text.strip():
            continue
        if sections and sections[-1][0] == block.heading_path:
            sections[-1][1].append(block)
        else:
            sections.append((block.heading_path, [block]))

    chunks: list[Chunk] = []
    for heading_path, blocks in sections:
        for text in _chunk_section(blocks, active_config):
            token_count = count_tokens(text)
            if not text.strip() or token_count == 0:
                continue
            chunk_index = len(chunks)
            chunks.append(
                Chunk(
                    chunk_id=_stable_chunk_id(document.doc_id, chunk_index, text),
                    doc_id=document.doc_id,
                    source=document.source,
                    heading_path=list(heading_path),
                    text=text,
                    token_count=token_count,
                )
            )
    return chunks
