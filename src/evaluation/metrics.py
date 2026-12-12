"""Deterministic document-ranking and required-evidence metrics."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from math import log2

from src.evaluation.schemas import AggregateMetric, BenchmarkQuery, RankedResult


def _unique_hits(hits: Sequence[RankedResult], key: str) -> list[RankedResult]:
    seen: set[str] = set()
    unique: list[RankedResult] = []
    for hit in hits:
        identifier = hit.document_id if key == "document" else hit.chunk_id
        if identifier not in seen:
            seen.add(identifier)
            unique.append(hit)
    return unique


def _dcg(grades: Sequence[int]) -> float:
    return sum((2**grade - 1) / log2(rank + 1) for rank, grade in enumerate(grades, 1))


def evaluate_retrieval(
    query: BenchmarkQuery,
    ranked_hits: Sequence[RankedResult],
    k_values: Sequence[int],
) -> dict[str, float | None]:
    """Score unique documents and, separately, evidence in unique chunks.

    Unjudged retrieved documents have grade zero. When there are no positive
    judgments, document metrics are undefined rather than zero.
    """
    if not k_values or any(k <= 0 for k in k_values) or len(set(k_values)) != len(k_values):
        raise ValueError("k_values must contain distinct positive integers")
    if [hit.rank for hit in ranked_hits] != list(range(1, len(ranked_hits) + 1)):
        raise ValueError("ranked hits must have consecutive ranks starting at one")

    grades = {item.document_id: item.grade for item in query.relevance_judgments}
    positive = {document_id for document_id, grade in grades.items() if grade > 0}
    required_spans = {span.span_id for span in query.evidence_spans if span.required}
    documents = _unique_hits(ranked_hits, "document")
    chunks = _unique_hits(ranked_hits, "chunk")
    results: dict[str, float | None] = {}

    for k in k_values:
        top_documents = documents[:k]
        observed_grades = [grades.get(hit.document_id, 0) for hit in top_documents]
        if positive:
            relevant_count = sum(grade > 0 for grade in observed_grades)
            first_rank = next(
                (rank for rank, grade in enumerate(observed_grades, 1) if grade > 0),
                None,
            )
            ideal_grades = sorted((grade for grade in grades.values() if grade > 0), reverse=True)
            ideal = _dcg(ideal_grades[:k])
            results[f"precision@{k}"] = relevant_count / k
            results[f"recall@{k}"] = relevant_count / len(positive)
            results[f"hit_rate@{k}"] = float(relevant_count > 0)
            results[f"mrr@{k}"] = 1 / first_rank if first_rank else 0.0
            results[f"ndcg@{k}"] = _dcg(observed_grades) / ideal
        else:
            for name in ("precision", "recall", "hit_rate", "mrr", "ndcg"):
                results[f"{name}@{k}"] = None

        observed_spans = {
            span_id for hit in chunks[:k] for span_id in hit.evidence_span_ids
        }
        results[f"all_required_evidence@{k}"] = (
            float(required_spans <= observed_spans) if required_spans else None
        )

    return results


def aggregate_query_metrics(
    query_metrics: Iterable[dict[str, float | None]],
) -> dict[str, AggregateMetric]:
    """Macro-average each metric over only queries for which it is defined."""
    observations: dict[str, list[float]] = {}
    for metrics in query_metrics:
        for name, value in metrics.items():
            values = observations.setdefault(name, [])
            if value is not None:
                values.append(value)
    return {
        name: AggregateMetric(
            mean=sum(values) / len(values) if values else None,
            evaluated_queries=len(values),
        )
        for name, values in sorted(observations.items())
    }
