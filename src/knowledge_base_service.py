"""Composition root for knowledge-base indexing jobs, recovery, and safe deletion."""

from __future__ import annotations

from pathlib import Path
from threading import RLock

from src.knowledge_base_indexing import KnowledgeBaseIndexer, recover_index_directory
from src.knowledge_base_records import (
    DOCUMENT_STATUS_FAILED,
    DOCUMENT_STATUS_PROCESSING,
    DocumentStore,
    JobRecord,
    JobStore,
)
from src.knowledge_bases import KnowledgeBase, KnowledgeBaseRegistry
from src.retrieval.embeddings import EmbeddingService
from src.worker import JobWorker

ACTIVE_JOB_STATUSES = frozenset({"queued", "processing"})


class JobDispatchError(RuntimeError):
    """Raised when a queued job cannot be handed to a worker."""


class KnowledgeBaseBusyError(RuntimeError):
    """Raised when a knowledge base has active jobs and cannot be deleted."""


class DocumentBusyError(RuntimeError):
    """Raised when a document is being processed and cannot be deleted."""


class KnowledgeBaseService:
    """Owns one worker per knowledge base so jobs can never be routed to the wrong store."""

    def __init__(
        self,
        registry: KnowledgeBaseRegistry,
        indexer: KnowledgeBaseIndexer | None = None,
        embedding_service: EmbeddingService | None = None,
        workers: int = 1,
        capacity: int = 100,
    ) -> None:
        if workers <= 0 or capacity <= 0:
            raise ValueError("workers and capacity must be greater than zero")
        self.registry = registry
        self.indexer = indexer or KnowledgeBaseIndexer(
            registry,
            embedding_service=embedding_service or EmbeddingService(),
            on_index_changed=self.invalidate,
        )
        self.workers = workers
        self.capacity = capacity
        self._pool: dict[str, JobWorker] = {}
        self._generations: dict[str, int] = {}
        self._started = False
        self._lock = RLock()

    @property
    def started(self) -> bool:
        return self._started

    def generation(self, kb_id: str) -> int:
        """Return a counter that changes whenever this knowledge base's index moves."""
        return self._generations.get(kb_id, 0)

    def invalidate(self, kb_id: str) -> None:
        """Record an index change so cached searchers for this knowledge base expire."""
        self._generations[kb_id] = self._generations.get(kb_id, 0) + 1

    def _writable_knowledge_bases(self) -> list[KnowledgeBase]:
        return [
            knowledge_base
            for knowledge_base in self.registry.list()
            if not knowledge_base.built_in
        ]

    def _directory(self, kb_id: str) -> Path:
        knowledge_base = self.registry.get(kb_id)
        if knowledge_base.built_in:
            raise PermissionError("Built-in knowledge bases are read-only.")
        folder = (self.registry.root / knowledge_base.id).resolve()
        if folder.parent != self.registry.root or not folder.is_dir():
            raise ValueError("Invalid knowledge-base directory.")
        return folder

    def _job_store(self, kb_id: str) -> JobStore:
        return JobStore(self._directory(kb_id))

    @staticmethod
    def _has_active_jobs(store: JobStore) -> bool:
        return any(job.status in ACTIVE_JOB_STATUSES for job in store.list())

    def _worker_for(self, kb_id: str) -> JobWorker:
        with self._lock:
            worker = self._pool.get(kb_id)
            if worker is None:
                folder = self._directory(kb_id)
                worker = JobWorker(
                    JobStore(folder),
                    lambda job_id, bound_id=kb_id: self.indexer.index_job(bound_id, job_id),
                    workers=self.workers,
                    capacity=self.capacity,
                )
                self._pool[kb_id] = worker
            return worker

    def _take_worker(self, kb_id: str) -> JobWorker | None:
        with self._lock:
            return self._pool.pop(kb_id, None)

    def _recover_knowledge_base(self, kb_id: str) -> JobStore:
        """Repair interrupted artifacts and statuses for one knowledge base."""
        folder = self._directory(kb_id)
        recover_index_directory(folder / "index", kb_id)
        store = DocumentStore(folder, lock=self.registry.lock_for(kb_id))
        for record in store.list():
            if record.status == DOCUMENT_STATUS_PROCESSING:
                store.update(
                    record.id,
                    DOCUMENT_STATUS_FAILED,
                    error="interrupted by restart",
                )
        jobs = JobStore(folder)
        jobs.recover()
        return jobs

    def start(self) -> None:
        """Recover persisted state, then re-enqueue jobs that never finished queueing."""
        with self._lock:
            if self._started:
                return
            self._started = True
            try:
                pending: list[tuple[str, JobStore]] = []
                for knowledge_base in self._writable_knowledge_bases():
                    jobs = self._recover_knowledge_base(knowledge_base.id)
                    pending.append((knowledge_base.id, jobs))
                for kb_id, jobs in pending:
                    worker = self._worker_for(kb_id)
                    for job in jobs.list():
                        if job.status != "queued":
                            continue
                        if not worker.submit(job.id):
                            jobs.update(
                                job.id,
                                "failed",
                                error="unable to enqueue job on startup",
                            )
            except Exception:
                self._started = False
                raise

    def stop(self) -> None:
        """Stop every worker and wait for in-flight jobs to finish."""
        with self._lock:
            if not self._started:
                return
            self._started = False
            workers = list(self._pool.values())
            self._pool.clear()
        for worker in workers:
            worker.shutdown()

    def _require_started(self) -> None:
        if not self._started:
            raise JobDispatchError("indexing service is not running")

    def active_jobs(self, kb_id: str) -> list[JobRecord]:
        """Return queued or processing jobs for one knowledge base."""
        return [
            job
            for job in self._job_store(kb_id).list()
            if job.status in ACTIVE_JOB_STATUSES
        ]

    def create_job(self, kb_id: str, document_ids: list[str]) -> JobRecord:
        """Create and dispatch a job using this knowledge base's own job store."""
        self._require_started()
        identifiers = list(dict.fromkeys(document_ids))
        if not identifiers:
            raise ValueError("at least one document is required")
        folder = self._directory(kb_id)
        jobs = JobStore(folder)
        lock = self.registry.lock_for(kb_id)
        with lock:
            store = DocumentStore(folder, lock=lock)
            for document_id in identifiers:
                record = store.get(document_id)
                if record.status == DOCUMENT_STATUS_PROCESSING:
                    raise DocumentBusyError("document is already being processed")
            job = jobs.create(kb_id, identifiers)
        if not self._worker_for(kb_id).submit(job.id):
            jobs.update(job.id, "failed", error="unable to enqueue job")
            raise JobDispatchError("indexing queue is full or the service is stopping")
        return job

    def delete_document(self, kb_id: str, document_id: str) -> None:
        """Delete one upload and rebuild the knowledge base without it."""
        folder = self._directory(kb_id)
        lock = self.registry.lock_for(kb_id)
        with lock:
            store = DocumentStore(folder, lock=lock)
            record = store.get(document_id)
            documents_directory = (folder / "documents").resolve()
            document_path = (
                documents_directory / record.internal_filename
            ).resolve()
            processed_directory = (folder / "processed").resolve()
            chunk_path = (
                processed_directory / f"{record.id}.jsonl"
            ).resolve()
            if (
                record.internal_filename != f"{record.id}{record.extension}"
                or document_path.parent != documents_directory
                or document_path.name != record.internal_filename
                or chunk_path.parent != processed_directory
            ):
                raise ValueError("Invalid document storage path.")
            if record.status == DOCUMENT_STATUS_PROCESSING:
                raise DocumentBusyError("document is currently being processed")
            if any(
                document_id in job.document_ids
                for job in JobStore(folder).list()
                if job.status in ACTIVE_JOB_STATUSES
            ):
                raise DocumentBusyError("document belongs to an active job")
            store.delete(document_id)
            document_path.unlink(missing_ok=True)
            chunk_path.unlink(missing_ok=True)
            generation = self.generation(kb_id)
            try:
                self.indexer.index_documents(kb_id, [])
            finally:
                if self.generation(kb_id) == generation:
                    self.invalidate(kb_id)

    def delete_knowledge_base(self, kb_id: str) -> None:
        """Delete a knowledge base only when none of its jobs are still active."""
        folder = self._directory(kb_id)
        lock = self.registry.lock_for(kb_id)
        with lock:
            if self._has_active_jobs(JobStore(folder)):
                raise KnowledgeBaseBusyError("knowledge base has active jobs")
        worker = self._take_worker(kb_id)
        if worker is not None:
            worker.shutdown()
        with lock:
            if self._has_active_jobs(JobStore(folder)):
                raise KnowledgeBaseBusyError("knowledge base has active jobs")
            self.registry.delete(kb_id)
        with self._lock:
            self._generations.pop(kb_id, None)
