"""Markdown parsing that retains document structure and code examples."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

_HEADING_PATTERN = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
_FENCE_PATTERN = re.compile(r"^\s*(`{3,}|~{3,})")


@dataclass(frozen=True)
class MarkdownBlock:
    """A paragraph or fenced code block associated with its heading hierarchy."""

    text: str
    heading_path: tuple[str, ...]
    is_code_block: bool = False


@dataclass(frozen=True)
class MarkdownDocument:
    """Parsed Markdown content with stable source-derived document metadata."""

    doc_id: str
    source: str
    title: str
    blocks: tuple[MarkdownBlock, ...]


def _stable_id(source: str) -> str:
    """Create a reproducible document identifier from its corpus-relative source."""
    import hashlib

    return hashlib.sha256(source.encode("utf-8")).hexdigest()[:16]


def _remove_front_matter(lines: list[str]) -> list[str]:
    """Drop a leading YAML front-matter block when it is complete."""
    if not lines or lines[0].strip() != "---":
        return lines

    for index in range(1, len(lines)):
        if lines[index].strip() in {"---", "..."}:
            return lines[index + 1 :]
    return lines


def _heading_text(raw_heading: str) -> str:
    """Normalize surrounding Markdown heading syntax without changing content text."""
    return raw_heading.strip().rstrip("#").strip()


def parse_markdown(content: str, source: str) -> MarkdownDocument:
    """Parse Markdown into content blocks while preserving inline links and code fences.

    A malformed or unclosed fenced block is retained as code instead of being discarded.
    """
    source = source.replace("\\", "/")
    lines = _remove_front_matter(content.splitlines())
    headings: list[str | None] = [None] * 6
    blocks: list[MarkdownBlock] = []
    pending_lines: list[str] = []
    code_lines: list[str] = []
    fence_marker: str | None = None
    title: str | None = None

    def heading_path() -> tuple[str, ...]:
        return tuple(heading for heading in headings if heading is not None)

    def flush_paragraph() -> None:
        nonlocal pending_lines
        text = "\n".join(pending_lines).strip()
        if text:
            blocks.append(MarkdownBlock(text=text, heading_path=heading_path()))
        pending_lines = []

    def flush_code() -> None:
        nonlocal code_lines
        text = "\n".join(code_lines).strip()
        if text:
            blocks.append(
                MarkdownBlock(text=text, heading_path=heading_path(), is_code_block=True)
            )
        code_lines = []

    for line in lines:
        fence_match = _FENCE_PATTERN.match(line)
        if fence_marker is not None:
            code_lines.append(line)
            if fence_match and fence_match.group(1)[0] == fence_marker[0] and len(
                fence_match.group(1)
            ) >= len(fence_marker):
                flush_code()
                fence_marker = None
            continue

        if fence_match:
            flush_paragraph()
            code_lines = [line]
            fence_marker = fence_match.group(1)
            continue

        heading_match = _HEADING_PATTERN.match(line)
        if heading_match:
            flush_paragraph()
            level = len(heading_match.group(1))
            heading = _heading_text(heading_match.group(2))
            headings[level - 1] = heading
            for index in range(level, len(headings)):
                headings[index] = None
            if level == 1 and title is None:
                title = heading
            continue

        if not line.strip():
            flush_paragraph()
            continue
        pending_lines.append(line)

    if fence_marker is not None:
        flush_code()
    else:
        flush_paragraph()

    fallback_title = Path(source).stem.replace("-", " ").replace("_", " ") or "Untitled"
    return MarkdownDocument(
        doc_id=_stable_id(source),
        source=source,
        title=title or fallback_title,
        blocks=tuple(blocks),
    )
