
"""Persistent document and indexing-job records for knowledge bases."""

from __future__ import annotations

import json
import os
import uuid
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from threading import RLock
from typing import Any

DOCUMENT_STATUS_QUEUED = "queued"
DOCUMENT_STATUS_PROCESSING = "processing"
DOCUMENT_STATUS_READY = "ready"
DOCUMENT_STATUS_FAILED = "failed"

ACTIVE_DOCUMENT_STATUSES = frozenset(
    {DOCUMENT_STATUS_QUEUED, DOCUMENT_STATUS_PROCESSING}
)

ALLOWED_DOCUMENT_TRANSITIONS = {
    DOCUMENT_STATUS_QUEUED: {DOCUMENT_STATUS_PROCESSING, DOCUMENT_STATUS_FAILED},
    DOCUMENT_STATUS_PROCESSING: {DOCUMENT_STATUS_READY, DOCUMENT_STATUS_FAILED},
    DOCUMENT_STATUS_READY: {DOCUMENT_STATUS_PROCESSING, DOCUMENT_STATUS_FAILED},
    DOCUMENT_STATUS_FAILED: {DOCUMENT_STATUS_PROCESSING},
}


class _Preserve:
    """Sentinel marking a field that must keep its persisted value."""

    def __repr__(self) -> str:
        return "PRESERVE"


PRESERVE = _Preserve()


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _write(path: Path, value: object) -> None:
    temporary = path.with_suffix(f".{uuid.uuid4().hex}.tmp")
    try:
        temporary.write_text(
            json.dumps(value, indent=2) + "\n",
            encoding="utf-8",
        )
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


@dataclass(frozen=True)
class DocumentRecord:
    id: str
    original_filename: str
    internal_filename: str
    extension: str
    sha256: str
    size_bytes: int
    uploaded_at: str
    status: str = "queued"
    chunk_count: int = 0
    error: str | None = None


class DocumentStore:
    def __init__(self, kb_directory: Path, lock: Any | None = None) -> None:
        self.directory = kb_directory / "documents"
        self.path = kb_directory / "documents.json"
        self.lock = lock if lock is not None else RLock()

        with self.lock:
            self.directory.mkdir(parents=True, exist_ok=True)
            if not self.path.exists():
                _write(self.path, [])

    def list(self) -> list[DocumentRecord]:
        with self.lock:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return [DocumentRecord(**item) for item in data]

    def get(self, document_id: str) -> DocumentRecord:
        with self.lock:
            for record in self.list():
                if record.id == document_id:
                    return record
            raise KeyError(document_id)

    def _replace(self, record: DocumentRecord) -> DocumentRecord:
        with self.lock:
            records = self.list()
            if not any(item.id == record.id for item in records):
                raise KeyError(record.id)

            _write(
                self.path,
                [
                    asdict(record) if item.id == record.id else asdict(item)
                    for item in records
                ],
            )
            return record

    def update(
        self,
        document_id: str,
        status: str,
        chunk_count: int | None = None,
        error: str | None | _Preserve = PRESERVE,
    ) -> DocumentRecord:
        """Apply a validated status change, preserving existing optional fields by default."""
        with self.lock:
            record = self.get(document_id)
            if status not in ALLOWED_DOCUMENT_TRANSITIONS:
                raise ValueError("unknown document status")
            if status != record.status and status not in ALLOWED_DOCUMENT_TRANSITIONS[
                record.status
            ]:
                raise ValueError("invalid document status transition")
            updated = DocumentRecord(
                record.id,
                record.original_filename,
                record.internal_filename,
                record.extension,
                record.sha256,
                record.size_bytes,
                record.uploaded_at,
                status,
                record.chunk_count if chunk_count is None else chunk_count,
                record.error if isinstance(error, _Preserve) else error,
            )
            return self._replace(updated)

    def delete(self, document_id: str) -> None:
        with self.lock:
            records = self.list()
            if not any(item.id == document_id for item in records):
                raise KeyError(document_id)

            _write(
                self.path,
                [
                    asdict(item)
                    for item in records
                    if item.id != document_id
                ],
            )

    def create(
        self,
        filename: str,
        extension: str,
        digest: str,
        size_bytes: int,
    ) -> DocumentRecord:
        with self.lock:
            records = self.list()

            if any(item.sha256 == digest for item in records):
                raise ValueError("duplicate document content")

            identifier = uuid.uuid4().hex
            record = DocumentRecord(
                identifier,
                filename,
                f"{identifier}{extension}",
                extension,
                digest,
                size_bytes,
                _now(),
            )

            _write(
                self.path,
                [*(asdict(item) for item in records), asdict(record)],
            )
            return record


@dataclass(frozen=True)
class JobRecord:
    id: str
    knowledge_base_id: str
    document_ids: list[str]
    status: str
    created_at: str
    updated_at: str
    error: str | None = None


class JobStore:
    ALLOWED_TRANSITIONS = {
        "queued": {"processing", "failed"},
        "processing": {"ready", "failed"},
        "ready": set(),
        "failed": set(),
    }

    def __init__(self, kb_directory: Path, lock: Any | None = None) -> None:
        self.directory = kb_directory / "jobs"
        self.lock = lock if lock is not None else RLock()

        with self.lock:
            self.directory.mkdir(parents=True, exist_ok=True)

    def create(self, kb_id: str, document_ids: list[str]) -> JobRecord:
        with self.lock:
            now = _now()
            record = JobRecord(
                uuid.uuid4().hex,
                kb_id,
                document_ids,
                "queued",
                now,
                now,
            )
            _write(self.directory / f"{record.id}.json", asdict(record))
            return record

    def get(self, job_id: str) -> JobRecord:
        with self.lock:
            path = self.directory / f"{job_id}.json"
            if not path.is_file():
                raise KeyError(job_id)

            return JobRecord(
                **json.loads(path.read_text(encoding="utf-8"))
            )

    def delete(self, job_id: str) -> None:
        with self.lock:
            path = self.directory / f"{job_id}.json"
            if not path.is_file():
                raise KeyError(job_id)
            path.unlink()

    def list(self) -> list[JobRecord]:
        with self.lock:
            records = [
                JobRecord(**json.loads(path.read_text(encoding="utf-8")))
                for path in self.directory.glob("*.json")
            ]
            return sorted(records, key=lambda job: job.created_at)

    def update(
        self,
        job_id: str,
        status: str,
        error: str | None = None,
    ) -> JobRecord:
        with self.lock:
            job = self.get(job_id)

            if status not in self.ALLOWED_TRANSITIONS[job.status]:
                raise ValueError("invalid job status transition")

            updated = JobRecord(
                job.id,
                job.knowledge_base_id,
                job.document_ids,
                status,
                job.created_at,
                _now(),
                error,
            )

            _write(
                self.directory / f"{job_id}.json",
                asdict(updated),
            )
            return updated

    def recover(self) -> None:
        with self.lock:
            for path in self.directory.glob("*.json"):
                data = json.loads(path.read_text(encoding="utf-8"))

                if data["status"] == "processing":
                    data.update(
                        status="failed",
                        error="interrupted by restart",
                        updated_at=_now(),
                    )
                    _write(path, data)
