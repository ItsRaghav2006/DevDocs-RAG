"""Deterministic evidence diagnostics and bounded execution for optional recovery."""
from __future__ import annotations

import hashlib
import re
from collections.abc import Callable
from concurrent.futures import Future
from threading import BoundedSemaphore, Thread
from time import perf_counter
from typing import Literal, TypeVar

from pydantic import Field

from src.retrieval.context import lexical_coverage, lexical_matches
from src.retrieval.tracing import TraceModel

_IDENTIFIER = re.compile(r"\b\w+(?:[._]\w+)+\b|\b[A-Z][a-z]+[A-Z]\w*\b")
_QUOTED_IDENTIFIER = re.compile(r"(?<!\x60)\x60([A-Za-z_][\w.]*)\x60(?!\x60)")
_CLAUSE = re.compile(r"\s+and\s+(?=(?:how|what|why|when|where|can)\b)|\?\s+", re.I)
_STOPWORDS = {"a", "an", "the", "is", "how", "what", "why", "does", "can", "i", "to", "please"}
_WORKERS = BoundedSemaphore(4)
T = TypeVar("T")
Reformulation = Literal["original", "clause", "identifiers", "keywords"]


class RecoveryConfig(TraceModel):
    schema_version: Literal["1.0"] = "1.0"
    max_attempts: int = Field(default=2, ge=1, le=4)
    per_attempt_candidates: int = Field(default=10, ge=1, le=100)
    latency_budget_ms: int = Field(default=1000, ge=1, le=30_000)
    min_clause_coverage: float = Field(default=0.5, ge=0, le=1)
    redundancy_threshold: float = Field(default=0.5, gt=0, le=1)


class RecoveryDeadlineExceeded(TimeoutError):
    pass


class RecoveryCapacityUnavailable(RuntimeError):
    pass


def within_deadline(operation: Callable[[], T], deadline: float) -> T:
    """Bound waiting for a synchronous backend without building an executor queue."""
    if perf_counter() >= deadline:
        raise RecoveryDeadlineExceeded
    if not _WORKERS.acquire(blocking=False):
        raise RecoveryCapacityUnavailable
    result: Future[T] = Future()

    def work() -> None:
        try:
            if perf_counter() >= deadline:
                raise RecoveryDeadlineExceeded
            result.set_result(operation())
        except BaseException as error:
            result.set_exception(error)
        finally:
            _WORKERS.release()

    try:
        Thread(target=work, daemon=True, name="retrieval-recovery").start()
    except BaseException:
        _WORKERS.release()
        raise
    try:
        value = result.result(timeout=max(0, deadline - perf_counter()))
    except TimeoutError as error:
        if result.done() and result.exception() is error:
            raise
        raise RecoveryDeadlineExceeded from error
    if perf_counter() >= deadline:
        raise RecoveryDeadlineExceeded
    return value


def technical_identifiers(query: str, *, quoted: bool = True) -> list[str]:
    """Preserve literal spelling for technical identifier checks and lookup."""
    identifiers = sorted(
        [*_IDENTIFIER.finditer(query), *(_QUOTED_IDENTIFIER.finditer(query) if quoted else ())],
        key=lambda match: match.start(),
    )
    return list(dict.fromkeys(match.group(1) if match.lastindex else match.group()
                              for match in identifiers))


def normalized_query(query: str) -> str:
    return " ".join(query.split()).rstrip("?").rstrip()


def query_fingerprint(query: str) -> str:
    return hashlib.sha256(normalized_query(query).encode()).hexdigest()


def clauses(query: str) -> list[str]:
    # Do not split inline or fenced code, or try to interpret its punctuation.
    if "\x60" in query:
        return []
    parts = [normalized_query(part) for part in _CLAUSE.split(query)]
    return list(dict.fromkeys(part for part in parts if len(part.split()) >= 2)) if (
        len(parts) > 1
    ) else []


def evidence_state(query: str, rows: list[dict], config: RecoveryConfig, *,
                   weak: bool) -> dict:
    terms, matched = lexical_matches(query, rows)
    texts = [row["text"] for row in rows]
    identifiers = technical_identifiers(query)
    missing, conflicts = [], []
    for identifier in identifiers:
        term = rf"(?<![\w.]){re.escape(identifier)}(?!\w|\.\w)"
        if not any(re.search(term, text) for text in texts):
            missing.append(identifier)
        settings = set()
        pattern = term + (
            r"\s*(?:=|:|\bis\b)\s*(?i:(true|false|enabled|disabled|supported|unsupported))\b"
        )
        for text in texts:
            settings.update(value.lower() for value in re.findall(pattern, text))
        if any({a, b} <= settings for a, b in (
            ("true", "false"), ("enabled", "disabled"), ("supported", "unsupported")
        )):
            conflicts.append(identifier)

    clause_scores = [lexical_coverage(part, rows) for part in clauses(query)]
    incomplete = [i for i, value in enumerate(clause_scores, 1)
                  if value is None or value < config.min_clause_coverage]
    seen: set[str] = set()
    redundant = 0
    for text in texts:
        key = " ".join(text.split())
        redundant += key in seen
        seen.add(key)
    reasons = []
    if not rows:
        reasons.append("empty")
    elif weak:
        reasons.append("weak")
    if rows and redundant / len(rows) >= config.redundancy_threshold:
        reasons.append("redundant")
    if conflicts:
        reasons.append("conflicting_identifier_values")
    if missing:
        reasons.append("missing_technical_identifiers")
    if incomplete:
        reasons.append("incomplete_clause_coverage")
    return {
        "reasons": reasons, "missing": missing, "conflicts": conflicts, "incomplete": incomplete,
        "redundant_count": redundant, "unique_count": len(seen),
        "lexical_coverage": len(matched) / len(terms) if terms else None,
        "matched_terms": matched, "clause_coverage": clause_scores,
    }


def reformulations(query: str, state: dict) -> list[tuple[Reformulation, str]]:
    """Use original terms only. Never issue a generated guess as evidence."""
    proposed: list[tuple[Reformulation, str]] = [("original", query)]
    if state["missing"]:
        proposed.append(("identifiers", " ".join(state["missing"])))
    parts = clauses(query)
    proposed.extend(("clause", parts[i - 1]) for i in state["incomplete"])
    if "\x60" not in query and not technical_identifiers(query):
        terms = re.findall(r"[\w.]+", query)
        keywords = " ".join(word for word in terms if word.lower() not in _STOPWORDS)
        if keywords:
            proposed.append(("keywords", keywords))
    return proposed


def evidence_improved(before: dict, after: dict) -> bool:
    """Require a strict gain with no loss on independent original-query proxies."""
    if not before["matched_terms"] <= after["matched_terms"]:
        return False
    comparisons = [
        (after["unique_count"], before["unique_count"]),
        (-after["redundant_count"], -before["redundant_count"]),
        (after["lexical_coverage"] or 0, before["lexical_coverage"] or 0),
    ]
    comparisons.extend((a or 0, b or 0) for a, b in
                       zip(after["clause_coverage"], before["clause_coverage"], strict=True))
    for key in ("missing", "conflicts", "incomplete", "reasons"):
        current, previous = set(after[key]), set(before[key])
        if not current <= previous:
            return False
        comparisons.append((-len(current), -len(previous)))
    return all(a >= b for a, b in comparisons) and any(a > b for a, b in comparisons)
