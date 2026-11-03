"""Unit tests for Markdown parsing behavior."""

from src.ingestion.parser import parse_markdown


def test_parser_extracts_title_nested_headings_links_and_code() -> None:
    """Useful Markdown content should retain structural and source context."""
    content = """---
description: Example
---
# FastAPI guide

See [the docs](https://fastapi.tiangolo.com/).

## Dependencies

```python
def dependency() -> str:
    return "ready"
```

### Advanced

More detail.
"""

    document = parse_markdown(content, source="guides/dependencies.md")

    assert document.title == "FastAPI guide"
    assert document.source == "guides/dependencies.md"
    assert document.blocks[0].heading_path == ("FastAPI guide",)
    assert "https://fastapi.tiangolo.com/" in document.blocks[0].text
    assert document.blocks[1].heading_path == ("FastAPI guide", "Dependencies")
    assert document.blocks[1].is_code_block is True
    assert "def dependency" in document.blocks[1].text
    assert document.blocks[2].heading_path == (
        "FastAPI guide",
        "Dependencies",
        "Advanced",
    )


def test_parser_handles_empty_and_unclosed_code_documents() -> None:
    """Empty files and malformed fences must not cause ingestion failures."""
    empty_document = parse_markdown("", source="empty.md")
    malformed_document = parse_markdown("```python\nprint('kept')", source="broken.md")

    assert empty_document.title == "empty"
    assert empty_document.blocks == ()
    assert malformed_document.blocks[0].is_code_block is True
    assert "print('kept')" in malformed_document.blocks[0].text
