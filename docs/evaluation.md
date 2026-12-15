# Offline evaluation contracts (schema version 1.0)

Phase 1A adds schemas and pure retrieval metrics. It does not run a benchmark,
change Search or Ask, download a model, or make claims about retrieval quality.
The synthetic file at `tests/fixtures/evaluation/synthetic_benchmark.json` is a
test fixture, not a benchmark dataset.

## Dataset and provenance

`BenchmarkDataset` contains a dataset ID and version, documentation version,
source revision, and queries with unique IDs. Each query records its `dev` or
held-out `test` split, category, answerability, optional reference answers,
document-level grades from 0 to 3, and optional supporting evidence spans.
Positive graded documents must match `relevant_document_ids`. Span IDs are
unique per query and must belong to a positively judged document.

Evidence spans must carry at least one locator: character offsets in the
**normalized extracted text**, a page number, heading path, or quoted excerpt.
A span marked `required`
is needed for the all-required-evidence metric; optional spans do not affect
that metric. The schema also accommodates per-query documentation versions and
source revisions, expected code behavior, test-case references, and `outdated`,
`contradictory`, or `missing_evidence` scenario tags. These fields are labels
only: Phase 1A does not execute code or judge contradictions.

For a real dataset, pin the upstream documentation commit and preserve the
extraction and chunking configuration. Review answer and evidence labels by
hand. Do not put private uploaded KB content into committed fixtures.

## Metric definitions

`evaluate_retrieval(query, hits, k_values)` expects observed hits in rank order
with consecutive ranks beginning at 1. It returns one value per metric and K:

| Metric | Definition |
| --- | --- |
| `precision@K` | Relevant documents among the first K **unique documents**, divided by K. Missing result slots count as nonrelevant. |
| `recall@K` | Relevant documents in those K positions divided by all positively judged documents. |
| `hit_rate@K` | 1 if any of those K documents is relevant, otherwise 0. |
| `mrr@K` | Reciprocal of the first relevant unique-document rank within K, otherwise 0. |
| `ndcg@K` | DCG divided by ideal DCG, using gain `2^grade - 1` and discount `log2(rank + 1)`. |
| `all_required_evidence@K` | 1 if the union of labeled evidence IDs in the first K **unique chunks** includes every required span, otherwise 0. |

Repeated document IDs are ignored after their first occurrence for the five
document metrics. Repeated chunk IDs are ignored after their first occurrence
for the evidence metric. Separate chunks of one document may supply different
required spans. A retrieved document missing a grade is treated as grade 0;
this closed-world convention can bias results if judgments are incomplete.
An unknown evidence ID cannot satisfy a required span.

When a query has **no positive document judgments**, its five document metrics
are `null`, including for an unanswerable query. When it has **no required
spans**, the evidence metric is `null`. No hits on a query with positive
judgments score 0. An empty K list, duplicate K, zero/negative K, or invalid
rank order is an error. Unanswerable queries with positively judged but
insufficient context can still receive document metrics; answerability is not
silently equated with document relevance.

`aggregate_query_metrics()` macro-averages only defined values and records the
number of evaluated queries for each metric. An aggregate with no eligible
queries has `mean: null` and `evaluated_queries: 0`. It does not calculate an
abstention or generation-quality metric.

## Experiment records

`ExperimentConfig` records the Git revision, dataset identity/version, corpus
SHA-256, optional index-artifact SHA-256, documentation version/revision, model
identities and configurations, chunking, and retrieval strategy/settings.
Suggested strategy names are `bm25`, `dense`, `hybrid_rrf`, and
`reranked_hybrid`; the string remains open for adaptive and version-aware
strategies. Record the digest of a stable manifest or a canonical bundle of
index files, never a directory path as though it were a content hash.

`ExperimentResult` stores a run ID, timestamp, configuration, per-query ranks,
stage timings, optional CPU time, memory and context tokens, per-query metrics,
aggregates, and failures. `RankedResult.stage_scores` can hold later branch
scores without changing the production search response. Scores from BM25,
FAISS, RRF, and a cross-encoder have different meanings; compare ranks or
properly calibrated scores, not raw numbers across stages.

All models reject unknown fields. JSON can be read or written with Pydantic's
`model_validate_json()` and `model_dump_json()`:

```python
from pathlib import Path

from src.evaluation.metrics import aggregate_query_metrics, evaluate_retrieval
from src.evaluation.schemas import BenchmarkDataset, RankedResult

dataset = BenchmarkDataset.model_validate_json(
    Path("tests/fixtures/evaluation/synthetic_benchmark.json").read_text(
        encoding="utf-8"
    )
)
hits = [RankedResult(rank=1, chunk_id="a-1", document_id="doc-a")]
metrics = evaluate_retrieval(dataset.queries[0], hits, [1, 5, 10])
summary = aggregate_query_metrics([metrics])
```

`evidence_span_ids` on a retrieved hit must be assigned by a documented
annotation-to-chunk matching procedure. The production retrievers do not
currently emit those IDs. An offline runner, frozen corpus, real human-reviewed
query set, generation evaluation, and a results dashboard belong to later
phases. Keep held-out labels separate from tuning decisions.

Run the Phase 1A tests with `py -3.11 -m pytest tests/test_evaluation.py -v`
and check style with `py -3.11 -m ruff check .`.
