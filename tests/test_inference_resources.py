"""Bounded cache, timeout/backpressure and reproducible configuration fixtures."""
from threading import Event
from types import SimpleNamespace

import numpy as np
import pytest

from src.retrieval.embeddings import EmbeddingService
from src.retrieval.hybrid_search import HybridSearcher
from src.retrieval.reranker import CrossEncoderReranker
from src.retrieval.resources import (
    InferenceBusy,
    InferenceConfig,
    InferenceRuntime,
    InferenceTimeout,
)
from src.retrieval.tracing import RetrievalTrace


class Encoder:
    max_seq_length = 512

    def __init__(self, revision="r1"):
        self.revision = revision
        self.calls = []

    def __getitem__(self, key):
        return SimpleNamespace(auto_model=SimpleNamespace(
            config=SimpleNamespace(_commit_hash=self.revision)))

    def encode(self, texts, **settings):
        self.calls.append((texts, settings))
        return np.array([[len(text), 1] for text in texts], dtype=np.float32)


def runtime(**settings):
    return InferenceRuntime(InferenceConfig(**settings))


def test_query_cache_version_invalidation_copy_and_batched_deduplication():
    model, resources = Encoder(), runtime(embedding_batch_size=7)
    service = EmbeddingService(model=model, resources=resources)
    first = service.embed_queries(["a", "b", "a"])
    assert len(model.calls) == 1 and len(model.calls[0][0]) == 2
    assert model.calls[0][1]["batch_size"] == 7
    first[0] = 0
    assert np.linalg.norm(service.embed_query("a")) == pytest.approx(1)
    assert len(model.calls) == 1
    model.revision = "r2"
    service.embed_query("a")
    assert len(model.calls) == 2
    assert resources.snapshot()["consumption"]["cache_hits"] == 1


def test_unknown_revision_bypasses_cache_and_budgets_evict():
    resources = runtime(cache_capacity=2, cache_max_bytes=144)
    model = Encoder(None)
    service = EmbeddingService(model=model, resources=resources)
    service.embed_query("a")
    service.embed_query("a")
    assert len(model.calls) == 2
    assert resources.snapshot()["consumption"]["cache_entries"] == 0
    model.revision = "r1"
    service.embed_queries(["a", "b", "c"])
    counters = resources.snapshot()["consumption"]
    assert counters["cache_entries"] == 2 and counters["cache_bytes"] <= 144
    assert counters["evictions"] == 1


def test_timeout_keeps_capacity_until_worker_finishes():
    started, release, done = Event(), Event(), Event()
    resources = runtime(timeout_seconds=.05)

    def blocked():
        started.set()
        try:
            release.wait(3)
        finally:
            done.set()

    try:
        with pytest.raises(InferenceTimeout):
            resources.run(blocked)
        assert started.is_set() and not done.is_set()
        with pytest.raises(InferenceBusy):
            resources.run(lambda: 1)
        assert resources.snapshot()["consumption"]["active"] == 1
    finally:
        release.set()
        assert done.wait(2)


def test_global_worker_cap_across_runtime_instances():
    release = Event()
    completed = [Event() for _ in range(4)]
    runtimes = [runtime(timeout_seconds=.03) for _ in range(5)]

    def blocked(index):
        try:
            release.wait(3)
        finally:
            completed[index].set()

    try:
        for i in range(4):
            with pytest.raises(InferenceTimeout):
                runtimes[i].run(lambda index=i: blocked(index))
        with pytest.raises(InferenceBusy):
            runtimes[-1].run(lambda: 1)
    finally:
        release.set()
        assert all(event.wait(2) for event in completed)


def test_reranking_batch_config_and_trace_preserve_ranking():
    resources = runtime(rerank_batch_size=3)
    calls = []

    def predict(pairs, **settings):
        calls.append(settings)
        return np.arange(len(pairs), dtype=float)

    reranker = CrossEncoderReranker(model=SimpleNamespace(predict=predict), resources=resources)
    embedder = EmbeddingService(model=Encoder(), resources=resources)
    rows = [{"chunk_id": str(i), "doc_id": "d", "text": "body", "score": float(2-i)}
            for i in range(2)]

    def search(q, k):
        embedder.embed_query(q)
        return rows[:k]

    dense = SimpleNamespace(search=search, embedder=embedder)
    sparse = SimpleNamespace(search=lambda q, k: rows[:k])
    searcher = HybridSearcher(dense, sparse, reranker)
    trace = RetrievalTrace()
    assert searcher.search("q", trace=trace).results == searcher.search("q").results
    assert calls == [{"batch_size": 3}, {"batch_size": 3}]
    assert trace.schema_version == "1.4" and trace.inference_resources
    assert RetrievalTrace.model_validate_json(trace.model_dump_json()) == trace


@pytest.mark.parametrize("settings", [{"max_concurrency": 0}, {"cpu_threads": 0},
                                     {"embedding_batch_size": 0}, {"cache_capacity": -1}])
def test_invalid_configuration(settings):
    with pytest.raises(ValueError):
        InferenceConfig(**settings)


def test_backend_failure_releases_slots():
    resources = runtime()
    def fail():
        raise ValueError("fixture")
    with pytest.raises(ValueError):
        resources.run(fail)
    assert resources.run(lambda: 2) == 2



def test_process_thread_policy_conflict(monkeypatch):
    import sys

    import src.retrieval.resources as module

    settings = []
    monkeypatch.setattr(module, "_CPU_THREADS", None)
    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace(
        set_num_threads=lambda count: settings.append(count)
    ))
    InferenceRuntime(InferenceConfig(cpu_threads=2))
    assert settings == [2]
    with pytest.raises(ValueError, match="thread policy"):
        InferenceRuntime(InferenceConfig(cpu_threads=4))


def test_explicit_revision_mismatch_and_byte_limit():
    from src.retrieval.embeddings import EmbeddingError

    resources = runtime(cache_max_bytes=0)
    model = Encoder("r1")
    service = EmbeddingService(model=model, resources=resources, model_revision="r1")
    service.embed_query("a")
    assert resources.snapshot()["consumption"]["cache_entries"] == 0
    model.revision = "r2"
    with pytest.raises(EmbeddingError, match="revision"):
        service.embed_query("a")
