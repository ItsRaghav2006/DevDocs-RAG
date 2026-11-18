"""Adapters that turn uploaded documents into chunk records for a knowledge base."""

from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path

from src.ingestion.chunker import ChunkingConfig, chunk_document
from src.ingestion.extractors import SUPPORTED_EXTENSIONS, extract_text
from src.ingestion.parser import MarkdownBlock, MarkdownDocument, parse_markdown

_PARAGRAPH_BREAK = re.compile(r"\n\s*\n")
_MARKDOWN_EXTENSIONS = {".md"}


def _plain_text_document(
    text: str, *, doc_id: str, source: str, display_name: str
) -> MarkdownDocument:
    """Wrap unstructured text in one synthetic section so the chunker can group paragraphs."""
    blocks = tuple(
        MarkdownBlock(text=paragraph.strip(), heading_path=(display_name,))
        for paragraph in _PARAGRAPH_BREAK.split(text)
        if paragraph.strip()
    )
    return MarkdownDocument(
        doc_id=doc_id,
        source=source,
        title=display_name,
        blocks=blocks,
    )


def to_markdown_document(
    path: Path,
    suffix: str,
    *,
    doc_id: str,
    source: str,
    display_name: str,
) -> MarkdownDocument:
    """Convert an uploaded file into a structured document with a stable record identity."""
    if not doc_id.strip():
        raise ValueError("doc_id must not be empty")
    if not source.strip():
        raise ValueError("source must not be empty")
    if not display_name.strip():
        raise ValueError("display_name must not be empty")

    normalized_suffix = suffix.lower()
    if normalized_suffix not in SUPPORTED_EXTENSIONS:
        raise ValueError("unsupported document extension")

    text = extract_text(path, normalized_suffix)
    if normalized_suffix in _MARKDOWN_EXTENSIONS:
        document = parse_markdown(text, source=source)
        if not document.blocks:
            raise ValueError("document contains no extractable text")
        title = (
            document.title
            if any(block.heading_path for block in document.blocks)
            else display_name
        )
        return replace(document, doc_id=doc_id, source=source, title=title)

    document = _plain_text_document(
        text, doc_id=doc_id, source=source, display_name=display_name
    )
    if not document.blocks:
        raise ValueError("document contains no extractable text")
    return document


def document_to_chunks(
    path: Path,
    suffix: str,
    *,
    doc_id: str,
    source: str,
    display_name: str,
    config: ChunkingConfig | None = None,
) -> list[dict[str, object]]:
    """Return JSON-serializable chunk records for one uploaded document."""
    document = to_markdown_document(
        path,
        suffix,
        doc_id=doc_id,
        source=source,
        display_name=display_name,
    )
    chunks = chunk_document(document, config)
    if not chunks:
        raise ValueError("document contains no extractable text")
    return [chunk.to_dict() for chunk in chunks]
