"""Bounded, versioned reports; support labels describe evidence correspondence, not truth."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ClaimStatus = Literal[
    "supported", "partially_supported", "unsupported", "potentially_contradicted", "unverifiable"
]
STATUSES: tuple[ClaimStatus, ...] = (
    "supported", "partially_supported", "unsupported", "potentially_contradicted", "unverifiable"
)


class VerificationModel(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class VerificationConfig(VerificationModel):
    schema_version: Literal["1.0"] = "1.0"
    max_answer_chars: int = Field(default=20_000, ge=1, le=100_000)
    max_claims: int = Field(default=200, ge=1, le=1000)
    max_sources: int = Field(default=50, ge=1, le=100)
    max_evidence_chars: int = Field(default=200_000, ge=1, le=1_000_000)
    max_raw_source_chars: int = Field(default=2_000_000, ge=1, le=10_000_000)
    lexical_threshold: float = Field(default=.5, ge=0, le=1)


class Claim(VerificationModel):
    claim_id: str
    kind: Literal["prose", "code"]
    text: str
    content: str
    start_char: int = Field(ge=0)
    end_char: int = Field(gt=0)
    citation_markers: list[str]
    parse_notes: list[str] = Field(default_factory=list)


class SourceReference(VerificationModel):
    marker: str
    chunk_id: str | None = None
    document_id: str | None = None
    source: str | None = None
    knowledge_base_id: str | None = None
    source_revision: str | None = None
    library: str | None = None
    version: str | None = None
    release_id: str | None = None
    source_sha256: str | None = None
    start_char: int | None = None
    end_char: int | None = None
    start_line: int | None = None
    end_line: int | None = None
    provenance: Literal["verified", "metadata_only", "invalid"]
    identity_verified: bool = False
    reasons: list[str]


class CitationCheck(VerificationModel):
    marker: str
    exists: bool
    valid: bool
    reasons: list[str]
    source: SourceReference | None = None


class EvidenceCheck(VerificationModel):
    marker: str
    exact_text_match: bool
    lexical_coverage: float | None
    missing_identifiers: list[str]
    missing_numbers: list[str]
    missing_literals: list[str]
    reasons: list[str]
    potentially_contradicted: bool


class ClaimVerification(VerificationModel):
    claim: Claim
    status: ClaimStatus
    cited: bool
    reasons: list[str]
    evidence: list[EvidenceCheck]
    semantic_support_verified: Literal[False] = False
    code_executed: Literal[False] = False


class VerificationReport(VerificationModel):
    schema_version: Literal["1.0"] = "1.0"
    scope: Literal["static_evidence_correspondence"] = "static_evidence_correspondence"
    answer_sha256: str
    configuration: VerificationConfig
    refusal: bool
    claims: list[ClaimVerification]
    citations: list[CitationCheck]
    sources: list[SourceReference]
    context_signals: dict = Field(default_factory=dict)
    evidence_sufficiency: dict = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=lambda: [
        "Extraction and semantic support are heuristic; supported is not verified factual truth."
    ])
