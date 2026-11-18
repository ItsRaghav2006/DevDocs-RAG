"""Tests for knowledge-base document and indexing-job management APIs."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.api.main import _get_registry, app
from src.knowledge_base_records import DocumentStore, JobStore
from src.knowledge_base_service import KnowledgeBaseService


class AcceptingWorker:
    def submit(self, job_id: str) -> bool:
        return True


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


def _create_knowledge_base(client: TestClient, kb_id: str) -> Path:
    response = client.post(
        "/knowledge-bases",
        json={"id": kb_id, "name": kb_id.title()},
    )
    assert response.status_code == 201
    return _get_registry().root / kb_id


def test_document_and_job_lists_are_knowledge_base_scoped(client: TestClient) -> None:
    team = _create_knowledge_base(client, "team-docs")
    other = _create_knowledge_base(client, "other-docs")
    team_record = DocumentStore(team).create("team.md", ".md", "team-hash", 12)
    other_record = DocumentStore(other).create("other.txt", ".txt", "other-hash", 13)
    team_job = JobStore(team).create("team-docs", [team_record.id])
    other_job = JobStore(other).create("other-docs", [other_record.id])
    foreign_job = JobStore(team).create("other-docs", [other_record.id])

    documents = client.get("/knowledge-bases/team-docs/documents")
    jobs = client.get("/knowledge-bases/team-docs/jobs")

    assert documents.status_code == 200
    assert documents.json() == [
        {
            "id": team_record.id,
            "original_filename": "team.md",
            "extension": ".md",
            "size_bytes": 12,
            "uploaded_at": team_record.uploaded_at,
            "status": "queued",
            "chunk_count": 0,
            "error": None,
        }
    ]
    assert jobs.status_code == 200
    assert {job["id"] for job in jobs.json()} == {team_job.id}
    assert foreign_job.id not in {job["id"] for job in jobs.json()}

    assert client.get(
        f"/knowledge-bases/team-docs/jobs/{team_job.id}"
    ).json()["knowledge_base_id"] == "team-docs"
    assert client.get(
        f"/knowledge-bases/team-docs/jobs/{other_job.id}"
    ).status_code == 404
    assert client.get(
        f"/knowledge-bases/team-docs/jobs/{foreign_job.id}"
    ).status_code == 404


def test_builtin_management_lists_do_not_create_mutable_stores(client: TestClient) -> None:
    registry = _get_registry()
    builtin_folder = registry.root / "fastapi"

    assert client.get("/knowledge-bases/fastapi/documents").json() == []
    assert client.get("/knowledge-bases/fastapi/jobs").json() == []
    assert client.get("/knowledge-bases/fastapi/jobs/unknown").status_code == 404
    assert not builtin_folder.exists()


def test_document_delete_removes_file_and_processed_chunks(client: TestClient) -> None:
    folder = _create_knowledge_base(client, "team-docs")
    record = DocumentStore(folder).create("guide.md", ".md", "digest", 9)
    stored_file = folder / "documents" / record.internal_filename
    chunk_file = folder / "processed" / f"{record.id}.jsonl"
    stored_file.write_text("# Guide", encoding="utf-8")
    chunk_file.write_text('{"chunk_id":"chunk"}\n', encoding="utf-8")

    response = client.delete(
        f"/knowledge-bases/team-docs/documents/{record.id}"
    )

    assert response.status_code == 204
    assert DocumentStore(folder).list() == []
    assert not stored_file.exists()
    assert not chunk_file.exists()
    assert not (folder / "index" / "current").exists()


def test_document_delete_maps_unknown_builtin_and_busy_errors(
    client: TestClient,
) -> None:
    folder = _create_knowledge_base(client, "team-docs")
    record = DocumentStore(folder).create("guide.md", ".md", "digest", 9)
    active_job = JobStore(folder).create("team-docs", [record.id])

    assert client.delete(
        f"/knowledge-bases/team-docs/documents/{record.id}"
    ).status_code == 409
    assert client.delete(
        "/knowledge-bases/team-docs/documents/missing"
    ).status_code == 404
    assert client.delete(
        "/knowledge-bases/fastapi/documents/missing"
    ).status_code == 403
    assert JobStore(folder).get(active_job.id).status == "queued"


def test_management_apis_report_unknown_knowledge_bases(client: TestClient) -> None:
    assert client.get("/knowledge-bases/missing/documents").status_code == 404
    assert client.get("/knowledge-bases/missing/jobs").status_code == 404
    assert client.get("/knowledge-bases/missing/jobs/any").status_code == 404
