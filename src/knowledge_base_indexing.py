"""Per-knowledge-base chunking, FAISS rebuild, and recoverable index installation."""

from __future__ import annotations

import json
import os
import shutil
import uuid
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from src.ingestion.chunker import ChunkingConfig
from src.ingestion.document_chunks import document_to_chunks
from src.knowledge_base_records import (
    DOCUMENT_STATUS_FAILED,
    DOCUMENT_STATUS_PROCESSING,
    DOCUMENT_STATUS_READY,
    DocumentStore,
    JobStore,
)
from src.knowledge_bases import KnowledgeBaseRegistry
from src.retrieval.build_vector_index import build_vector_index
from src.retrieval.embeddings import EmbeddingService
from src.retrieval.vector_store import IndexArtifactError, VectorStore

CURRENT_INDEX_DIRECTORY = "current"
CORPUS_FILENAME = "chunks.jsonl"
MAX_ERROR_LENGTH = 500

IndexChangedHook = Callable[[str], None]


class IndexingError(RuntimeError):
    """Raised when a rebuild cannot produce a trustworthy index for a knowledge base."""


@dataclass(frozen=True)
class IndexingResult:
    """Outcome of one indexing request scoped to a single knowledge base."""

    kb_id: str
    document_ids: list[str]
    vector_count: int
    chunk_count: int
    failed_documents: dict[str, str] = field(default_factory=dict)
    index_path: Path | None = None


def _short_error(error: BaseException) -> str:
    """Keep a single-line, bounded failure reason for persisted records."""
    message = " ".join(str(error).split()) or error.__class__.__name__
    return message[:MAX_ERROR_LENGTH]


def _write_text_atomic(path: Path, text: str) -> None:
    """Replace a text file without exposing a partially written version."""
    temporary = path.with_suffix(f".{uuid.uuid4().hex}.tmp")
    try:
        temporary.write_text(text, encoding="utf-8")
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def write_jsonl_atomic(path: Path, records: Iterable[dict[str, object]]) -> int:
    """Write chunk records as JSONL and return the record count."""
    lines = [json.dumps(record, ensure_ascii=False) for record in records]
    _write_text_atomic(path, "".join(f"{line}\n" for line in lines))
    return len(lines)


def merge_chunk_files(paths: Sequence[Path], output: Path) -> int:
    """Merge per-document chunk files deterministically into one corpus file."""
    lines: list[str] = []
    for path in sorted(paths):
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                lines.append(line)
    _write_text_atomic(output, "".join(f"{line}\n" for line in lines))
    return len(lines)


def _is_valid_index(directory: Path, index_name: str) -> bool:
    """Check that a directory holds a loadable, internally consistent artifact set."""
    try:
        VectorStore.load(directory, name=index_name)
    except (FileNotFoundError, IndexArtifactError, ValueError):
        return False
    return True


def install_index(staging: Path, index_root: Path, index_name: str) -> Path:
    """Validate a staged build and swap it in, keeping the previous index recoverable."""
    VectorStore.load(staging, name=index_name)
    current = index_root / CURRENT_INDEX_DIRECTORY
    backup = index_root / f".previous-{uuid.uuid4().hex}"
    moved_previous = False
    if current.exists():
        os.replace(current, backup)
        moved_previous = True
    try:
        os.replace(staging, current)
    except OSError as error:
        if moved_previous and backup.exists():
            os.replace(backup, current)
        raise IndexingError("Unable to install the rebuilt index") from error
    if moved_previous and backup.exists():
        shutil.rmtree(backup, ignore_errors=True)
    return current


def retire_index(index_root: Path) -> Path | None:
    """Make a knowledge base unindexed while retaining its last index as a backup."""
    current = index_root / CURRENT_INDEX_DIRECTORY
    if not current.exists():
        return None
    retired = index_root / f".retired-{uuid.uuid4().hex}"
    os.replace(current, retired)
    previous_backups = sorted(
        index_root.glob(".retired-*"),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    for stale in previous_backups[1:]:
        shutil.rmtree(stale, ignore_errors=True)
    return retired


def recover_index_directory(index_root: Path, index_name: str) -> str:
    """Repair an interrupted index swap, never discarding the only valid artifacts.

    Returns a short status: ``no-index``, ``unchanged``, ``restored-previous``,
    or ``index-invalid``.
    """
    if not index_root.is_dir():
        return "no-index"

    for staging in index_root.glob(".staging-*"):
        shutil.rmtree(staging, ignore_errors=True)

    current = index_root / CURRENT_INDEX_DIRECTORY
    if current.exists() and _is_valid_index(current, index_name):
        for backup in index_root.glob(".previous-*"):
            shutil.rmtree(backup, ignore_errors=True)
        return "unchanged"

    candidates = sorted(
        index_root.glob(".previous-*"),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    for candidate in candidates:
        if not _is_valid_index(candidate, index_name):
            continue
        if current.exists():
            os.replace(current, index_root / f".corrupt-{uuid.uuid4().hex}")
        os.replace(candidate, current)
        for stale in candidates:
            if stale != candidate and stale.exists():
                shutil.rmtree(stale, ignore_errors=True)
        return "restored-previous"

    if current.exists():
        os.replace(current, index_root / f".corrupt-{uuid.uuid4().hex}")
        return "index-invalid"
    return "no-index"


class KnowledgeBaseIndexer:
    """Rebuilds one isolated index per knowledge base from its stored uploads."""

    def __init__(
        self,
        registry: KnowledgeBaseRegistry,
        embedding_service: EmbeddingService | None = None,
        chunking_config: ChunkingConfig | None = None,
        batch_size: int = 32,
        on_index_changed: IndexChangedHook | None = None,
    ) -> None:
        if batch_size <= 0:
            raise ValueError("batch_size must be greater than zero")
        self.registry = registry
        self.embedding_service = embedding_service or EmbeddingService()
        self.chunking_config = chunking_config or ChunkingConfig()
        self.batch_size = batch_size
        self.on_index_changed = on_index_changed

    def _kb_directory(self, kb_id: str) -> Path:
        """Resolve a writable knowledge-base folder, refusing the built-in corpus."""
        knowledge_base = self.registry.get(kb_id)
        if knowledge_base.built_in:
            raise PermissionError("Built-in knowledge bases are read-only.")
        folder = (self.registry.root / knowledge_base.id).resolve()
        if folder.parent != self.registry.root or not folder.is_dir():
            raise ValueError("Invalid knowledge-base directory.")
        return folder

    def _store(self, folder: Path, lock: object) -> DocumentStore:
        return DocumentStore(folder, lock=lock)

    def _chunk_document(
        self, folder: Path, store: DocumentStore, document_id: str
    ) -> tuple[str, list[dict[str, object]]]:
        """Chunk one stored upload, returning its identifier and chunk records."""
        record = store.get(document_id)
        documents_directory = (folder / "documents").resolve()
        document_path = (
            documents_directory / record.internal_filename
        ).resolve()
        if (
            record.internal_filename != f"{record.id}{record.extension}"
            or document_path.parent != documents_directory
            or document_path.name != record.internal_filename
        ):
            raise ValueError("Invalid document storage path.")
        chunks = document_to_chunks(
            document_path,
            record.extension,
            doc_id=record.id,
            source=record.original_filename,
            display_name=record.original_filename,
            config=self.chunking_config,
        )
        return record.id, chunks

    def index_documents(
        self,
        kb_id: str,
        document_ids: Sequence[str],
        *,
        job_id: str | None = None,
    ) -> IndexingResult:
        """Chunk the requested documents and rebuild this knowledge base's index."""
        folder = self._kb_directory(kb_id)
        lock = self.registry.lock_for(kb_id)
        index_root = folder / "index"
        processed = folder / "processed"

        with lock:
            store = self._store(folder, lock)
            processed.mkdir(parents=True, exist_ok=True)
            index_root.mkdir(parents=True, exist_ok=True)
            recover_index_directory(index_root, kb_id)

            failures: dict[str, str] = {}
            chunked_documents: dict[str, int] = {}
            for document_id in document_ids:
                try:
                    record = store.get(document_id)
                except KeyError:
                    failures[document_id] = "document does not exist"
                    continue
                store.update(record.id, DOCUMENT_STATUS_PROCESSING, error=None)
                chunk_path = processed / f"{record.id}.jsonl"
                try:
                    _, chunks = self._chunk_document(folder, store, record.id)
                    write_jsonl_atomic(chunk_path, chunks)
                except Exception as error:
                    chunk_path.unlink(missing_ok=True)
                    message = _short_error(error)
                    store.update(record.id, DOCUMENT_STATUS_FAILED, error=message)
                    failures[record.id] = message
                    continue
                chunked_documents[record.id] = len(chunks)

            ready_ids = {
                record.id
                for record in store.list()
                if record.status == DOCUMENT_STATUS_READY
            } | chunked_documents.keys()
            chunk_files = [
                path
                for path in processed.glob("*.jsonl")
                if path.stem in ready_ids and path.name != CORPUS_FILENAME
            ]
            corpus = processed / CORPUS_FILENAME
            try:
                chunk_count = merge_chunk_files(chunk_files, corpus)
            except Exception as error:
                for document_id in chunked_documents:
                    store.update(
                        document_id,
                        DOCUMENT_STATUS_FAILED,
                        error=_short_error(error),
                    )
                    (processed / f"{document_id}.jsonl").unlink(missing_ok=True)
                if self.on_index_changed is not None:
                    self.on_index_changed(kb_id)
                raise IndexingError(
                    f"Unable to prepare chunks for knowledge base {kb_id}"
                ) from error

            if chunk_count == 0:
                corpus.unlink(missing_ok=True)
                retire_index(index_root)
                if self.on_index_changed is not None:
                    self.on_index_changed(kb_id)
                return IndexingResult(
                    kb_id=kb_id,
                    document_ids=list(document_ids),
                    vector_count=0,
                    chunk_count=0,
                    failed_documents=failures,
                    index_path=None,
                )

            staging = index_root / f".staging-{uuid.uuid4().hex}"
            try:
                staging.mkdir()
                store_obj = build_vector_index(
                    corpus,
                    staging,
                    embedding_service=self.embedding_service,
                    batch_size=self.batch_size,
                    index_name=kb_id,
                )
                index_path = install_index(staging, index_root, kb_id)
            except Exception as error:
                shutil.rmtree(staging, ignore_errors=True)
                message = _short_error(error)
                for document_id in chunked_documents:
                    store.update(
                        document_id,
                        DOCUMENT_STATUS_FAILED,
                        error=message,
                    )
                    (processed / f"{document_id}.jsonl").unlink(missing_ok=True)
                remaining_ready_ids = {
                    record.id
                    for record in store.list()
                    if record.status == DOCUMENT_STATUS_READY
                }
                remaining_chunk_files = [
                    path
                    for path in processed.glob("*.jsonl")
                    if path.stem in remaining_ready_ids
                    and path.name != CORPUS_FILENAME
                ]
                if remaining_chunk_files:
                    merge_chunk_files(remaining_chunk_files, corpus)
                else:
                    corpus.unlink(missing_ok=True)
                if self.on_index_changed is not None:
                    self.on_index_changed(kb_id)
                raise IndexingError(
                    f"Unable to build the index for knowledge base {kb_id}"
                ) from error

            for document_id, document_chunk_count in chunked_documents.items():
                store.update(
                    document_id,
                    DOCUMENT_STATUS_READY,
                    chunk_count=document_chunk_count,
                    error=None,
                )
            if self.on_index_changed is not None:
                self.on_index_changed(kb_id)
            return IndexingResult(
                kb_id=kb_id,
                document_ids=list(document_ids),
                vector_count=store_obj.vector_count,
                chunk_count=chunk_count,
                failed_documents=failures,
                index_path=index_path,
            )

    def index_job(self, kb_id: str, job_id: str) -> IndexingResult:
        """Worker callback body bound to one knowledge base's own job store."""
        folder = self._kb_directory(kb_id)
        job = JobStore(folder).get(job_id)
        if job.knowledge_base_id != kb_id:
            raise IndexingError("Job does not belong to this knowledge base")
        result = self.index_documents(kb_id, job.document_ids, job_id=job.id)
        if result.failed_documents:
            details = "; ".join(
                f"{document_id}: {message}"
                for document_id, message in sorted(result.failed_documents.items())
            )
            message = f"{len(result.failed_documents)} document(s) failed to index: {details}"
            raise IndexingError(message[:MAX_ERROR_LENGTH])
        return result
