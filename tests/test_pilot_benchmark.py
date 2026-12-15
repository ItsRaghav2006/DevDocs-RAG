"""CI-safe checks for provisional labels and source-span resolution."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pytest

from src.evaluation.corpus import FASTAPI_SPEC, document_id
from src.evaluation.pilot import (
    CATEGORIES,
    DOCUMENTS,
    _evidence,
    validate_pilot_snapshot,
)
from src.evaluation.schemas import BenchmarkDataset

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = ROOT / "benchmarks" / "fastapi_pilot_v0.1.json"
ANNOTATIONS = ROOT / "benchmarks" / "fastapi_pilot_v0.1.annotations.jsonl"


def _snapshot() -> BenchmarkDataset:
    return BenchmarkDataset.model_validate_json(SNAPSHOT.read_text(encoding="utf-8"))


def test_pilot_distribution_split_and_provisional_status() -> None:
    dataset = _snapshot()
    validate_pilot_snapshot(dataset)
    assert len(dataset.queries) == 50
    assert dataset.dataset_version == "0.2.1"
    assert Counter(query.category for query in dataset.queries) == CATEGORIES
    assert Counter(query.split for query in dataset.queries) == {"dev": 30, "test": 20}
    assert dataset.annotation_status == "provisional"
    assert dataset.source_revision == FASTAPI_SPEC.revision


def test_each_query_has_all_seven_judgments_and_answerable_evidence() -> None:
    documents = {document_id(FASTAPI_SPEC, path) for path in DOCUMENTS.values()}
    for query in _snapshot().queries:
        assert {judgment.document_id for judgment in query.relevance_judgments} == documents
        assert set(query.relevant_document_ids) == {
            judgment.document_id for judgment in query.relevance_judgments if judgment.grade > 0
        }
        assert query.answerable == bool(query.evidence_spans)
        assert all(span.required for span in query.evidence_spans)
        if not query.answerable:
            assert query.reference_answers == []
            assert query.scenarios == ["missing_evidence"]


def test_related_questions_remain_in_one_split() -> None:
    grouped = {}
    for query in _snapshot().queries:
        grouped.setdefault(query.topic_group, set()).add(query.split)
    assert len(grouped) == 10
    assert all(len(splits) == 1 for splits in grouped.values())


def test_authored_annotations_match_snapshot_questions() -> None:
    annotation_lines = ANNOTATIONS.read_text(encoding="utf-8").splitlines()
    annotations = [json.loads(line) for line in annotation_lines]
    snapshot = _snapshot()
    assert [item["id"] for item in annotations] == [query.query_id for query in snapshot.queries]
    for item, query in zip(annotations, snapshot.queries, strict=True):
        assert item["question"] == query.question
        assert item["answer"] == (
            query.reference_answers[0] if query.reference_answers else None
        )
        assert len(item["evidence"]) == len(query.evidence_spans)


def test_source_anchor_resolves_to_exact_line_and_rejects_ambiguity() -> None:
    doc_id = document_id(FASTAPI_SPEC, DOCUMENTS["body"])
    source = b"# Intro\nA fact with an answer.\n```python\nprint(1)\n```\n"
    span = _evidence("body", "A fact with an answer.", source, doc_id)
    assert (span.start_line, span.end_line) == (2, 2)
    assert span.source_sha256 is not None
    with pytest.raises(ValueError, match="one source-line match"):
        _evidence("body", "absent", source, doc_id)
    with pytest.raises(ValueError, match="one source-line match"):
        _evidence("body", "```", source, doc_id)
    ranged = _evidence("body", (2, 3), source, doc_id)
    assert (ranged.start_line, ranged.end_line) == (2, 3)
    assert ranged.source_sha256 != span.source_sha256
    with pytest.raises(ValueError, match="line range"):
        _evidence("body", (2, 6), source, doc_id)


def test_alternate_relevant_documents_do_not_become_required_evidence() -> None:
    queries = {query.query_id: query for query in _snapshot().queries}
    for query_id, alias, expected in [
        ("fp002", "body", 3),
        ("fp002", "query", 1),
        ("fp015", "errors", 3),
        ("fp026", "path", 3),
        ("fp026", "body", 1),
        ("fp026", "deps", 1),
        ("fp026", "response", 1),
        ("fp029", "first", 1),
    ]:
        query = queries[query_id]
        doc_id = document_id(FASTAPI_SPEC, DOCUMENTS[alias])
        assert {item.document_id: item.grade for item in query.relevance_judgments}[
            doc_id
        ] == expected
        assert doc_id not in {span.document_id for span in query.evidence_spans}


def test_snapshot_rejects_missing_judgment_and_tampered_span() -> None:
    data = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    data["queries"][0]["relevance_judgments"].pop()
    with pytest.raises(ValueError, match="seven-document judgments"):
        validate_pilot_snapshot(BenchmarkDataset.model_validate(data))
    data = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    data["queries"][0]["evidence_spans"][0]["span_id"] = "wrong"
    with pytest.raises(ValueError, match="locator ID mismatch"):
        validate_pilot_snapshot(BenchmarkDataset.model_validate(data))


def test_legacy_benchmark_schema_remains_readable() -> None:
    fixture = ROOT / "tests" / "fixtures" / "evaluation" / "synthetic_benchmark.json"
    assert BenchmarkDataset.model_validate_json(fixture.read_text(encoding="utf-8"))
