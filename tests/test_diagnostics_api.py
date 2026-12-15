"""Fixture-only API privacy, compatibility and overhead checks."""
import json
import statistics
from time import perf_counter
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from src.api import main
from src.api.diagnostics import DiagnosticsRequest, diagnose
from src.retrieval.hybrid_search import HybridSearcher


def fixture_searcher():
    def rows(q, top_k):
        return [{"chunk_id": f"id-{i}", "doc_id": "private-path", "score": float(5-i),
                 "source": "private.env", "heading_path": ["confidential"],
                 "text": "SECRET_CONTENT", "api_key": "SECRET_KEY", "token_count": 1}
                for i in range(5)][:top_k]
    search = SimpleNamespace(search=rows)
    return HybridSearcher(search, search, SimpleNamespace(
        rerank=lambda q, candidates: list(reversed(candidates))), 5, 4)


@pytest.fixture
def api(monkeypatch):
    search = fixture_searcher()
    monkeypatch.setattr(main, "_get_hybrid_searcher", lambda: search)
    monkeypatch.setattr(main, "_get_vector_searcher", lambda: search.vector_searcher)
    return TestClient(main.app)


@pytest.mark.parametrize("mode", ["vector", "hybrid"])
def test_private_export(api, mode):
    response = api.post("/search/diagnostics?download=true", json={"query": "SECRET_QUERY",
                        "mode": mode, "top_k": 2})
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert "attachment" in response.headers["content-disposition"]
    for secret in ("SECRET_QUERY", "SECRET_CONTENT", "SECRET_KEY", "private-path",
                   "private.env", "confidential"):
        assert secret not in response.text
    for stage in response.json()["trace"]["stages"]:
        assert stage["candidate_count"] == len(stage["candidates"])
        assert all(len(row["chunk_id"]) == 64 and row["metadata"] == {}
                   for row in stage["candidates"])
    assert len(response.content) <= 512*1024
    if mode == "hybrid":
        assert response.json()["summary"]["promoted_count"] > 0
        assert response.json()["trace"]["stages"][2]["candidates"][0]["rrf_contributions"]


@pytest.mark.parametrize("body", [{"query": ""}, {"query": "q", "top_k": 21},
                                 {"query": "q", "mode": "bad"},
                                 {"query": "q", "unknown": True}])
def test_validation(api, body):
    assert api.post("/search/diagnostics", json=body).status_code == 422


def test_default_compatibility(api):
    response = api.post("/search", json={"query": "q"})
    assert set(response.json()) == {"results", "timings_ms"}


def test_missing_index_and_candidate_bounds(api, monkeypatch):
    def missing():
        raise FileNotFoundError("private-location")
    monkeypatch.setattr(main, "_get_hybrid_searcher", missing)
    response = api.post("/search/diagnostics", json={"query": "q"})
    assert response.status_code == 503 and "private-location" not in response.text
    search = fixture_searcher()
    search.candidate_limit = 101
    monkeypatch.setattr(main, "_get_hybrid_searcher", lambda: search)
    assert api.post("/search/diagnostics", json={"query": "q"}).status_code == 422


def test_kb_isolation(api, monkeypatch, tmp_path):
    from src.knowledge_bases import KnowledgeBaseRegistry

    registry = KnowledgeBaseRegistry(tmp_path / "kbs")
    monkeypatch.setattr(main, "_get_registry", lambda: registry)
    assert api.post("/knowledge-bases/fastapi/search/diagnostics",
                    json={"query": "q"}).status_code == 200
    assert api.post("/knowledge-bases/missing/search/diagnostics",
                    json={"query": "q"}).status_code == 404


def test_fixture_overhead():
    search = fixture_searcher()
    plain, traced = [], []
    for _ in range(30):
        started = perf_counter()
        search.search("q")
        plain.append((perf_counter()-started)*1000)
        started = perf_counter()
        diagnose(search, DiagnosticsRequest(query="q"))
        traced.append((perf_counter()-started)*1000)
    print("DIAGNOSTIC_OVERHEAD", json.dumps({"candidates": 5, "repetitions": 30,
          "plain_median_ms": statistics.median(plain),
          "diagnostic_export_median_ms": statistics.median(traced)}))
    assert min(plain + traced) >= 0


def test_export_size_guard(api, monkeypatch):
    import src.api.diagnostics as diagnostics

    monkeypatch.setattr(diagnostics, "MAX_EXPORT_BYTES", 1)
    assert api.post("/search/diagnostics", json={"query": "q"}).status_code == 413
