"""Versioned, JSON-serializable contracts for offline RAG experiments."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.retrieval.context import ContextResult
from src.retrieval.tracing import RetrievalTrace


class EvaluationModel(BaseModel):
    """Reject unknown fields so misspelled benchmark labels cannot be ignored."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class EvidenceSpan(EvaluationModel):
    """A human-labeled supporting passage with an optional stable locator."""

    span_id: str = Field(min_length=1)
    document_id: str = Field(min_length=1)
    start_char: int | None = Field(default=None, ge=0)
    end_char: int | None = Field(default=None, gt=0)
    start_line: int | None = Field(default=None, ge=1)
    end_line: int | None = Field(default=None, ge=1)
    source_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    page_number: int | None = Field(default=None, ge=1)
    heading_path: list[str] = Field(default_factory=list)
    quoted_text: str | None = None
    required: bool = True

    @model_validator(mode="after")
    def validate_offsets(self) -> EvidenceSpan:
        if (self.start_char is None) != (self.end_char is None):
            raise ValueError("start_char and end_char must be supplied together")
        if self.start_char is not None and self.end_char <= self.start_char:
            raise ValueError("end_char must be greater than start_char")
        if (self.start_line is None) != (self.end_line is None):
            raise ValueError("start_line and end_line must be supplied together")
        if self.start_line is not None and self.end_line < self.start_line:
            raise ValueError("end_line must be greater than or equal to start_line")
        if self.source_sha256 is not None and self.start_line is None:
            raise ValueError("source_sha256 requires source lines")
        if self.quoted_text is not None and not self.quoted_text.strip():
            raise ValueError("quoted_text must not be blank")
        if not (
            self.start_char is not None
            or self.start_line is not None
            or self.page_number is not None
            or self.heading_path
            or self.quoted_text
        ):
            raise ValueError("evidence spans need an offset, page, heading, or quote")
        return self


class RelevanceJudgment(EvaluationModel):
    """Document-level relevance; zero means judged nonrelevant."""

    document_id: str = Field(min_length=1)
    grade: int = Field(ge=0, le=3)


class BenchmarkQuery(EvaluationModel):
    query_id: str = Field(min_length=1, pattern=r"^[a-zA-Z0-9][a-zA-Z0-9._-]*$")
    category: str = Field(min_length=1)
    topic_group: str | None = None
    split: Literal["dev", "test"]
    question: str = Field(min_length=1)
    answerable: bool
    reference_answers: list[str] = Field(default_factory=list)
    relevant_document_ids: list[str] = Field(default_factory=list)
    evidence_spans: list[EvidenceSpan] = Field(default_factory=list)
    relevance_judgments: list[RelevanceJudgment] = Field(default_factory=list)
    documentation_version: str | None = None
    source_revision: str | None = None
    expected_code_behavior: str | None = None
    test_case_refs: list[str] = Field(default_factory=list)
    scenarios: list[Literal["outdated", "contradictory", "missing_evidence"]] = Field(
        default_factory=list
    )

    @model_validator(mode="after")
    def validate_labels(self) -> BenchmarkQuery:
        documents = self.relevant_document_ids
        judgments = self.relevance_judgments
        spans = self.evidence_spans
        if len(documents) != len(set(documents)):
            raise ValueError("relevant document IDs must be unique")
        if len(judgments) != len({item.document_id for item in judgments}):
            raise ValueError("each document may have only one relevance judgment")
        if len(spans) != len({item.span_id for item in spans}):
            raise ValueError("evidence span IDs must be unique within a query")
        positive = {item.document_id for item in judgments if item.grade > 0}
        if positive != set(documents):
            raise ValueError("positive judgments must match relevant_document_ids")
        if any(span.document_id not in positive for span in spans):
            raise ValueError("evidence spans must belong to relevant documents")
        return self


class BenchmarkDataset(EvaluationModel):
    schema_version: Literal["1.0"] = "1.0"
    dataset_id: str = Field(min_length=1)
    dataset_version: str = Field(min_length=1)
    documentation_version: str = Field(min_length=1)
    source_revision: str = Field(min_length=1)
    annotation_status: Literal["provisional", "human_reviewed"] | None = None
    queries: list[BenchmarkQuery] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_queries(self) -> BenchmarkDataset:
        if len(self.queries) != len({query.query_id for query in self.queries}):
            raise ValueError("query IDs must be unique within a dataset")
        return self


class ChunkingSettings(EvaluationModel):
    chunk_size: int = Field(gt=0)
    chunk_overlap: int = Field(ge=0)
    token_counter: str = Field(min_length=1)
    strategy: Literal["fixed", "structure"] = "fixed"
    schema_version: str = "1.0"

    @model_validator(mode="after")
    def validate_overlap(self) -> ChunkingSettings:
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("chunk_overlap must be smaller than chunk_size")
        return self


class RetrievalSettings(EvaluationModel):
    """Known strategies are conventions; names remain extensible for later phases."""

    strategy: str = Field(min_length=1)
    top_k: int = Field(gt=0)
    candidate_limit: int | None = Field(default=None, gt=0)
    rerank_limit: int | None = Field(default=None, gt=0)
    rrf_k: int | None = Field(default=None, gt=0)
    parameters: dict[str, str | int | float | bool] = Field(default_factory=dict)


class ExperimentConfig(EvaluationModel):
    schema_version: Literal["1.0"] = "1.0"
    git_revision: str = Field(min_length=1)
    dataset_id: str = Field(min_length=1)
    dataset_version: str = Field(min_length=1)
    corpus_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    index_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    documentation_version: str = Field(min_length=1)
    source_revision: str = Field(min_length=1)
    model_identities: dict[str, str]
    model_configurations: dict[str, dict[str, str | int | float | bool]] = Field(
        default_factory=dict
    )
    chunking: ChunkingSettings
    retrieval: RetrievalSettings


class RankedResult(EvaluationModel):
    """An observed chunk; evidence IDs are matched gold spans, not model claims."""

    rank: int = Field(ge=1)
    chunk_id: str = Field(min_length=1)
    document_id: str = Field(min_length=1)
    score: float | None = None
    evidence_span_ids: list[str] = Field(default_factory=list)
    stage_scores: dict[str, float] = Field(default_factory=dict)


class QueryResult(EvaluationModel):
    query_id: str = Field(min_length=1)
    ranked_results: list[RankedResult] = Field(default_factory=list)
    timings_ms: dict[str, float] = Field(default_factory=dict)
    cpu_time_ms: float | None = Field(default=None, ge=0)
    peak_memory_mb: float | None = Field(default=None, ge=0)
    context_token_count: int | None = Field(default=None, ge=0)
    metrics: dict[str, float | None] = Field(default_factory=dict)
    failure: str | None = None
    trace: RetrievalTrace | None = None
    context: ContextResult | None = None

    @model_validator(mode="after")
    def validate_ranks(self) -> QueryResult:
        if [hit.rank for hit in self.ranked_results] != list(
            range(1, len(self.ranked_results) + 1)
        ):
            raise ValueError("ranked results must have consecutive ranks starting at one")
        if any(duration < 0 for duration in self.timings_ms.values()):
            raise ValueError("stage timings must be non-negative")
        return self


class AggregateMetric(EvaluationModel):
    mean: float | None
    evaluated_queries: int = Field(ge=0)


class ExperimentFailure(EvaluationModel):
    query_id: str = Field(min_length=1)
    reason: str = Field(min_length=1)


class ExperimentResult(EvaluationModel):
    schema_version: Literal["1.0"] = "1.0"
    run_id: str = Field(min_length=1)
    created_at: datetime
    config: ExperimentConfig
    queries: list[QueryResult]
    aggregate_metrics: dict[str, AggregateMetric] = Field(default_factory=dict)
    failures: list[ExperimentFailure] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_query_ids(self) -> ExperimentResult:
        if len(self.queries) != len({query.query_id for query in self.queries}):
            raise ValueError("query results must have unique IDs")
        return self
