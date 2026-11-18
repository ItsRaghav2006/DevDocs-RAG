from pathlib import Path
from threading import Event

from src.knowledge_base_records import JobStore
from src.worker import JobWorker


def _job(store: JobStore) -> str:
    return store.create("kb", ["document"]).id


def test_worker_marks_successful_job_ready(tmp_path: Path) -> None:
    store = JobStore(tmp_path)
    completed = Event()
    worker = JobWorker(store, lambda job_id: completed.set())
    job_id = _job(store)
    assert worker.submit(job_id)
    assert completed.wait(1)
    worker.queue.join()
    assert store.get(job_id).status == "ready"
    worker.shutdown()


def test_worker_persists_callback_failure(tmp_path: Path) -> None:
    store = JobStore(tmp_path)
    worker = JobWorker(store, lambda job_id: (_ for _ in ()).throw(RuntimeError("boom")))
    job_id = _job(store)
    assert worker.submit(job_id)
    worker.queue.join()
    assert store.get(job_id).status == "failed"
    assert "boom" in (store.get(job_id).error or "")
    worker.shutdown()


def test_worker_prevents_duplicates_and_rejects_after_shutdown(tmp_path: Path) -> None:
    store = JobStore(tmp_path)
    started, release = Event(), Event()
    worker = JobWorker(store, lambda job_id: (started.set(), release.wait()))
    job_id = _job(store)
    assert worker.submit(job_id)
    assert started.wait(1)
    assert not worker.submit(job_id)
    release.set()
    worker.queue.join()
    worker.shutdown()
    assert not worker.submit(job_id)


def test_worker_queue_capacity_and_multiple_workers(tmp_path: Path) -> None:
    store = JobStore(tmp_path)
    gate = Event()
    started = [Event(), Event()]

    first, second, third, fourth = [_job(store) for _ in range(4)]

    def callback(job_id: str) -> None:
        if job_id == first:
            started[0].set()
        elif job_id == second:
            started[1].set()
        gate.wait(timeout=5)

    worker = JobWorker(store, callback, workers=2, capacity=1)

    try:
        assert worker.submit(first)
        assert started[0].wait(timeout=5)

        assert worker.submit(second)
        assert started[1].wait(timeout=5)

        assert worker.submit(third)
        assert not worker.submit(fourth)
    finally:
        gate.set()
        worker.shutdown()

    assert store.get(first).status == "ready"
    assert store.get(second).status == "ready"
    assert store.get(third).status == "ready"