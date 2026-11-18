"""Tests for secure knowledge-base document uploads."""

from __future__ import annotations

import hashlib
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
from threading import Barrier

import pytest
from docx import Document
from fastapi.testclient import TestClient
from pypdf import PdfWriter

from src.api.main import _get_registry, app
from src.knowledge_base_records import DocumentStore, JobStore
from src.knowledge_base_service import KnowledgeBaseService


class AcceptingWorker:
    def submit(self, job_id: str) -> bool:
        return True


class RejectingWorker:
    def submit(self, job_id: str) -> bool:
        return False


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("KB_ROOT", str(tmp_path / "kbs"))
    _get_registry.cache_clear()
    monkeypatch.setattr(
        KnowledgeBaseService,
        "_worker_for",
        lambda self, kb_id: AcceptingWorker(),
    )
    with TestClient(app) as test_client:
        yield test_client
    _get_registry.cache_clear()


def _create_knowledge_base(client: TestClient) -> Path:
    response = client.post(
        "/knowledge-bases",
        json={"id": "team-docs", "name": "Team Docs"},
    )
    assert response.status_code == 201
    return _get_registry().root / "team-docs"


def _pdf_content() -> bytes:
    writer = PdfWriter()
    writer.add_blank_page(width=72, height=72)
    content = BytesIO()
    writer.write(content)
    return content.getvalue()


def _docx_content() -> bytes:
    document = Document()
    document.add_paragraph("Team document")
    content = BytesIO()
    document.save(content)
    return content.getvalue()


@pytest.mark.parametrize(
    ("filename", "content", "extension"),
    [
        ("guide.md", b"# Guide\n\nMarkdown content.\n", ".md"),
        ("notes.txt", b"Plain text content.\n", ".txt"),
        ("guide.pdf", _pdf_content(), ".pdf"),
        ("guide.docx", _docx_content(), ".docx"),
    ],
    ids=("markdown", "text", "pdf", "docx"),
)
def test_upload_stores_supported_document_and_creates_job(
    client: TestClient,
    filename: str,
    content: bytes,
    extension: str,
) -> None:
    kb_directory = _create_knowledge_base(client)

    response = client.post(
        "/knowledge-bases/team-docs/documents",
        files={"file": (filename, content, "application/octet-stream")},
    )

    assert response.status_code == 201
    payload = response.json()
    document = payload["document"]
    job = payload["job"]
    assert document["original_filename"] == filename
    assert document["extension"] == extension
    assert document["sha256"] == hashlib.sha256(content).hexdigest()
    assert document["size_bytes"] == len(content)
    assert document["status"] == "queued"
    assert Path(document["internal_filename"]).name == document["internal_filename"]
    assert "path" not in document
    assert job["knowledge_base_id"] == "team-docs"
    assert job["document_ids"] == [document["id"]]
    assert job["status"] == "queued"
    assert (kb_directory / "documents" / document["internal_filename"]).read_bytes() == content
    assert DocumentStore(kb_directory).get(document["id"]).sha256 == document["sha256"]
    assert JobStore(kb_directory).get(job["id"]).document_ids == [document["id"]]


def test_upload_rejects_unsupported_extension(client: TestClient) -> None:
    _create_knowledge_base(client)

    response = client.post(
        "/knowledge-bases/team-docs/documents",
        files={"file": ("archive.zip", b"content", "application/zip")},
    )

    assert response.status_code == 415


def test_upload_rejects_empty_file(client: TestClient) -> None:
    _create_knowledge_base(client)

    response = client.post(
        "/knowledge-bases/team-docs/documents",
        files={"file": ("empty.txt", b"", "text/plain")},
    )

    assert response.status_code == 400


def test_upload_rejects_file_over_configured_limit(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _create_knowledge_base(client)
    monkeypatch.setenv("MAX_UPLOAD_SIZE_BYTES", "4")

    response = client.post(
        "/knowledge-bases/team-docs/documents",
        files={"file": ("large.txt", b"12345", "text/plain")},
    )

    assert response.status_code == 413
    assert list((_get_registry().root / "team-docs" / "documents").iterdir()) == []


@pytest.mark.parametrize(
    ("filename", "content"),
    [
        ("invalid.pdf", b"not a pdf"),
        ("invalid.docx", b"not a docx"),
    ],
)
def test_upload_rejects_invalid_container_signature(
    client: TestClient,
    filename: str,
    content: bytes,
) -> None:
    _create_knowledge_base(client)

    response = client.post(
        "/knowledge-bases/team-docs/documents",
        files={"file": (filename, content, "application/octet-stream")},
    )

    assert response.status_code == 400


def test_upload_rejects_duplicate_content_without_creating_extra_records(
    client: TestClient,
) -> None:
    kb_directory = _create_knowledge_base(client)
    content = b"# Same content\n"
    first = client.post(
        "/knowledge-bases/team-docs/documents",
        files={"file": ("first.md", content, "text/markdown")},
    )
    second = client.post(
        "/knowledge-bases/team-docs/documents",
        files={"file": ("second.md", content, "text/markdown")},
    )

    assert first.status_code == 201
    assert second.status_code == 409
    assert len(DocumentStore(kb_directory).list()) == 1
    assert len(JobStore(kb_directory).list()) == 1
    assert len(list((kb_directory / "documents").iterdir())) == 1


def test_concurrent_duplicate_uploads_create_only_one_document(
    client: TestClient,
) -> None:
    kb_directory = _create_knowledge_base(client)
    barrier = Barrier(2)
    content = b"# Concurrent duplicate\n"

    def upload():
        barrier.wait(timeout=5)
        return client.post(
            "/knowledge-bases/team-docs/documents",
            files={"file": ("guide.md", content, "text/markdown")},
        )

    with ThreadPoolExecutor(max_workers=2) as executor:
        responses = list(executor.map(lambda _: upload(), range(2)))

    assert sorted(response.status_code for response in responses) == [201, 409]
    assert len(DocumentStore(kb_directory).list()) == 1
    assert len(JobStore(kb_directory).list()) == 1
    assert list(_get_registry().root.glob(".upload-*.tmp")) == []


def test_upload_rejects_unknown_knowledge_base(client: TestClient) -> None:
    response = client.post(
        "/knowledge-bases/missing/documents",
        files={"file": ("guide.md", b"# Guide", "text/markdown")},
    )

    assert response.status_code == 404


def test_upload_rejects_built_in_knowledge_base(client: TestClient) -> None:
    response = client.post(
        "/knowledge-bases/fastapi/documents",
        files={"file": ("guide.md", b"# Guide", "text/markdown")},
    )

    assert response.status_code == 403


def test_upload_cleans_document_file_and_job_when_dispatch_fails(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    kb_directory = _create_knowledge_base(client)
    monkeypatch.setattr(
        KnowledgeBaseService,
        "_worker_for",
        lambda self, kb_id: RejectingWorker(),
    )

    response = client.post(
        "/knowledge-bases/team-docs/documents",
        files={"file": ("guide.md", b"# Guide\n", "text/markdown")},
    )

    assert response.status_code == 503
    assert DocumentStore(kb_directory).list() == []
    assert JobStore(kb_directory).list() == []
    assert list((kb_directory / "documents").iterdir()) == []


@pytest.mark.parametrize(
    "filename",
    ["../guide.md", r"..\guide.md", "CON.txt"],
)
def test_upload_rejects_unsafe_filenames(
    client: TestClient,
    filename: str,
) -> None:
    _create_knowledge_base(client)

    response = client.post(
        "/knowledge-bases/team-docs/documents",
        files={"file": (filename, b"# Guide", "text/markdown")},
    )

    assert response.status_code == 400
