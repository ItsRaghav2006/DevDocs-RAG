"""Resolve documentation editions before retrieval and keep comparison evidence separate."""
from __future__ import annotations

import re
from collections import defaultdict
from typing import Literal

from pydantic import Field

from src.generation.verification_schemas import VerificationModel
from src.ingestion.structured import chunk_markdown
from src.retrieval.bm25_search import BM25Searcher, tokenize
from src.versioned_sources import VERSION, Snapshot

_EXPLICIT = re.compile(rf"\b(?:version\s+|v)({VERSION})(?![\w.])", re.I)
_BARE = re.compile(rf"(?<![\w./])({VERSION})(?![\w./])")
_DEPRECATED = re.compile(r"\b(?:deprecated|deprecation|removed|no longer supported)\b", re.I)


class VersionQuery(VerificationModel):
    question: str = Field(min_length=1, max_length=10_000)
    library: str | None = Field(default=None, max_length=80)
    versions: list[str] = Field(default_factory=list, max_length=2)
    release_id: str | None = Field(default=None, max_length=120)
    source_revision: str | None = Field(default=None, max_length=120)
    unspecified: Literal["require_explicit", "highest_stable"] = "require_explicit"
    compare: bool = False
    top_k: int = Field(default=5, ge=1, le=20)


class Scope(VerificationModel):
    library: str
    version: str
    release_id: str
    source_revision: str


class VersionGroup(VerificationModel):
    scope: Scope
    results: list[dict]
    lifecycle_evidence: list[str]
    potentially_outdated: bool


class VersionResult(VerificationModel):
    schema_version: Literal["1.0"] = "1.0"
    requested_versions: list[str]
    reason: str
    groups: list[VersionGroup] = Field(default_factory=list)


def _matches(requested: str, version: str) -> bool:
    return requested == version or (
        re.fullmatch(r"\d+\.\d+", requested) is not None
        and re.fullmatch(r"\d+\.\d+\.\d+", version) is not None
        and version.startswith(requested+".")
    )


def claim_in_version(claim: str, scope: Scope) -> bool:
    """Check explicit documentation version references, not arbitrary API values."""
    versions = _EXPLICIT.findall(claim)
    versions += re.findall(rf"\b{re.escape(scope.library)}\s+({VERSION})(?![\w.])",
                           claim, re.I)
    return all(_matches(version, scope.version) for version in versions)


def version_search(snapshots: list[Snapshot], request: VersionQuery) -> VersionResult:
    library = request.library
    libraries = {item.library for item in snapshots}
    named = {name for name in libraries if re.search(
        rf"(?<![\w.-]){re.escape(name)}(?![\w.-])", request.question, re.I)}
    if library is None:
        choices = named or libraries
        if len(choices) == 1:
            library = next(iter(choices))
    explicit = _EXPLICIT.findall(request.question)
    if not explicit and library and library in named:
        explicit = re.findall(
            rf"(?<![\w.-]){re.escape(library)}\s+({VERSION})(?![\w.])",
            request.question, re.I,
        )
    compare = request.compare or bool(re.search(r"\b(?:compare|versus|vs\.?|difference)\b",
                                                request.question, re.I))
    if compare and (explicit or library in named) and len(explicit) < 2:
        explicit = list(dict.fromkeys(explicit+_BARE.findall(request.question)))
    versions = list(dict.fromkeys(request.versions or explicit))
    result = VersionResult(requested_versions=versions, reason="explicit_version")
    if request.versions and explicit and not (
        all(any(_matches(a, b) or _matches(b, a) for b in versions) for a in explicit)
        and all(any(_matches(a, b) or _matches(b, a) for b in explicit) for a in versions)
    ):
        result.reason = "conflicting_version_constraints"
        return result
    if (library is None or named-{library}) and libraries:
        result.reason = "ambiguous_library"
        return result
    editions = defaultdict(list)
    for item in snapshots:
        if item.library == library:
            editions[(item.version, item.release_id, item.source_revision)].append(item)
    if not editions:
        result.reason = "library_unavailable"
        return result
    stable = [key[0] for key in editions if re.fullmatch(r"\d+(?:\.\d+){1,2}", key[0])]
    def numeric(version: str) -> tuple[int, ...]:
        return tuple(int(part) for part in (version+".0").split(".")[:3])
    newest = max(stable, key=lambda value: (numeric(value), value)) if stable else None
    if not versions:
        if request.unspecified != "highest_stable" or newest is None or compare:
            result.reason = "version_required"
            return result
        versions = [newest]
        result.reason = "highest_available_stable"
    if (len(versions) != (2 if compare else 1)
            or any(not re.fullmatch(VERSION, value) for value in versions)):
        result.reason = "ambiguous_or_invalid_version_request"
        return result
    selected = []
    for version in versions:
        matches = [key for key in editions if _matches(version, key[0])
                   and (request.release_id is None or request.release_id == key[1])
                   and (request.source_revision is None or request.source_revision == key[2])]
        exact = [key for key in matches if key[0] == version]
        # A configured highest-stable policy chooses an exact available edition.
        matches = exact if exact else matches
        if len(matches) != 1 or matches[0] in selected:
            result.reason = "version_unavailable" if not matches else "version_ambiguous"
            return result
        selected.append(matches[0])
    terms = set(tokenize(_BARE.sub(" ", _EXPLICIT.sub(" ", request.question))))
    terms -= {"a", "the", "in", "is", "what", "how", "version", "compare", "vs", "and", library}
    for version, release, revision in selected:
        scope = Scope(library=library, version=version, release_id=release,
                      source_revision=revision)
        chunks = [{**chunk.to_dict(), **scope.model_dump()}
                  for snapshot in editions[(version, release, revision)]
                  for chunk in chunk_markdown(snapshot.text, snapshot.source,
                                              doc_id=snapshot.snapshot_id).chunks]
        # Exclude zero-overlap passages, including when BM25's IDF is non-positive.
        if chunks and terms:
            ranking = BM25Searcher(chunks).search(" ".join(sorted(terms)), len(chunks))
            ranking = [row for row in ranking if terms.intersection(tokenize(row["text"]))]
        else:
            ranking = []
        ranking = ranking[:request.top_k]
        result.groups.append(VersionGroup(
            scope=scope, results=ranking,
            lifecycle_evidence=[
                row["chunk_id"] for row in ranking if _DEPRECATED.search(row["text"])
            ],
            potentially_outdated=bool(newest and version in stable
                                      and numeric(version) < numeric(newest)),
        ))
    return result
