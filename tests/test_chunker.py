"""Unit tests for structure-aware Markdown chunking."""

from src.ingestion.chunker import ChunkingConfig, chunk_document
from src.ingestion.parser import MarkdownBlock, MarkdownDocument, parse_markdown


def test_chunker_preserves_code_block_and_metadata() -> None:
    """Chunks retain source, heading metadata, stable IDs, and normal code blocks."""
    document = parse_markdown(
        "# Title\n\n## Setup\n\nIntro paragraph.\n\n```python\nprint('hello')\n```",
        source="fastapi/setup.md",
    )

    chunks = chunk_document(document, ChunkingConfig(chunk_size=20, chunk_overlap=2))

    assert len(chunks) == 1
    chunk = chunks[0]
    assert chunk.chunk_id
    assert chunk.doc_id == document.doc_id
    assert chunk.source == "fastapi/setup.md"
    assert chunk.heading_path == ["Title", "Setup"]
    assert "```python\nprint('hello')\n```" in chunk.text
    assert chunk.token_count > 0


def test_chunker_enforces_size_and_overlap_for_large_documents() -> None:
    """Oversized content should obey bounds and repeat the configured tail context."""
    tokens = [f"token{index}" for index in range(13)]
    document = MarkdownDocument(
        doc_id="document",
        source="large.md",
        title="Large",
        blocks=(MarkdownBlock(text=" ".join(tokens), heading_path=("Large",)),),
    )

    chunks = chunk_document(document, ChunkingConfig(chunk_size=5, chunk_overlap=2))

    assert [chunk.token_count for chunk in chunks] == [5, 5, 5, 4]
    assert chunks[0].text.split()[-2:] == chunks[1].text.split()[:2]
    assert chunks[1].text.split()[-2:] == chunks[2].text.split()[:2]
    assert chunks[2].text.split()[-2:] == chunks[3].text.split()[:2]
    assert all(chunk.text.strip() for chunk in chunks)


def test_chunker_uses_reproducible_ids() -> None:
    """Running with identical source content must create identical chunk IDs."""
    document = parse_markdown("# Heading\n\nSome text.", source="same.md")

    first = chunk_document(document)
    second = chunk_document(document)

    assert [chunk.chunk_id for chunk in first] == [chunk.chunk_id for chunk in second]
