"""Read-only projection boundary and real artifact field adapters."""
import json
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from scripts.prepare_evaluation_lab import strategy, trace_sample
from src.api.evaluation_lab import MAX_BYTES, LabReport, router


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setenv("DEVDOCS_LAB_DIR", str(tmp_path))
    app = FastAPI()
    app.include_router(router)
    return TestClient(app), tmp_path


def report():
    return LabReport(id="test-run", benchmark="fixture", split="synthetic",
                     classification="synthetic-smoke", protocol="fixture-v1", queries=1,
                     strategies=[{"name": "hybrid", "quality": {"recall@10": 1},
                                  "costs": {"cpu_total_s": None}}])


def test_catalog_detail_and_validated_download(api):
    client, folder = api
    (folder / "test-run.json").write_text(report().model_dump_json(), encoding="utf-8")
    assert client.get("/evaluation/experiments").json()["experiments"][0]["id"] == "test-run"
    response = client.get("/evaluation/experiments/test-run?download=true")
    assert response.status_code == 200
    assert response.headers["content-disposition"] == 'attachment; filename="test-run.json"'
    assert response.json()["strategies"][0]["costs"]["cpu_total_s"] is None
    assert client.post("/evaluation/experiments/test-run").status_code == 405
    assert "execution-verification" in client.get("/evaluation/capabilities").json()["offline_only"]


def test_invalid_unknown_and_oversize_reports_are_not_served(api):
    client, folder = api
    invalid = {**report().model_dump(), "index_path": "C:/private/file"}
    (folder / "test-run.json").write_text(json.dumps(invalid), encoding="utf-8")
    (folder / "oversize.json").write_bytes(b"x"*(MAX_BYTES+1))
    assert client.get("/evaluation/experiments").json() == {"experiments": [], "unavailable": 2}
    for name in ("test-run", "oversize"):
        response = client.get("/evaluation/experiments/"+name)
        assert response.status_code == 422 and "private" not in response.text
    for name in ("missing", "..%2Fprivate", "C%3Asecret", "foo%5Csecret"):
        assert client.get("/evaluation/experiments/"+name).status_code == 404


def test_symlinked_artifact_is_not_read(api):
    client, folder = api
    (folder / "original.not-json").write_text(report().model_dump_json(), encoding="utf-8")
    try:
        (folder / "test-run.json").symlink_to(folder / "original.not-json")
    except OSError:
        pytest.skip("Sandbox does not permit symlink creation on this host")
    assert client.get("/evaluation/experiments/test-run").status_code == 404


def test_projection_carries_reported_numbers_and_excludes_source_content():
    raw = {"response_p95_ms": 42, "settled_p95_ms": 90, "cpu_ms": 500}
    row = strategy("adaptive", raw, {"ndcg@10": {"mean": .75}}, {"q1": {"ndcg@10": .5}})
    assert row["quality"] == {"ndcg@10": .75}
    assert row["costs"]["settled_p95_ms"] == 90 and row["costs"]["cpu_total_s"] == .5
    trace = trace_sample("adaptive", "q1", {"stages": [{
        "name": "dense", "candidate_count": 1, "latency_ms": 1,
        "candidates": [{"chunk_id": "local-file", "rank": 1, "score": 1,
                        "metadata": {"path": "private-folder"}, "text": "private-content"}],
    }], "routing": {"decisions": [{"action": "fallback", "reason": "C:/private-folder"}]}})
    assert "private" not in json.dumps(trace)
    assert len(trace["stages"][0]["candidates"][0]["id"]) == 64


def test_bundled_preview_passes_the_api_contract_without_local_artifacts(monkeypatch):
    root = Path(__file__).resolve().parents[1] / "benchmarks" / "lab-preview"
    monkeypatch.setenv("DEVDOCS_LAB_DIR", str(root))
    app = FastAPI()
    app.include_router(router)
    client = TestClient(app)
    catalog = client.get("/evaluation/experiments").json()
    assert [report["id"] for report in catalog["experiments"]] == [
        "phase4e", "phase4f", "scifact", "stackoverflowqa", "verified-qa-smoke",
    ]
    for entry in catalog["experiments"]:
        export = client.get(f"/evaluation/experiments/{entry['id']}?download=true")
        assert export.status_code == 200 and "attachment" in export.headers["content-disposition"]
        data = export.json()
        assert data["id"] == entry["id"]
        assert data["traces"] == [] and all(row["queries"] == {} for row in data["strategies"])
    response = client.get("/evaluation/experiments/phase4e")
    assert response.status_code == 200
    data = response.json()
    assert data["classification"] == "preliminary" and data["split"] == "dev"
    assert len(data["strategies"]) == 7
    assert data["traces"] == [] and all(row["queries"] == {} for row in data["strategies"])
