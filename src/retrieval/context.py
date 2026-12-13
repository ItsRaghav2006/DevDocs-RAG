"""Opt-in bounded context assembly; sufficiency is heuristic, never factual confidence."""
from __future__ import annotations

import hashlib
import math
import re
from dataclasses import asdict, dataclass, field

from src.ingestion.chunker import count_tokens
from src.retrieval.tracing import ContextDecision, ContextSelection, RetrievalTrace


@dataclass(frozen=True)
class ContextConfig:
    token_budget: int = 1200
    expand_parents: bool = True
    min_lexical_coverage: float = 0.2
    schema_version: str = field(default="1.0", init=False)

    def __post_init__(self):
        if self.token_budget <= 0 or not 0 <= self.min_lexical_coverage <= 1:
            raise ValueError("invalid context budget or lexical threshold")


@dataclass
class ContextResult:
    sources: list[dict]
    selection: ContextSelection


def lexical_matches(question: str, passages: list[dict]) -> tuple[set[str], set[str]]:
    """Return the supplied query terms and their matches in passage text."""
    terms = set(re.findall(r"\w+", question.lower())) - {"a", "an", "the", "is", "how", "what"}
    words = set(re.findall(r"\w+", " ".join(row["text"] for row in passages).lower()))
    return terms, terms & words


def lexical_coverage(question: str, passages: list[dict]) -> float | None:
    """Measure query word coverage without interpreting it as factual support."""
    terms, matched = lexical_matches(question, passages)
    return len(matched) / len(terms) if terms else None


def assemble_context(question: str, candidates: list[dict], *,
                     config: ContextConfig | None = None, parents: list[dict] | None = None,
                     source_texts: dict[str, str] | None = None,
                     trace: RetrievalTrace | None = None) -> ContextResult:
    config = config or ContextConfig()
    source_texts = source_texts or {}
    parent_map = {p["parent_id"]: p for p in parents or []}
    selected, decisions, covered, fingerprints = [], [], {}, set()
    used, invalid_parents, budget_drops, overlap_drops, verified_count = 0, 0, 0, 0, 0

    def verified(record):
        raw = source_texts.get(record["doc_id"])
        if raw is None or record.get("source_sha256") != hashlib.sha256(raw.encode()).hexdigest():
            return False
        start, end = record.get("source_start_char"), record.get("source_end_char")
        return (isinstance(start, int) and isinstance(end, int) and 0 <= start < end <= len(raw)
                and record["text"] == raw[start:end])

    def heading_text(record):
        heading = " > ".join(record.get("heading_path", []))
        return ("Section: "+heading+"\n" if heading else "")+record["text"]

    def cost(record):
        return count_tokens(heading_text(record))+1  # Includes its [S<number>] marker.

    def score(record):
        value = float(record.get("score", 0))
        if not math.isfinite(value):
            raise ValueError("context relevance scores must be finite")
        return value

    for candidate in sorted(candidates, key=lambda item: -score(item)):
        key = candidate["chunk_id"]
        if not isinstance(candidate.get("text"), str) or not candidate["text"].strip():
            decisions.append(ContextDecision(chunk_id=key, action="rejected", reason="empty"))
            continue
        chosen = dict(candidate)
        parent = parent_map.get(candidate.get("parent_id")) if config.expand_parents else None
        if parent is not None:
            proposed = {**candidate, **parent, "chunk_id": parent["parent_id"],
                        "score": candidate.get("score", 0), "split_reason": None}
            if (verified(proposed) and verified(candidate)
                    and proposed["doc_id"] == candidate["doc_id"]
                    and proposed["source_start_char"] <= candidate["source_start_char"]
                    and proposed["source_end_char"] >= candidate["source_end_char"]):
                if used+cost(proposed) <= config.token_budget:
                    start = proposed["source_start_char"]
                    proposed["source_token_offsets"] = [
                        [start+m.start(), start+m.end()]
                        for m in re.finditer(r"\S+", proposed["text"])
                    ]
                    chosen = proposed
                    decisions.append(ContextDecision(chunk_id=key, action="expanded",
                                                     reason="parent_fits",
                                                     selected_id=chosen["chunk_id"]))
            else:
                invalid_parents += 1
                decisions.append(ContextDecision(chunk_id=key, action="rejected",
                                                 reason="parent_unverified"))
        family = (chosen["doc_id"], chosen.get("source_sha256"))
        fingerprint = hashlib.sha256(chosen["text"].strip().encode()).hexdigest()
        intervals = covered.get(family, [])
        if fingerprint in fingerprints:
            decisions.append(ContextDecision(chunk_id=key, action="rejected",
                                             reason="duplicate_text"))
            continue
        if verified(chosen):
            start, end = chosen["source_start_char"], chosen["source_end_char"]
            if any(a <= start and end <= b for a, b in intervals):
                decisions.append(ContextDecision(chunk_id=key, action="rejected",
                                                 reason="covered_source_range"))
                continue
            if any(start < b and a < end for a, b in intervals):
                overlap_drops += 1
                # Avoid cutting code or relabelling overlapping ranges as independent evidence.
                decisions.append(ContextDecision(chunk_id=key, action="rejected",
                                                 reason="partial_overlap_whole_passage_policy"))
                continue
        if used+cost(chosen) > config.token_budget:
            budget_drops += 1
            decisions.append(ContextDecision(chunk_id=key, action="rejected",
                                             reason="token_budget"))
            continue
        used += cost(chosen)
        fingerprints.add(fingerprint)
        if verified(chosen):
            verified_count += 1
            covered.setdefault(family, []).append((chosen["source_start_char"],
                                                    chosen["source_end_char"]))
        selected.append({**chosen, "text": heading_text(chosen),
                         "context_heading_prefix": heading_text(chosen)[:-len(chosen["text"])],
                         "citation_marker": f"[S{len(selected)+1}]",
                         "token_count": count_tokens(heading_text(chosen))})
        decisions.append(ContextDecision(chunk_id=key, action="selected", reason="relevance_budget",
                                         selected_id=chosen["chunk_id"]))
    lexical = lexical_coverage(question, selected)
    missing_parent = config.expand_parents and any(
        c.get("parent_id") and c["parent_id"] not in parent_map for c in candidates)
    fragments = any(c.get("split_reason") for c in selected)
    signals = {
        "heuristic_only": True, "selected_passages": len(selected),
        "lexical_query_coverage": lexical, "no_evidence": not selected,
        "budget_excluded_candidates": budget_drops, "missing_parent_records": missing_parent,
        "invalid_parent_records": invalid_parents,
        "verified_source_passages": verified_count,
        "unverified_source_passages": len(selected)-verified_count,
        "overlap_excluded_passages": overlap_drops, "fragmented_code_or_block": fragments,
        "potentially_insufficient": (not selected or fragments or budget_drops > 0
                                     or missing_parent or invalid_parents > 0
                                     or len(selected) > verified_count or overlap_drops > 0
                                     or (lexical is not None
                                         and lexical < config.min_lexical_coverage)),
    }
    selection = ContextSelection(token_budget=config.token_budget, token_count=used,
                                 decisions=decisions, signals=signals, configuration=asdict(config))
    if trace is not None:
        if trace.routing is None:
            trace.schema_version = "1.1"
        trace.context_selection = selection
    return ContextResult(selected, selection)
