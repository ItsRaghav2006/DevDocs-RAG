"""Safe text extraction adapters for uploaded Stage 2 documents."""
from __future__ import annotations

import hashlib
from pathlib import Path

from docx import Document
from pypdf import PdfReader

SUPPORTED_EXTENSIONS = {".md", ".txt", ".pdf", ".docx"}


def sha256_bytes(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def validate_upload(filename: str, content: bytes, max_bytes: int) -> str:
    suffix = Path(filename).suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        raise ValueError("unsupported document extension")
    if not content or len(content) > max_bytes:
        raise ValueError("document is empty or exceeds the configured size limit")
    if suffix == ".pdf" and not content.startswith(b"%PDF-"):
        raise ValueError("invalid PDF signature")
    if suffix == ".docx" and not content.startswith(b"PK"):
        raise ValueError("invalid DOCX signature")
    return suffix


def extract_text(path: Path, suffix: str) -> str:
    if suffix in {".md", ".txt"}:
        text = path.read_text(encoding="utf-8", errors="replace")
    elif suffix == ".pdf":
        text = "\n".join(page.extract_text() or "" for page in PdfReader(path).pages)
    elif suffix == ".docx":
        document = Document(path)
        text = "\n".join(paragraph.text for paragraph in document.paragraphs)
        table_text = "\n".join(
            cell.text
            for table in document.tables
            for row in table.rows
            for cell in row.cells
        )
        text += "\n" + table_text
    else:
        raise ValueError("unsupported document extension")
    if not text.strip():
        raise ValueError("document contains no extractable text")
    return text
