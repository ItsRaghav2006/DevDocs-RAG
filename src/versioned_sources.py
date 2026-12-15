"""Immutable source snapshots stored separately from production indexes."""
from __future__ import annotations

import hashlib
import hmac
import re
from pathlib import Path

from pydantic import Field

from src.generation.verification_schemas import VerificationModel
from src.ingestion.extractors import SUPPORTED_EXTENSIONS, extract_text
from src.knowledge_base_records import DocumentStore, _write

MAX_TEXT = 250_000
MAX_UPLOAD = 10 * 1024 * 1024
MAX_SNAPSHOTS = 100
VERSION = r"[0-9]+(?:\.[0-9]+){1,2}(?:[-+][a-zA-Z0-9.-]+)?"


def sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


class Edition(VerificationModel):
    library: str = Field(pattern=r"^[a-z0-9][a-z0-9_.-]{0,79}$")
    version: str = Field(pattern="^"+VERSION+"$", max_length=80)
    release_id: str = Field(min_length=1, max_length=120)
    source_revision: str = Field(min_length=1, max_length=120)
    document_key: str = Field(min_length=1, max_length=250)


class SnapshotInput(Edition):
    source: str = Field(min_length=1, max_length=500)
    text: str = Field(min_length=1, max_length=MAX_TEXT)


class Snapshot(SnapshotInput):
    snapshot_id: str = Field(pattern=r"^[a-f0-9]{64}$")
    source_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    original_upload_sha256: str | None = None


def _identity(entry: Edition) -> str:
    return sha(entry.model_dump_json(include=set(Edition.model_fields)))


class SnapshotStore:
    """Caller holds the registry's KB lock for reads and writes."""

    def __init__(self, root: Path):
        self.directory = root / "source-snapshots"
        if self.directory.resolve() != self.directory:
            raise ValueError("unsafe snapshot directory")

    def get(self, key: str) -> Snapshot:
        if not re.fullmatch(r"[a-f0-9]{64}", key):
            raise ValueError("invalid snapshot identifier")
        path = self.directory / (key+".json")
        if path.resolve() != path or path.stat().st_size > MAX_TEXT*8:
            raise ValueError("invalid snapshot file")
        snapshot = Snapshot.model_validate_json(path.read_bytes())
        if (snapshot.snapshot_id != key or _identity(snapshot) != key
                or not hmac.compare_digest(snapshot.source_sha256, sha(snapshot.text))):
            raise ValueError("snapshot integrity check failed")
        return snapshot

    def list(self) -> list[Snapshot]:
        paths = sorted(self.directory.glob("*.json"))
        if len(paths) > MAX_SNAPSHOTS:
            raise ValueError("snapshot limit exceeded")
        return [self.get(path.stem) for path in paths]

    def add(self, entry: SnapshotInput, upload_sha: str | None = None) -> Snapshot:
        if not entry.text.strip():
            raise ValueError("snapshot text must not be blank")
        key = _identity(entry)
        snapshot = Snapshot(**entry.model_dump(), snapshot_id=key,
                            source_sha256=sha(entry.text), original_upload_sha256=upload_sha)
        try:
            existing = self.get(key)
        except FileNotFoundError:
            if len(self.list()) >= MAX_SNAPSHOTS:
                raise ValueError("snapshot limit exceeded")
            self.directory.mkdir(parents=True, exist_ok=True)
            _write(self.directory / (key+".json"), snapshot.model_dump())
            return snapshot
        if existing != snapshot:
            raise SnapshotConflict("snapshot identity already exists with different content")
        return existing


class SnapshotConflict(ValueError):
    pass


def read_upload(folder: Path, document_id: str) -> tuple[str, str, str]:
    """Read original upload through trusted registry metadata, never a candidate URL."""
    if not (folder / "documents.json").is_file():
        raise KeyError(document_id)
    if (folder / "documents.json").resolve() != folder / "documents.json":
        raise ValueError("unsafe document metadata path")
    record = DocumentStore(folder).get(document_id)
    filename = record.internal_filename
    path = folder / "documents" / filename
    if (record.extension not in SUPPORTED_EXTENSIONS
            or not re.fullmatch(r"[a-zA-Z0-9_-]+", record.id)
            or filename != record.id+record.extension or path.resolve() != path):
        raise ValueError("unsafe upload path")

    def verify_bytes() -> None:
        if (path.stat().st_size != record.size_bytes or record.size_bytes > MAX_UPLOAD
                or hashlib.sha256(path.read_bytes()).hexdigest() != record.sha256):
            raise ValueError("original upload integrity check failed")

    verify_bytes()
    body = extract_text(path, record.extension)
    verify_bytes()
    if len(body) > MAX_TEXT:
        raise ValueError("extracted snapshot text exceeds budget")
    return body, record.original_filename, record.sha256


def resolve_legacy(folder: Path, candidates: list[dict]) -> tuple[list[dict], dict[str, str]]:
    """Attach exact unique spans from hash-checked uploads without touching the index."""
    if folder.resolve() != folder:
        raise ValueError("unsafe knowledge-base path")
    originals: dict[str, tuple[str, str] | None] = {}
    matched = {}
    rows = []
    for item in candidates:
        row = dict(item)
        for key in ("source_start_char", "source_end_char", "source_sha256",
                    "source_start_line", "source_end_line"):
            row.pop(key, None)
        doc, text = row["doc_id"], row["text"]
        if doc not in originals:
            try:
                raw, filename, _ = read_upload(folder, doc)
                originals[doc] = (raw, filename)
            except (KeyError, ValueError, OSError, RuntimeError):
                originals[doc] = None
        original = originals[doc]
        raw = original[0] if original and row.get("source") == original[1] else None
        start = raw.find(text) if raw and text else -1
        if start >= 0 and raw.find(text, start+1) < 0:
            row.update(source_start_char=start, source_end_char=start+len(text),
                       source_sha256=sha(raw))
            matched[doc] = raw
        rows.append(row)
    return rows, matched
