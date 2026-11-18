"""Bounded process-local worker for persistent knowledge-base jobs."""

from __future__ import annotations

from collections.abc import Callable
from queue import Full, Queue
from threading import Event, Lock, Thread

from src.knowledge_base_records import JobStore


class JobWorker:
    """Executes queued job IDs once; suitable only for a single API process."""

    def __init__(
        self,
        store: JobStore,
        callback: Callable[[str], None],
        workers: int = 1,
        capacity: int = 100,
    ) -> None:
        if workers <= 0 or capacity <= 0:
            raise ValueError("workers and capacity must be greater than zero")
        self.store = store
        self.callback = callback
        self.queue: Queue[str | None] = Queue(maxsize=capacity)
        self._active: set[str] = set()
        self._lock = Lock()
        self._stopping = Event()
        self._threads = [Thread(target=self._run, daemon=True) for _ in range(workers)]
        for thread in self._threads:
            thread.start()

    def submit(self, job_id: str) -> bool:
        """Queue a job once; False means duplicate, stopped, or queue full."""
        with self._lock:
            if self._stopping.is_set() or job_id in self._active:
                return False
            try:
                self.queue.put_nowait(job_id)
            except Full:
                return False
            self._active.add(job_id)
            return True

    def _run(self) -> None:
        while True:
            job_id = self.queue.get()
            if job_id is None:
                self.queue.task_done()
                return
            try:
                self.store.update(job_id, "processing")
                self.callback(job_id)
                self.store.update(job_id, "ready")
            except Exception as error:
                try:
                    self.store.update(job_id, "failed", str(error))
                except (KeyError, ValueError):
                    pass
            finally:
                with self._lock:
                    self._active.discard(job_id)
                self.queue.task_done()

    def shutdown(self) -> None:
        """Stop accepting work and wait for active workers to exit."""
        self._stopping.set()
        for _ in self._threads:
            self.queue.put(None)
        for thread in self._threads:
            thread.join()
