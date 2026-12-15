"""Offline BEIR/CoIR row adapters preserving native units, splits and judgments."""

from __future__ import annotations

import csv
import json
import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator

from src.evaluation.research_index import canonical_bytes, digest
from src.evaluation.schemas import EvaluationModel
from src.ingestion.chunker import count_tokens


class ExternalProvenance(EvaluationModel):
    dataset_id: str = Field(min_length=1)
    framework: Literal["beir", "coir"]
    split: str = Field(min_length=1)
    official_splits: list[str] = Field(min_length=1)
    retrieval_unit: Literal["document", "passage"]
    source_urls: list[str] = Field(min_length=1)
    source_revisions: dict[str, str] = Field(min_length=1)
    license_id: str | None = None
    license_sources: list[str] = Field(default_factory=list)
    file_sha256: dict[str, str] = Field(default_factory=dict)
    conversion_notes: str = ""

    @model_validator(mode="after")
    def pinned_source(self) -> ExternalProvenance:
        import re

        if self.split not in self.official_splits:
            raise ValueError("selected split is not an official source split")
        if any(not re.fullmatch(r"[0-9a-f]{40}", revision)
               for revision in self.source_revisions.values()):
            raise ValueError("source revisions must be full immutable Git commit IDs")
        if any(not re.fullmatch(r"[0-9a-f]{64}", value) for value in self.file_sha256.values()):
            raise ValueError("file hashes must be SHA-256")
        return self


def _identifier(value: object) -> str:
    if not isinstance(value, str) or not value or value.strip() != value:
        raise ValueError("native IDs must be nonempty strings without surrounding whitespace")
    return value


def _field(row: Mapping, hyphen: str, underscore: str):
    if hyphen in row and underscore in row and row[hyphen] != row[underscore]:
        raise ValueError("conflicting qrel field aliases")
    return row[hyphen] if hyphen in row else row[underscore]


@dataclass
class ExternalBenchmark:
    provenance: ExternalProvenance
    corpus: dict[str, dict[str, str]]
    queries: dict[str, str]
    qrels: dict[str, dict[str, int]]
    row_sha256: dict[str, str]

    @property
    def evaluation_query_ids(self) -> list[str]:
        """Official loaders restrict evaluation to queries represented in qrels."""
        return sorted(self.qrels)

    def retrieval_records(self) -> list[dict]:
        """One unchanged native retrieval unit per record, without Markdown parsing."""
        records = []
        for native_id, document in sorted(self.corpus.items()):
            text = "\n".join(part for part in (document["title"], document["text"]) if part)
            records.append({
                "chunk_id": digest((self.provenance.dataset_id + "\0" + native_id).encode()),
                "doc_id": native_id, "native_id": native_id,
                "source": self.provenance.source_urls[0], "heading_path": [],
                "text": text, "token_count": count_tokens(text),
                "retrieval_unit": self.provenance.retrieval_unit,
            })
        return records

    def export(self, directory: Path) -> None:
        """Save a new normalized offline bundle. Existing destinations are rejected."""
        directory.mkdir(parents=True, exist_ok=False)
        payload = {
            "schema_version": "1.0", "provenance": self.provenance.model_dump(),
            "corpus": self.corpus, "queries": self.queries, "qrels": self.qrels,
            "row_sha256": self.row_sha256,
            "answerability": None, "evidence_spans": None,
        }
        (directory / "external.json").write_bytes(canonical_bytes(payload))


def adapt_rows(
    corpus_rows: Iterable[Mapping], query_rows: Iterable[Mapping],
    qrel_rows: Iterable[Mapping], provenance: ExternalProvenance,
) -> ExternalBenchmark:
    corpus, queries, qrels = {}, {}, {}
    for row in corpus_rows:
        key = _identifier(row["_id"])
        if key in corpus:
            raise ValueError("duplicate corpus ID")
        title, text = row.get("title") or "", row["text"]
        if not isinstance(title, str) or not isinstance(text, str) or not (title + text).strip():
            raise ValueError("corpus text/title must provide nonempty text")
        corpus[key] = {"title": title, "text": text}
    for row in query_rows:
        key = _identifier(row["_id"])
        text = row["text"]
        if key in queries or not isinstance(text, str) or not text.strip():
            raise ValueError("duplicate query ID or invalid query text")
        queries[key] = text
    for row in qrel_rows:
        query = _identifier(_field(row, "query-id", "query_id"))
        document = _identifier(_field(row, "corpus-id", "corpus_id"))
        grade = row["score"]
        if isinstance(grade, str):
            try:
                grade = int(grade)
            except ValueError as exc:
                raise ValueError("qrel score must be an integer") from exc
        if isinstance(grade, bool) or not isinstance(grade, int):
            raise ValueError("qrel score must be an integer")
        if query not in queries or document not in corpus:
            raise ValueError("qrel references an unknown native ID")
        judgments = qrels.setdefault(query, {})
        if document in judgments:
            raise ValueError("duplicate qrel pair")
        judgments[document] = grade
    if not corpus or not queries or not qrels:
        raise ValueError("external benchmark must contain corpus, queries and qrels")
    hashes = {
        name: digest(canonical_bytes(value))
        for name, value in (("corpus", corpus), ("queries", queries), ("qrels", qrels))
    }
    return ExternalBenchmark(provenance, corpus, queries, qrels, hashes)


def load_beir(directory: Path, provenance: ExternalProvenance) -> ExternalBenchmark:
    """Read the official JSONL/TSV layout, verifying expected local file hashes."""
    relative = ["corpus.jsonl", "queries.jsonl", f"qrels/{provenance.split}.tsv"]
    if any(name not in provenance.file_sha256 for name in relative):
        raise ValueError("all three input file checksums are required")
    base = directory.resolve()
    paths = []
    for name in relative:
        path = (base / name).resolve()
        if base not in path.parents:
            raise ValueError("input path escapes the dataset directory")
        if digest(path.read_bytes()) != provenance.file_sha256[name]:
            raise ValueError(f"checksum mismatch: {name}")
        paths.append(path)

    def jsonl(path: Path):
        with path.open(encoding="utf-8") as stream:
            for line in stream:
                if line.strip():
                    yield json.loads(line)

    with paths[2].open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream, delimiter="\t")
        if reader.fieldnames != ["query-id", "corpus-id", "score"]:
            raise ValueError("invalid BEIR qrels header")
        return adapt_rows(jsonl(paths[0]), jsonl(paths[1]), reader, provenance)


def evaluate_external(
    benchmark: ExternalBenchmark, results: Mapping[str, Mapping[str, float]],
    k_values: tuple[int, ...] = (1, 3, 5, 10), ignore_identical_ids: bool = True,
) -> dict:
    """Native-unit TREC-style metrics with linear nDCG gain and official qrel coverage.

    Additional MRR/hit metrics are diagnostic. The separate verification script
    checks controlled train-record rankings against pinned BEIR/CoIR evaluators.
    """
    if not k_values or len(set(k_values)) != len(k_values) or any(k <= 0 for k in k_values):
        raise ValueError("K values must be distinct positive integers")
    if set(results) - set(benchmark.evaluation_query_ids):
        raise ValueError("results contain queries outside the selected official split")
    per_query = {}
    for query in benchmark.evaluation_query_ids:
        scores = results.get(query, {})
        if any(doc not in benchmark.corpus or isinstance(score, bool)
               or not isinstance(score, (int, float)) or not math.isfinite(score)
               for doc, score in scores.items()):
            raise ValueError("invalid scored native retrieval unit")
        # TREC score ties use descending native document ID. Pilot metrics are separate.
        ordered = sorted(
            (doc for doc in scores if not (ignore_identical_ids and doc == query)),
            key=lambda doc: (scores[doc], doc), reverse=True,
        )
        judgments = benchmark.qrels[query]
        relevant = sum(value > 0 for value in judgments.values())
        metrics = {}
        for k in k_values:
            grades = [max(0, judgments.get(doc, 0)) for doc in ordered[:k]]
            positive = [index for index, grade in enumerate(grades, 1) if grade > 0]
            dcg = sum(grade / math.log2(index + 1) for index, grade in enumerate(grades, 1))
            ideal = sum(
                grade / math.log2(index + 1)
                for index, grade in enumerate(sorted(
                    (max(0, grade) for grade in judgments.values()), reverse=True
                )[:k], 1)
            )
            metrics.update({
                f"precision@{k}": len(positive) / k,
                f"recall@{k}": len(positive) / relevant if relevant else 0.0,
                f"ndcg@{k}": dcg / ideal if ideal else 0.0,
                f"map@{k}": sum(
                    seen / rank for seen, rank in enumerate(positive, 1)
                ) / relevant if relevant else 0.0,
                f"mrr@{k}": 1 / positive[0] if positive else 0.0,
                f"hit_rate@{k}": float(bool(positive)),
                f"all_required_evidence@{k}": None,
            })
        per_query[query] = metrics
    from src.evaluation.metrics import aggregate_query_metrics

    return {
        "protocol": "native-unit-trec-linear-v1",
        "retrieval_unit": benchmark.provenance.retrieval_unit,
        "split": benchmark.provenance.split, "per_query": per_query,
        "aggregate": {
            key: value.model_dump() for key, value in
            aggregate_query_metrics(per_query.values()).items()
        },
        "missing_result_queries": sorted(set(benchmark.qrels) - set(results)),
        "official_query_coverage_complete": set(benchmark.qrels) <= set(results),
        "zero_positive_qrel_queries": [
            query for query, grades in benchmark.qrels.items()
            if not any(v > 0 for v in grades.values())
        ],
        "ignore_identical_ids": ignore_identical_ids,
        "evidence_spans_available": False,
    }
