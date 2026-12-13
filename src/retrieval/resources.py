"""Optional CPU inference policy, bounded execution, cache and process instrumentation."""
from __future__ import annotations

import hashlib
import json
import os
import sys
from collections import OrderedDict
from collections.abc import Callable, Iterator
from concurrent.futures import Future
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from threading import BoundedSemaphore, Lock, Thread
from time import perf_counter, process_time
from typing import Literal, TypeVar

import numpy as np
from pydantic import ConfigDict, Field

from src.retrieval.tracing import TraceModel

T = TypeVar("T")
_GLOBAL_SLOTS = BoundedSemaphore(4)
_CPU_LOCK = Lock()
_CPU_THREADS: int | None = None
_INLINE: ContextVar[bool] = ContextVar("inline_inference", default=False)


@contextmanager
def synchronous_inference() -> Iterator[None]:
    """Cooperative deadlines: finish owned native work before returning a response."""
    token = _INLINE.set(True)
    try:
        yield
    finally:
        _INLINE.reset(token)


class InferenceConfig(TraceModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, frozen=True)
    schema_version: Literal["1.0"] = "1.0"
    cpu_threads: int | None = Field(default=None, ge=1, le=64)
    embedding_batch_size: int = Field(default=32, ge=1, le=512)
    rerank_batch_size: int = Field(default=32, ge=1, le=512)
    max_concurrency: int = Field(default=1, ge=1, le=4)
    timeout_seconds: float = Field(default=30, gt=0, le=600)
    cache_capacity: int = Field(default=128, ge=0, le=4096)
    cache_max_bytes: int = Field(default=4*1024*1024, ge=0, le=64*1024*1024)


class InferenceBusy(RuntimeError):
    pass


class InferenceTimeout(TimeoutError):
    pass


def memory_usage() -> dict:
    current = peak = None
    if sys.platform == "linux":
        import resource

        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024
        try:
            pages = int(Path("/proc/self/statm").read_text().split()[1])
            current = pages * os.sysconf("SC_PAGE_SIZE")
        except (OSError, ValueError, IndexError):
            pass
    return {"process_rss_bytes": current, "process_peak_rss_bytes": peak}


class InferenceRuntime:
    """Share a runtime between services to enforce one aggregate concurrency/cache budget."""

    def __init__(self, config: InferenceConfig):
        global _CPU_THREADS
        if config.cpu_threads is not None:
            import torch

            with _CPU_LOCK:
                if _CPU_THREADS is not None and _CPU_THREADS != config.cpu_threads:
                    raise ValueError("CPU thread policy differs from the process policy")
                torch.set_num_threads(config.cpu_threads)
                _CPU_THREADS = config.cpu_threads
        self.config = config
        self._slots = BoundedSemaphore(config.max_concurrency)
        self._lock = Lock()
        self._cache: OrderedDict[str, np.ndarray] = OrderedDict()
        self._cache_bytes = 0
        self._stats = dict(requests=0, completed=0, busy=0, timeouts=0, active=0,
                           cache_hits=0, cache_misses=0, cache_bypasses=0, evictions=0,
                           inference_wall_ms=0.0, process_cpu_ms=0.0)

    def _increment(self, **values) -> None:
        with self._lock:
            for key, value in values.items():
                self._stats[key] += value

    def run(self, operation: Callable[[], T]) -> T:
        self._increment(requests=1)
        acquired = []
        for semaphore in (_GLOBAL_SLOTS, self._slots):
            if not semaphore.acquire(blocking=False):
                for held in acquired:
                    held.release()
                self._increment(busy=1)
                raise InferenceBusy("inference capacity is occupied")
            acquired.append(semaphore)
        result: Future[T] = Future()
        deadline = perf_counter()+self.config.timeout_seconds
        self._increment(active=1)

        def work():
            started, cpu = perf_counter(), process_time()
            value, failure = None, None
            try:
                if perf_counter() >= deadline:
                    raise InferenceTimeout("inference deadline expired before execution")
                value = operation()
            except BaseException as error:
                failure = error
            finally:
                self._increment(completed=1, active=-1,
                                inference_wall_ms=(perf_counter()-started)*1000,
                                process_cpu_ms=(process_time()-cpu)*1000)
                for held in acquired:
                    held.release()
            if failure is not None:
                result.set_exception(failure)
            else:
                result.set_result(value)

        try:
            if _INLINE.get():
                work()
            else:
                Thread(target=work, daemon=True, name="bounded-inference").start()
        except BaseException:
            self._increment(active=-1)
            for held in acquired:
                held.release()
            raise
        try:
            value = result.result(timeout=max(0, deadline-perf_counter()))
        except TimeoutError as error:
            if result.done() and result.exception() is error:
                raise
            self._increment(timeouts=1)
            raise InferenceTimeout("inference wait exceeded deadline") from error
        if perf_counter() >= deadline:
            self._increment(timeouts=1)
            raise InferenceTimeout("inference completed after deadline")
        return value

    def cache_key(self, identity: dict, query: str) -> str:
        return hashlib.sha256(json.dumps([identity, query], sort_keys=True).encode()).hexdigest()

    def get_query(self, key: str) -> np.ndarray | None:
        with self._lock:
            value = self._cache.get(key)
            if value is None:
                self._stats["cache_misses"] += 1
                return None
            self._cache.move_to_end(key)
            self._stats["cache_hits"] += 1
            return value.copy()

    def put_query(self, key: str, value: np.ndarray) -> None:
        size = value.nbytes + len(key)
        with self._lock:
            if not self.config.cache_capacity or size > self.config.cache_max_bytes:
                return
            old = self._cache.pop(key, None)
            if old is not None:
                self._cache_bytes -= old.nbytes + len(key)
            self._cache[key] = value.copy()
            self._cache_bytes += size
            while (len(self._cache) > self.config.cache_capacity
                   or self._cache_bytes > self.config.cache_max_bytes):
                old_key, old_value = self._cache.popitem(last=False)
                self._cache_bytes -= old_value.nbytes + len(old_key)
                self._stats["evictions"] += 1

    def clear_query_cache(self) -> None:
        with self._lock:
            self._cache.clear()
            self._cache_bytes = 0

    def snapshot(self) -> dict:
        with self._lock:
            stats = {**self._stats, "cache_entries": len(self._cache),
                     "cache_bytes": self._cache_bytes}
        return {"configuration": self.config.model_dump(), "consumption": stats,
                "scope": "shared runtime cumulative; process CPU/RSS include other threads",
                **memory_usage()}


def record_resources(trace, embedder=None, reranker=None) -> None:
    if trace is None:
        return
    reports = {}
    for name, component in (("embedding", embedder), ("reranker", reranker)):
        runtime = getattr(component, "resources", None)
        if runtime is not None:
            reports[name] = runtime.snapshot()
    if reports:
        if trace.schema_version not in {"1.5", "1.6"}:
            trace.schema_version = "1.4"
        trace.inference_resources = reports
