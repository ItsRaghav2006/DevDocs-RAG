"""Resolve provisional pilot annotations against an immutable source corpus."""

from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

from src.evaluation.corpus import (
    FASTAPI_SPEC,
    corpus_directory,
    document_id,
    source_span,
    validate_corpus,
)
from src.evaluation.schemas import BenchmarkDataset, BenchmarkQuery, EvidenceSpan, RelevanceJudgment

DOCUMENTS = {
    "body": "docs/en/docs/tutorial/body.md",
    "deps": "docs/en/docs/tutorial/dependencies/index.md",
    "errors": "docs/en/docs/tutorial/handling-errors.md",
    "first": "docs/en/docs/tutorial/first-steps.md",
    "path": "docs/en/docs/tutorial/path-params.md",
    "query": "docs/en/docs/tutorial/query-params.md",
    "response": "docs/en/docs/tutorial/response-model.md",
}
CATEGORIES = {
    "factual": 12,
    "api_usage": 11,
    "code_understanding": 8,
    "troubleshooting": 6,
    "multi_document": 5,
    "unanswerable": 8,
}


def _evidence(
    alias: str, anchor: str | tuple[int, int], source: bytes, doc_id: str
) -> EvidenceSpan:
    if isinstance(anchor, str):
        lines = source.decode("utf-8").splitlines()
        matches = [number for number, line in enumerate(lines, 1) if anchor in line]
        if len(matches) != 1:
            raise ValueError(
                f"expected one source-line match for {alias}: {anchor!r}; got {matches}"
            )
        start = end = matches[0]
    else:
        start, end = anchor
    locator = source_span(source, doc_id, start, end)
    return EvidenceSpan(
        span_id=locator["span_id"],
        document_id=doc_id,
        start_line=locator["start_line"],
        end_line=locator["end_line"],
        source_sha256=locator["sha256"],
    )


def build_pilot_dataset(annotation_file: Path, corpus_root: Path) -> BenchmarkDataset:
    """Validate source hashes, resolve line anchors, and populate all seven judgments."""
    manifest = validate_corpus(corpus_root, FASTAPI_SPEC)
    by_path = {item["source_path"]: item for item in manifest["documents"]}
    if set(by_path) != set(DOCUMENTS.values()):
        raise ValueError("pilot document set differs from the frozen corpus")
    source_root = corpus_directory(corpus_root, FASTAPI_SPEC) / "source"
    source_bytes = {alias: (source_root / path).read_bytes() for alias, path in DOCUMENTS.items()}
    queries = []
    for line in annotation_file.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        item = json.loads(line)
        spans = []
        for alias, *locator in item["evidence"]:
            anchor = locator[0] if len(locator) == 1 else tuple(locator)
            doc_id = by_path[DOCUMENTS[alias]]["document_id"]
            spans.append(_evidence(alias, anchor, source_bytes[alias], doc_id))
        if len({span.span_id for span in spans}) != len(spans):
            raise ValueError(f"duplicate evidence in {item['id']}")
        answerable = item["category"] != "unanswerable"
        if answerable != (item["answer"] is not None and bool(spans)):
            raise ValueError(f"answer/evidence mismatch in {item['id']}")
        positive = {span.document_id for span in spans}
        if item["category"] == "multi_document" and len(positive) < 2:
            raise ValueError(f"multi-document query needs two sources: {item['id']}")
        grade = 2 if item["category"] == "multi_document" else 3
        overrides = {
            by_path[DOCUMENTS[alias]]["document_id"]: value
            for alias, value in item.get("grade_overrides", {}).items()
        }
        judgments = [
            RelevanceJudgment(
                document_id=document["document_id"],
                grade=overrides.get(
                    document["document_id"], grade if document["document_id"] in positive else 0
                ),
            )
            for document in manifest["documents"]
        ]
        queries.append(
            BenchmarkQuery(
                query_id=item["id"],
                category=item["category"],
                topic_group=item["group"],
                split=item["split"],
                question=item["question"],
                answerable=answerable,
                reference_answers=[item["answer"]] if answerable else [],
                relevant_document_ids=[
                    judgment.document_id for judgment in judgments if judgment.grade > 0
                ],
                evidence_spans=spans,
                relevance_judgments=judgments,
                documentation_version=FASTAPI_SPEC.version,
                source_revision=FASTAPI_SPEC.revision,
                expected_code_behavior=(
                    item["answer"] if item["category"] == "code_understanding" else None
                ),
                scenarios=["missing_evidence"] if not answerable else [],
            )
        )
    dataset = BenchmarkDataset(
        dataset_id="fastapi-pilot",
        dataset_version="0.2.1",
        documentation_version=FASTAPI_SPEC.version,
        source_revision=FASTAPI_SPEC.revision,
        annotation_status="provisional",
        queries=queries,
    )
    validate_pilot_snapshot(dataset)
    return dataset


def validate_pilot_snapshot(dataset: BenchmarkDataset) -> None:
    """Check labels that can be audited without downloading the source corpus."""
    queries = dataset.queries
    if dataset.annotation_status != "provisional":
        raise ValueError("pilot annotations must remain provisional until human review")
    if dataset.documentation_version != FASTAPI_SPEC.version or (
        dataset.source_revision != FASTAPI_SPEC.revision
    ):
        raise ValueError("pilot source version differs from the frozen corpus")
    if len(queries) != 50 or Counter(q.category for q in queries) != CATEGORIES:
        raise ValueError("pilot category distribution differs from the annotation plan")
    if Counter(q.split for q in queries) != {"dev": 30, "test": 20}:
        raise ValueError("pilot split is not 60:40")
    grouped_splits: dict[str, set[str]] = defaultdict(set)
    for query in queries:
        grouped_splits[query.topic_group].add(query.split)
    if any(len(splits) != 1 for splits in grouped_splits.values()):
        raise ValueError("topic group crosses development and test splits")
    all_docs = {document_id(FASTAPI_SPEC, path) for path in DOCUMENTS.values()}
    for query in queries:
        if query.documentation_version != FASTAPI_SPEC.version or (
            query.source_revision != FASTAPI_SPEC.revision
        ):
            raise ValueError(f"source version mismatch in {query.query_id}")
        if {item.document_id for item in query.relevance_judgments} != all_docs:
            raise ValueError(f"incomplete seven-document judgments in {query.query_id}")
        if query.answerable != bool(query.reference_answers and query.evidence_spans):
            raise ValueError(f"answerability mismatch in {query.query_id}")
        if not query.answerable and query.scenarios != ["missing_evidence"]:
            raise ValueError(f"unanswerable scope missing in {query.query_id}")
        required_docs = {span.document_id for span in query.evidence_spans if span.required}
        if query.category == "multi_document" and (
            len(required_docs) < 2 or any(item.grade == 3 for item in query.relevance_judgments)
        ):
            raise ValueError(f"multi-document label incomplete in {query.query_id}")
        for span in query.evidence_spans:
            if span.document_id not in all_docs or (
                span.start_line is None or span.end_line is None or span.source_sha256 is None
            ):
                raise ValueError(f"invalid source locator in {query.query_id}")
            locator = (
                f"{span.document_id}\0{span.start_line}\0{span.end_line}\0"
                f"{span.source_sha256}"
            )
            if span.span_id != hashlib.sha256(locator.encode()).hexdigest():
                raise ValueError(f"source locator ID mismatch in {query.query_id}")


def dataset_bytes(dataset: BenchmarkDataset) -> bytes:
    """Serialize a stable, reviewable snapshot without clocks or machine paths."""
    return (dataset.model_dump_json(indent=2) + "\n").encode("utf-8")
