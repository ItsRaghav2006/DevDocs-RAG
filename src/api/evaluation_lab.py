"""Read-only API for bounded, explicitly projected research reports."""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse
from pydantic import Field, StringConstraints

from src.generation.verification_schemas import VerificationModel

Token = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.@+-]{0,127}$")]
Identifier = Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9-]{0,63}$")]
Digest = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
ModelId = Annotated[str, StringConstraints(
    pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:+-]{0,79}(?:/[A-Za-z0-9][A-Za-z0-9_.:+-]{0,79})?$",
)]
MAX_BYTES = 2 * 1024 * 1024
MAX_REPORTS = 40


class LabCandidate(VerificationModel):
    id: Digest
    rank: int = Field(ge=1)
    score: float
    rank_change: int | None = None
    contributions: dict[Token, float] = Field(default_factory=dict, max_length=4)


class LabStage(VerificationModel):
    name: Token
    count: int = Field(ge=0)
    latency_ms: float = Field(ge=0)
    candidates: list[LabCandidate] = Field(max_length=10)


class LabTrace(VerificationModel):
    strategy: Token
    query_id: Token
    stages: list[LabStage] = Field(max_length=12)
    decisions: list[tuple[Token, Token]] = Field(max_length=48)
    resources: dict[Token, float | None] = Field(max_length=20)


class LabStrategy(VerificationModel):
    name: Token
    quality: dict[Token, float | None] = Field(max_length=40)
    costs: dict[Token, float | None] = Field(max_length=20)
    outcomes: dict[Token, float | None] = Field(default_factory=dict, max_length=20)
    queries: dict[Token, float | None] = Field(default_factory=dict, max_length=400)


class LabReport(VerificationModel):
    schema_version: Literal["1.0"] = "1.0"
    id: Identifier
    benchmark: Token
    split: Literal["dev", "train", "synthetic"]
    classification: Literal["preliminary", "synthetic-smoke", "synthetic-execution"]
    protocol: Token
    queries: int = Field(ge=1, le=1000)
    cohort_sha256: Digest | None = None
    benchmark_sha256: Digest | None = None
    corpus_sha256: Digest | None = None
    revision: Token | None = None
    cpu_threads: int | None = Field(default=None, ge=1)
    models: dict[Token, ModelId] = Field(default_factory=dict, max_length=12)
    strategies: list[LabStrategy] = Field(max_length=12)
    traces: list[LabTrace] = Field(default_factory=list, max_length=24)


def _root() -> Path:
    return Path(os.environ.get("DEVDOCS_LAB_DIR", "data/research/lab")).absolute()


def _read(root: Path, name: str) -> LabReport:
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", name):
        raise FileNotFoundError
    path = root / (name+".json")
    if path.resolve() != path or not path.is_file():
        raise FileNotFoundError
    with path.open("rb") as stream:
        raw = stream.read(MAX_BYTES+1)
    if len(raw) > MAX_BYTES:
        raise ValueError("summary too large")
    report = LabReport.model_validate_json(raw)
    if report.id != name:
        raise ValueError("summary ID mismatch")
    return report


router = APIRouter(prefix="/evaluation", tags=["evaluation"])


@router.get("/capabilities")
def capabilities():
    return {
        "stable_search": ["hybrid", "vector"],
        "experimental": ["retrieval-diagnostics", "versioned-bm25", "verified-answers",
                         "saved-evaluation-reports"],
        "offline_only": ["adaptive-retrieval", "execution-verification", "benchmark-execution"],
        "request_limits": {
            "top_k": [1, 20], "context_tokens": [64, 8000],
            "timeout_seconds": [1, 300], "max_corrections": [0, 2],
        },
    }


@router.get("/experiments")
def experiments():
    root = _root()
    if root.resolve() != root:
        raise HTTPException(503, "Evaluation catalog unavailable")
    catalog = []
    unavailable = 0
    try:
        paths = sorted(root.glob("*.json"))[:MAX_REPORTS]
        for path in paths:
            try:
                report = _read(root, path.stem)
            except (OSError, ValueError):
                unavailable += 1
                continue
            catalog.append(report.model_dump(exclude={"strategies", "traces"}))
    except OSError as exc:
        raise HTTPException(503, "Evaluation catalog unavailable") from exc
    return {"experiments": catalog, "unavailable": unavailable}


@router.get("/experiments/{experiment_id}", response_model=LabReport)
def experiment(experiment_id: str, download: bool = False):
    try:
        report = _read(_root(), experiment_id)
    except FileNotFoundError as exc:
        raise HTTPException(404, "Evaluation report not found") from exc
    except (OSError, ValueError) as exc:
        raise HTTPException(422, "Evaluation report unavailable or invalid") from exc
    return JSONResponse(report.model_dump(mode="json"), headers={
        "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
        **({"Content-Disposition": f'attachment; filename="{report.id}.json"'} if download else {}),
    })
