"""Isolated decision persistence, validation, and safe rendering."""

import hashlib
from pathlib import Path

import pytest

from src.evaluation.review import ReviewSession
from src.evaluation.schemas import BenchmarkDataset

SNAPSHOT = Path(__file__).resolve().parents[1] / "benchmarks/fastapi_pilot_v0.1.json"


def session(tmp_path) -> ReviewSession:
    instance = ReviewSession.__new__(ReviewSession)
    raw = SNAPSHOT.read_bytes()
    instance.dataset = BenchmarkDataset.model_validate_json(raw)
    instance.records = tmp_path / "review.json"
    instance.identity = {"dataset_sha256": hashlib.sha256(raw).hexdigest()}
    instance.decisions = {}
    instance.token = "test-token"
    return instance


def test_save_resume_and_replace(tmp_path):
    first = session(tmp_path)
    first.save("fp001", "Revise", "Clarify wording", "Reviewer A")
    resumed = session(tmp_path)
    resumed.load()
    assert resumed.decisions["fp001"]["notes"] == "Clarify wording"
    resumed.save("fp001", "Accept", "Checked source", "Reviewer A")
    first.load()
    assert first.decisions["fp001"]["decision"] == "Accept"
    assert len(first.decisions) == 1
    assert first.decisions["fp001"]["updated_at"]


@pytest.mark.parametrize("query,decision,notes,reviewer", [
    ("missing", "Accept", "", "A"),
    ("fp001", "Approve", "", "A"),
    ("fp001", "Reject", "", "A"),
    ("fp001", "Revise", " ", "A"),
    ("fp001", "Accept", "", ""),
])
def test_invalid_decisions_never_write(tmp_path, query, decision, notes, reviewer):
    instance = session(tmp_path)
    with pytest.raises(ValueError):
        instance.save(query, decision, notes, reviewer)
    assert not instance.records.exists()


def test_resume_rejects_different_snapshot(tmp_path):
    first = session(tmp_path)
    first.save("fp001", "Accept", "", "A")
    resumed = session(tmp_path)
    resumed.identity = {"dataset_sha256": "different"}
    with pytest.raises(ValueError, match="different dataset"):
        resumed.load()


def test_render_escapes_notes_and_evidence_and_keeps_splits_separate(tmp_path):
    instance = session(tmp_path)
    instance.documents = {
        item.document_id: {"source_path": "docs/example.md"}
        for query in instance.dataset.queries for item in query.relevance_judgments
    }
    instance.excerpts = {
        span.span_id: "<script>alert(1)</script>"
        for query in instance.dataset.queries for span in query.evidence_spans
    }
    instance.save("fp001", "Accept", "<img src=x>", "A")
    page = instance.page("dev", 0)
    assert "<script>" not in page
    assert "&lt;script&gt;" in page
    assert "&lt;img src=x&gt;" in page
    assert "1/30" in page
    assert instance.dataset.queries[30].question not in page
    assert page.count("<tr><td>") == 7
