"""Versioned exact-source union coverage; independent of historical strict matching."""
from __future__ import annotations

import hashlib
import re
from typing import Literal

from pydantic import BaseModel


class SpanCoverage(BaseModel):
    span_id: str
    required: bool
    token_coverage: float | None
    complete: bool | None


class EvidenceCoverage(BaseModel):
    protocol: Literal["source-token-union-v2"] = "source-token-union-v2"
    spans: list[SpanCoverage]
    all_required_covered: bool | None
    rejected_records: int


def match_evidence_union(records: list[dict], query, sources: dict[str, str]) -> EvidenceCoverage:
    covered: dict[str, set[tuple[int, int]]] = {}
    rejected = 0
    for record in records:
        doc = record["doc_id"]
        raw = sources.get(doc)
        if (raw is None or record.get("source_sha256") != hashlib.sha256(raw.encode()).hexdigest()
                or (record.get("source_revision") is not None
                    and record["source_revision"] != query.source_revision)):
            rejected += 1
            continue
        text = record["text"]
        prefix = record.get("context_heading_prefix", "")
        if prefix and text.startswith(prefix):
            text = text[len(prefix):]
        offsets = record.get("source_token_offsets", [])
        actual_tokens = {(m.start(), m.end()): m.group() for m in re.finditer(r"\S+", raw)}
        pairs = [tuple(pair) for pair in offsets]
        wanted = re.findall(r"\S+", text)
        start, end = record.get("source_start_char"), record.get("source_end_char")
        bounds_valid = True
        if start is not None or end is not None:
            bounds_valid = (isinstance(start, int) and isinstance(end, int)
                            and 0 <= start < end <= len(raw) and raw[start:end] == text)
            if bounds_valid:
                bounds_valid = pairs == [(start+m.start(), start+m.end())
                                         for m in re.finditer(r"\S+", text)]
        if (not pairs or pairs != sorted(set(pairs)) or not bounds_valid
                or [actual_tokens.get(pair) for pair in pairs] != wanted):
            rejected += 1
            continue
        covered.setdefault(doc, set()).update(pairs)
    spans = []
    for span in query.evidence_spans:
        raw = sources.get(span.document_id)
        fraction = None
        if raw is not None and span.start_line is not None:
            lines = raw.splitlines(keepends=True)
            if 1 <= span.start_line <= span.end_line <= len(lines):
                start = sum(len(line) for line in lines[:span.start_line-1])
                selected = "".join(lines[span.start_line-1:span.end_line])
                if (span.source_sha256 is not None
                        and hashlib.sha256(selected.encode()).hexdigest() != span.source_sha256):
                    raise ValueError("evidence span source hash mismatch")
                required = {(start+m.start(), start+m.end())
                            for m in re.finditer(r"\S+", selected)}
                if required:
                    fraction = len(required & covered.get(span.document_id, set()))/len(required)
        spans.append(SpanCoverage(span_id=span.span_id, required=span.required,
                                  token_coverage=fraction,
                                  complete=fraction == 1 if fraction is not None else None))
    required_spans = [span for span in spans if span.required]
    complete = (all(span.complete for span in required_spans)
                if required_spans and all(span.complete is not None for span in required_spans)
                else None)
    return EvidenceCoverage(spans=spans, all_required_covered=complete, rejected_records=rejected)
