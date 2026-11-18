"""Tests for the upload-to-chunk adapter that feeds knowledge-base indexing."""

from pathlib import Path

import pytest

from src.ingestion.document_chunks import document_to_chunks, to_markdown_document

CHUNK_FIELDS = {"chunk_id", "doc_id", "source", "heading_path", "text", "token_count"}


def _chunks(
    path: Path,
    suffix: str,
    *,
    doc_id: str = "document-1",
    source: str = "guide.md",
    display_name: str = "guide.md",
) -> list[dict[str, object]]:
    return document_to_chunks(
        path,
        suffix,
        doc_id=doc_id,
        source=source,
        display_name=display_name,
    )


def test_markdown_document_preserves_headings_and_record_identity(tmp_path: Path) -> None:
    """Markdown structure survives, while chunk identity comes from the record id."""
    path = tmp_path / "guide.md"
    path.write_text(
        "# Guide\n\nIntro text.\n\n## Install\n\nRun pip install.\n",
        encoding="utf-8",
    )

    chunks = _chunks(path, ".md")

    assert [chunk["heading_path"] for chunk in chunks] == [
        ["Guide"],
        ["Guide", "Install"],
    ]
    assert {chunk["doc_id"] for chunk in chunks} == {"document-1"}
    assert {chunk["source"] for chunk in chunks} == {"guide.md"}
    assert all(set(chunk) == CHUNK_FIELDS for chunk in chunks)


def test_plain_text_is_wrapped_in_one_synthetic_section(tmp_path: Path) -> None:
    """Unstructured uploads still chunk into paragraphs under a readable heading."""
    path = tmp_path / "notes.txt"
    path.write_text("First paragraph.\n\nSecond paragraph.\n", encoding="utf-8")

    chunks = _chunks(path, ".txt", source="notes.txt", display_name="notes.txt")

    assert len(chunks) == 1
    assert chunks[0]["heading_path"] == ["notes.txt"]
    assert "First paragraph." in chunks[0]["text"]
    assert "Second paragraph." in chunks[0]["text"]


def test_same_filename_in_two_documents_produces_distinct_chunk_ids(tmp_path: Path) -> None:
    """Document identity, not the filename, prevents collisions between uploads."""
    content = "# Guide\n\nShared content.\n"
    first = tmp_path / "first.md"
    second = tmp_path / "second.md"
    first.write_text(content, encoding="utf-8")
    second.write_text(content, encoding="utf-8")

    first_ids = {chunk["chunk_id"] for chunk in _chunks(first, ".md", doc_id="doc-a")}
    second_ids = {chunk["chunk_id"] for chunk in _chunks(second, ".md", doc_id="doc-b")}

    assert first_ids and second_ids
    assert first_ids.isdisjoint(second_ids)


def test_document_without_extractable_text_is_rejected(tmp_path: Path) -> None:
    """Empty uploads fail loudly instead of producing an empty chunk list."""
    path = tmp_path / "blank.txt"
    path.write_text("   \n\n  \n", encoding="utf-8")

    with pytest.raises(ValueError, match="no extractable text"):
        _chunks(path, ".txt")


def test_unsupported_extension_is_rejected_before_reading(tmp_path: Path) -> None:
    """Only the extractor-supported upload extensions are accepted."""
    path = tmp_path / "payload.bin"
    path.write_bytes(b"not a document")

    with pytest.raises(ValueError, match="unsupported document extension"):
        _chunks(path, ".bin")


def test_to_markdown_document_uses_display_name_when_no_heading_exists(tmp_path: Path) -> None:
    """A document without Markdown headings falls back to the friendly filename."""
    path = tmp_path / "plain.md"
    path.write_text("Just a paragraph.\n", encoding="utf-8")

    document = to_markdown_document(
        path,
        ".md",
        doc_id="document-9",
        source="plain.md",
        display_name="plain.md",
    )

    assert document.doc_id == "document-9"
    assert document.title == "plain.md"
