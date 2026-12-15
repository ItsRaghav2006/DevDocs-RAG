"""Hand-checked synthetic cases for offline benchmark schemas and metrics."""

import json
from datetime import UTC, datetime
from math import log2
from pathlib import Path

import pytest
from pydantic import ValidationError

from src.evaluation.metrics import aggregate_query_metrics, evaluate_retrieval
from src.evaluation.schemas import (
    BenchmarkDataset,
    ChunkingSettings,
    ExperimentConfig,
    ExperimentFailure,
    ExperimentResult,
    QueryResult,
    RankedResult,
    RetrievalSettings,
)

FIXTURE = Path(__file__).parent / "fixtures" / "evaluation" / "synthetic_benchmark.json"


def _dataset() -> BenchmarkDataset:
    return BenchmarkDataset.model_validate_json(FIXTURE.read_text(encoding="utf-8"))


def _hit(rank: int, chunk: str, document: str, *spans: str) -> RankedResult:
    return RankedResult(
        rank=rank,
        chunk_id=chunk,
        document_id=document,
        evidence_span_ids=list(spans),
    )


def test_dataset_round_trip_and_optional_research_labels() -> None:
    dataset = _dataset()
    assert dataset.schema_version == "1.0"
    assert [query.split for query in dataset.queries] == ["dev", "test"]
    assert dataset.queries[0].test_case_refs == ["tests/dependencies.py::test_callable"]
    assert dataset.queries[1].scenarios == ["missing_evidence"]
    assert BenchmarkDataset.model_validate_json(dataset.model_dump_json()) == dataset


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda data: data["queries"].append(data["queries"][0].copy()), "query IDs"),
        (
            lambda data: data["queries"][0]["relevant_document_ids"].append("doc-a"),
            "relevant document IDs",
        ),
        (
            lambda data: data["queries"][0]["relevance_judgments"][0].update(grade=0),
            "positive judgments",
        ),
        (
            lambda data: data["queries"][0]["evidence_spans"][1].update(span_id="span-a1"),
            "evidence span IDs",
        ),
        (
            lambda data: data["queries"][0]["evidence_spans"][0].update(end_char=0),
            "end_char",
        ),
        (
            lambda data: data["queries"][0]["evidence_spans"][0].update(document_id="doc-x"),
            "evidence spans",
        ),
        (
            lambda data: data["queries"][0]["evidence_spans"][0].update(
                start_char=None, end_char=None, heading_path=[], quoted_text=None
            ),
            "evidence spans need",
        ),
        (lambda data: data.update(schema_version="2.0"), "schema_version"),
        (lambda data: data.update(unexpected="ignored?"), "extra_forbidden"),
    ],
)
def test_dataset_rejects_invalid_labels(change, message: str) -> None:
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    change(data)
    with pytest.raises(ValidationError, match=message):
        BenchmarkDataset.model_validate(data)


def test_hand_calculated_document_metrics_and_required_evidence() -> None:
    query = _dataset().queries[0]
    hits = [
        _hit(1, "a-1", "doc-a", "span-a1"),
        _hit(2, "c-1", "doc-c"),
        _hit(3, "a-2", "doc-a", "span-a2"),
        _hit(4, "b-1", "doc-b", "span-b1"),
    ]
    metrics = evaluate_retrieval(query, hits, [1, 2, 3])
    assert metrics["precision@1"] == 1.0
    assert metrics["precision@2"] == 0.5
    assert metrics["precision@3"] == pytest.approx(2 / 3)
    assert metrics["recall@1"] == 0.5
    assert metrics["recall@3"] == 1.0
    assert metrics["hit_rate@2"] == 1.0
    assert metrics["mrr@3"] == 1.0
    ideal = 7 + 1 / log2(3)
    assert metrics["ndcg@2"] == pytest.approx(7 / ideal)
    assert metrics["ndcg@3"] == pytest.approx((7 + 1 / log2(4)) / ideal)
    assert metrics["all_required_evidence@1"] == 0.0
    assert metrics["all_required_evidence@2"] == 0.0
    assert metrics["all_required_evidence@3"] == 1.0


def test_late_first_hit_duplicate_chunks_and_unjudged_documents() -> None:
    query = _dataset().queries[0]
    hits = [
        _hit(1, "unknown", "doc-x"),
        _hit(2, "a-1", "doc-a", "span-a1"),
        _hit(3, "a-1", "doc-a", "span-a1"),
        _hit(4, "a-2", "doc-a", "span-a2"),
    ]
    metrics = evaluate_retrieval(query, hits, [2, 3])
    assert metrics["precision@2"] == 0.5
    assert metrics["precision@3"] == pytest.approx(1 / 3)
    assert metrics["recall@3"] == 0.5
    assert metrics["mrr@3"] == 0.5
    assert metrics["hit_rate@2"] == 1.0
    assert metrics["all_required_evidence@2"] == 0.0
    assert metrics["all_required_evidence@3"] == 1.0


def test_no_positive_judgments_are_undefined_not_false_success() -> None:
    query = _dataset().queries[1]
    metrics = evaluate_retrieval(query, [_hit(1, "c-1", "doc-c")], [1])
    assert all(value is None for value in metrics.values())
    aggregated = aggregate_query_metrics([metrics])
    assert all(item.mean is None and item.evaluated_queries == 0 for item in aggregated.values())


def test_unanswerable_query_can_still_have_relevant_but_insufficient_documents() -> None:
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))["queries"][0]
    data["answerable"] = False
    data["scenarios"] = ["outdated", "contradictory"]
    query = BenchmarkDataset.model_validate(
        {
            "dataset_id": "scenario-fixture",
            "dataset_version": "0.1",
            "documentation_version": "docs-v1",
            "source_revision": "fixture-revision",
            "queries": [data],
        }
    ).queries[0]
    assert query.scenarios == ["outdated", "contradictory"]
    assert evaluate_retrieval(query, [_hit(1, "a", "doc-a")], [1])["recall@1"] == 0.5


def test_empty_results_and_aggregation_denominators() -> None:
    query = _dataset().queries[0]
    empty = evaluate_retrieval(query, [], [2])
    assert empty["precision@2"] == 0.0
    assert empty["recall@2"] == 0.0
    assert empty["hit_rate@2"] == 0.0
    assert empty["mrr@2"] == 0.0
    assert empty["ndcg@2"] == 0.0
    assert empty["all_required_evidence@2"] == 0.0
    success = evaluate_retrieval(query, [_hit(1, "a", "doc-a", "span-a1", "span-a2")], [2])
    undefined = evaluate_retrieval(_dataset().queries[1], [], [2])
    aggregated = aggregate_query_metrics([empty, success, undefined])
    assert aggregated["hit_rate@2"].mean == 0.5
    assert aggregated["hit_rate@2"].evaluated_queries == 2
    assert aggregated["all_required_evidence@2"].mean == 0.5
    assert aggregated["all_required_evidence@2"].evaluated_queries == 2


@pytest.mark.parametrize("k_values", [[], [0], [-1], [1, 1]])
def test_invalid_cutoffs_are_rejected(k_values: list[int]) -> None:
    with pytest.raises(ValueError, match="k_values"):
        evaluate_retrieval(_dataset().queries[0], [], k_values)


def test_nonconsecutive_ranks_are_rejected() -> None:
    with pytest.raises(ValueError, match="consecutive ranks"):
        evaluate_retrieval(_dataset().queries[0], [_hit(2, "a", "doc-a")], [1])


def test_experiment_result_round_trip_and_validation() -> None:
    config = ExperimentConfig(
        git_revision="711f880",
        dataset_id="synthetic-devdocs",
        dataset_version="0.1",
        corpus_sha256="a" * 64,
        index_sha256="b" * 64,
        documentation_version="docs-v1",
        source_revision="fixture-revision",
        model_identities={"embedding": "BAAI/bge-small-en-v1.5", "reranker": "MiniLM"},
        model_configurations={"embedding": {"batch_size": 32, "normalize": True}},
        chunking=ChunkingSettings(chunk_size=400, chunk_overlap=50, token_counter="whitespace"),
        retrieval=RetrievalSettings(strategy="reranked_hybrid", top_k=5, rrf_k=60),
    )
    hits = [_hit(1, "a-1", "doc-a", "span-a1")]
    metrics = evaluate_retrieval(_dataset().queries[0], hits, [1])
    result = ExperimentResult(
        run_id="fixture-run",
        created_at=datetime(2026, 1, 1, tzinfo=UTC),
        config=config,
        queries=[
            QueryResult(
                query_id="q-dependencies",
                ranked_results=hits,
                timings_ms={"vector": 1.25, "total": 2.5},
                cpu_time_ms=2.0,
                peak_memory_mb=64.0,
                context_token_count=30,
                metrics=metrics,
            )
        ],
        aggregate_metrics=aggregate_query_metrics([metrics]),
        failures=[ExperimentFailure(query_id="q-missing", reason="fixture-only failure")],
    )
    assert ExperimentResult.model_validate_json(result.model_dump_json()) == result
    assert result.aggregate_metrics["precision@1"].evaluated_queries == 1

    with pytest.raises(ValidationError, match="chunk_overlap"):
        ChunkingSettings(chunk_size=50, chunk_overlap=50, token_counter="whitespace")
    with pytest.raises(ValidationError, match="consecutive ranks"):
        QueryResult(query_id="x", ranked_results=[_hit(2, "x", "doc-a")])
    with pytest.raises(ValidationError, match="corpus_sha256"):
        ExperimentConfig.model_validate({**config.model_dump(), "corpus_sha256": "not-a-hash"})
    with pytest.raises(ValidationError, match="stage timings"):
        QueryResult(query_id="x", timings_ms={"total": -1.0})
