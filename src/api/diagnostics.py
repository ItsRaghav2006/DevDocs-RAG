"""Bounded request-local diagnostics with no document content or server persistence."""
from __future__ import annotations

import hashlib
from typing import Literal

from fastapi import HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from src.retrieval.hybrid_search import HybridSearcher
from src.retrieval.tracing import RetrievalTrace

MAX_EXPORT_BYTES = 512 * 1024


class DiagnosticsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str = Field(min_length=1, max_length=1000)
    top_k: int = Field(default=5, ge=1, le=20)
    mode: Literal["vector", "hybrid"] = "hybrid"


def fingerprint(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def sanitized(rows: list[dict]) -> list[dict]:
    if len(rows) > 200:
        raise ValueError("diagnostic candidate bound exceeded")
    return [{"chunk_id": fingerprint(row["chunk_id"]),
             "doc_id": fingerprint(row["doc_id"]) if row.get("doc_id") else None,
             "score": row["score"]} for row in rows]


class PublicTrace(RetrievalTrace):
    def record(self, name, rows, latency_ms, previous=None, rankings=None, rrf_k=60):
        if len(self.stages) >= 4:
            raise ValueError("diagnostic stage bound exceeded")
        super().record(name, sanitized(rows), latency_ms,
                       previous=sanitized(previous) if previous is not None else None,
                       rankings={key: sanitized(value) for key, value in (rankings or {}).items()},
                       rrf_k=rrf_k)

    def reject(self, rows, stage, reason):
        if len(self.rejections) + len(rows) > 200:
            raise ValueError("diagnostic rejection bound exceeded")
        super().reject(sanitized(rows), stage, reason)


class TraceSummary(BaseModel):
    stage_counts: dict[str, int]
    timings_ms: dict[str, float]
    rejected_count: int
    promoted_count: int
    demoted_count: int


class DiagnosticsResponse(BaseModel):
    schema_version: Literal["1.0"] = "1.0"
    identifier_format: Literal["sha256"] = "sha256"
    trace: RetrievalTrace
    summary: TraceSummary


def diagnose(searcher, request: DiagnosticsRequest, download: bool = False) -> JSONResponse:
    trace = PublicTrace(configuration={"mode": request.mode, "top_k": request.top_k})
    if request.mode == "hybrid":
        if not (0 < searcher.candidate_limit <= 100 and 0 < searcher.rerank_limit <= 100):
            raise ValueError("diagnostics require candidate and rerank limits at most 100")
        retrieval = searcher.search(request.query, top_k=request.top_k, trace=trace)
        timings = retrieval.timings_ms
    else:
        from time import perf_counter

        started = perf_counter()
        rows = HybridSearcher._metadata(searcher.search(request.query, top_k=request.top_k))
        elapsed = (perf_counter()-started)*1000
        trace.record("dense", rows, elapsed)
        timings = {"total": elapsed}
    ranks = [candidate.rank_change for stage in trace.stages if stage.name == "cross_encoder"
             for candidate in stage.candidates if candidate.rank_change is not None]
    payload = DiagnosticsResponse(trace=trace, summary=TraceSummary(
        stage_counts={stage.name: stage.candidate_count for stage in trace.stages},
        timings_ms=timings, rejected_count=len(trace.rejections),
        promoted_count=sum(change > 0 for change in ranks),
        demoted_count=sum(change < 0 for change in ranks),
    ))
    response = JSONResponse(payload.model_dump(mode="json"), headers={
        "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
        **({"Content-Disposition": 'attachment; filename="retrieval-trace.json"'}
           if download else {}),
    })
    if len(response.body) > MAX_EXPORT_BYTES:
        raise HTTPException(status_code=413, detail="Diagnostic export exceeds size limit")
    return response
