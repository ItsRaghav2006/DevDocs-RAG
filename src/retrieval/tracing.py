"""Optional versioned observations of actual retrieval stages."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_serializer


class TraceModel(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class TraceCandidate(TraceModel):
    chunk_id: str = Field(min_length=1)
    document_id: str | None = None
    rank: int = Field(ge=1)
    score: float
    metadata: dict[str, Any] = Field(default_factory=dict)
    rrf_contributions: dict[str, float] = Field(default_factory=dict)
    previous_rank: int | None = Field(default=None, ge=1)
    rank_change: int | None = None


class TraceStage(TraceModel):
    name: str
    latency_ms: float = Field(ge=0)
    candidate_count: int = Field(ge=0)
    candidates: list[TraceCandidate]


class CandidateRejection(TraceModel):
    chunk_id: str
    stage: str
    reason: Literal["rerank_limit", "top_k"]


class ContextDecision(TraceModel):
    chunk_id: str
    action: Literal["selected", "rejected", "expanded"]
    reason: str
    selected_id: str | None = None


class ContextSelection(TraceModel):
    schema_version: Literal["1.0"] = "1.0"
    token_budget: int = Field(gt=0)
    token_count: int = Field(ge=0)
    configuration: dict[str, Any] = Field(default_factory=dict)
    decisions: list[ContextDecision]
    signals: dict[str, float | int | bool | str | None]


class RoutingDecision(TraceModel):
    action: str
    reason: str
    stage: str | None = None


class RoutingResources(TraceModel):
    stage_calls: int = Field(ge=0)
    candidate_count: int = Field(ge=0)
    reranked_count: int = Field(ge=0)
    wall_ms: float = Field(ge=0)
    cpu_ms: float = Field(ge=0)
    inference_wall_ms: float | None = Field(default=None, ge=0)
    inference_cpu_ms: float | None = Field(default=None, ge=0)
    active_inference_at_return: int | None = Field(default=None, ge=0)
    deadline_overrun_ms: float | None = Field(default=None, ge=0)


class AdaptiveRouting(TraceModel):
    schema_version: Literal["1.0"] = "1.0"
    labels: list[str]
    configuration: dict[str, Any]
    signals: dict[str, Any]
    decisions: list[RoutingDecision]
    resources: RoutingResources


class RecoveryAttempt(TraceModel):
    reformulation: Literal["original", "clause", "identifiers", "keywords"]
    query_fingerprint: str
    strategy: Literal["bm25", "dense"]
    outcome: Literal["accepted", "rejected", "failed"]
    reason: str
    requested_candidates: int = Field(ge=1)
    returned_candidates: int = Field(ge=0)
    latency_ms: float = Field(ge=0)


class RecoveryTrace(TraceModel):
    schema_version: Literal["1.0"] = "1.0"
    initial_failures: list[str]
    initial_lexical_coverage: float | None = Field(default=None, ge=0, le=1)
    final_lexical_coverage: float | None = Field(default=None, ge=0, le=1)
    unresolved_reasons: list[str]
    attempts: list[RecoveryAttempt]
    stop_reason: str


class CandidateLength(TraceModel):
    chunk_id: str
    pair_tokens: int | None = Field(default=None, ge=0)
    model_limit: int | None = Field(default=None, ge=1)
    would_truncate: bool | None = None


class SelectiveRerankingTrace(TraceModel):
    schema_version: Literal["1.0"] = "1.0"
    outcome: Literal["bypass", "accepted", "fallback"]
    reason: str
    candidate_budget: int = Field(ge=0)
    attempted: bool = False
    latency_ms: float = Field(default=0, ge=0)
    signals: dict[str, Any] = Field(default_factory=dict)
    lengths: list[CandidateLength] = Field(default_factory=list)


class RetrievalTrace(TraceModel):
    schema_version: Literal["1.0", "1.1", "1.2", "1.3", "1.4", "1.5", "1.6"] = "1.0"
    configuration: dict[str, Any] = Field(default_factory=dict)
    stages: list[TraceStage] = Field(default_factory=list)
    rejections: list[CandidateRejection] = Field(default_factory=list)
    context_selection: ContextSelection | None = None
    routing: AdaptiveRouting | None = None
    recovery: RecoveryTrace | None = None
    inference_resources: dict[str, Any] | None = None
    selective_reranking: SelectiveRerankingTrace | None = None

    @model_serializer(mode="wrap")
    def serialize_trace(self, handler):
        result = handler(self)
        if self.context_selection is None:
            result.pop("context_selection", None)
        if self.routing is None:
            result.pop("routing", None)
        if self.recovery is None:
            result.pop("recovery", None)
        if self.inference_resources is None:
            result.pop("inference_resources", None)
        if self.selective_reranking is None:
            result.pop("selective_reranking", None)
        return result

    def record(self, name: str, rows: list[dict], latency_ms: float,
               previous: list[dict] | None = None,
               rankings: dict[str, list[dict]] | None = None, rrf_k: int = 60) -> None:
        previous_ranks = {row["chunk_id"]: i for i, row in enumerate(previous or [], 1)}
        contributions: dict[str, dict[str, float]] = {}
        for source, ranking in (rankings or {}).items():
            for rank, row in enumerate(ranking, 1):
                values = contributions.setdefault(row["chunk_id"], {})
                values[source] = values.get(source, 0) + 1 / (rrf_k + rank)
        candidates = []
        for rank, row in enumerate(rows, 1):
            old = previous_ranks.get(row["chunk_id"])
            candidates.append(TraceCandidate(
                chunk_id=row["chunk_id"], document_id=row.get("doc_id"), rank=rank,
                score=float(row["score"]), previous_rank=old,
                rank_change=old-rank if old is not None else None,
                metadata={key: value for key, value in row.items()
                          if key not in {"text", "score", "chunk_id", "doc_id"}},
                rrf_contributions=contributions.get(row["chunk_id"], {}),
            ))
        self.stages.append(TraceStage(name=name, latency_ms=latency_ms,
                                      candidate_count=len(rows), candidates=candidates))

    def reject(self, rows: list[dict], stage: str,
               reason: Literal["rerank_limit", "top_k"]) -> None:
        self.rejections.extend(CandidateRejection(chunk_id=row["chunk_id"],
                                                 stage=stage, reason=reason) for row in rows)
