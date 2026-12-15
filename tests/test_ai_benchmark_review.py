"""Ensure AI audit records remain explicitly labeled and bound to reviewed snapshots."""

import hashlib
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REVIEW = ROOT / "benchmarks/reviews/ai-assisted-v0.2.0"


def test_ai_review_covers_every_query_and_document_with_snapshot_provenance():
    records = json.loads((REVIEW / "decisions.json").read_bytes())
    original = (REVIEW / "input-snapshot.json").read_bytes()
    current = (ROOT / "benchmarks/fastapi_pilot_v0.1.json").read_bytes()
    snapshot = json.loads(current)
    assert records["review_type"] == "ai_assisted"
    assert records["human_validated"] is False
    assert records["input_dataset_sha256"] == hashlib.sha256(original).hexdigest()
    assert records["output_dataset_sha256"] == hashlib.sha256(current).hexdigest()
    assert records["output_dataset_version"] == snapshot["dataset_version"]
    by_id = {entry["query_id"]: entry for entry in records["decisions"]}
    assert len(by_id) == len(snapshot["queries"]) == 50
    assert Counter(item["decision"] for item in by_id.values()) == {"Accept": 43, "Revise": 7}
    for query in snapshot["queries"]:
        entry = by_id[query["query_id"]]
        assert entry["justification"]
        assert entry["split"] == query["split"]
        assert entry["final_question"] == query["question"]
        grades = entry["document_judgment_review"]
        assert len(grades) == 7
        assert {item["document_id"]: item["final_grade"] for item in grades} == {
            item["document_id"]: item["grade"] for item in query["relevance_judgments"]
        }
        assert all(item["rationale"] for item in grades)
        assert {item["span_id"] for item in entry["evidence_review"]} == {
            item["span_id"] for item in query["evidence_spans"]
        }
