"""Optional versioned observations of actual retrieval stages."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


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


class RetrievalTrace(TraceModel):
    schema_version: Literal["1.0"] = "1.0"
    configuration: dict[str, Any] = Field(default_factory=dict)
    stages: list[TraceStage] = Field(default_factory=list)
    rejections: list[CandidateRejection] = Field(default_factory=list)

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
