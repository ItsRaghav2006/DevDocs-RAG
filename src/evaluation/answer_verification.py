"""Offline verification of saved answers, with optional explicitly supplied claim labels."""
from __future__ import annotations

import argparse
import csv
from pathlib import Path
from typing import Literal

from pydantic import Field

from src.evaluation.research_index import canonical_bytes, digest
from src.generation.verification import verify_answer
from src.generation.verification_schemas import (
    STATUSES,
    ClaimStatus,
    VerificationModel,
    VerificationReport,
)


class SavedAnswer(VerificationModel):
    schema_version: Literal["1.0"] = "1.0"
    query_id: str = Field(min_length=1)
    split: Literal["dev", "test"] = "dev"
    answer: str
    question: str | None = None
    sources: list[dict]
    source_texts: dict[str, str] = Field(default_factory=dict)
    source_metadata: dict[str, dict] | None = None
    expected_statuses: dict[str, ClaimStatus] = Field(default_factory=dict)
    label_provenance: Literal["synthetic", "provisional", "human_reviewed"] | None = None


def claim_metrics(report: VerificationReport,
                  expected: dict[str, ClaimStatus] | None = None) -> dict:
    """Label agreement requires supplied labels; support rates are only diagnostics."""
    expected = expected or {}
    predicted = {item.claim.claim_id: item.status for item in report.claims}
    if set(expected)-predicted.keys():
        raise ValueError("gold claim IDs are not in this report")
    if any(status not in STATUSES for status in expected.values()):
        raise ValueError("invalid expected claim status")
    count = len(report.claims)
    confusion = {actual: {observed: 0 for observed in STATUSES} for actual in STATUSES}
    for key, actual in expected.items():
        confusion[actual][predicted[key]] += 1
    used = set(expected.values()) | {predicted[key] for key in expected}
    f1 = []
    for status in used:
        tp = confusion[status][status]
        fp = sum(confusion[other][status] for other in STATUSES if other != status)
        fn = sum(confusion[status][other] for other in STATUSES if other != status)
        f1.append(2*tp/(2*tp+fp+fn))
    return {
        "scope": "static_verification_diagnostics_and_optional_label_agreement",
        "claims": count, "labeled_claims": len(expected),
        "status_counts": {status: sum(s == status for s in predicted.values())
                          for status in STATUSES},
        "uncited_claim_rate": sum(not c.cited for c in report.claims)/count if count else None,
        "invalid_citation_rate": (sum(not c.valid for c in report.citations)/len(report.citations)
                                  if report.citations else None),
        "verified_source_rate": (sum(s.provenance == "verified" for s in report.sources)
                                 /len(report.sources) if report.sources else None),
        "label_accuracy": (sum(predicted[k] == v for k, v in expected.items())/len(expected)
                           if expected else None),
        "label_macro_f1": sum(f1)/len(f1) if f1 else None,
        "confusion_matrix": confusion,
    }


def evaluate_saved_answers(records: list[SavedAnswer], *, split: str = "dev",
                           authorize_held_out: bool = False) -> list[dict]:
    if split not in {"dev", "test"}:
        raise ValueError("split must be dev or test")
    if split == "test" and not authorize_held_out:
        raise ValueError("held-out verification requires explicit authorization")
    if len({row.query_id for row in records}) != len(records):
        raise ValueError("query IDs must be unique")
    results = []
    for row in records:
        if row.split != split:
            continue
        if row.expected_statuses and row.label_provenance is None:
            raise ValueError("labels require explicit provenance")
        report = verify_answer(row.answer, row.sources, question=row.question,
                               source_texts=row.source_texts, source_metadata=row.source_metadata)
        results.append({"query_id": row.query_id, "report": report.model_dump(mode="json"),
                        "metrics": claim_metrics(report, row.expected_statuses),
                        "label_provenance": row.label_provenance})
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--split", choices=("dev", "test"), default="dev")
    parser.add_argument("--authorize-held-out", action="store_true")
    args = parser.parse_args()
    if args.input.stat().st_size > 32*1024*1024:
        raise ValueError("saved-answer input exceeds the 32 MiB offline budget")
    payload = args.input.read_bytes()
    records = [SavedAnswer.model_validate_json(line)
               for line in payload.splitlines() if line.strip()]
    if len(records) > 1000:
        raise ValueError("saved-answer input exceeds 1000 records")
    results = evaluate_saved_answers(records, split=args.split,
                                     authorize_held_out=args.authorize_held_out)
    if not results:
        raise ValueError("selected split has no saved answers")
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / "verification.json").write_bytes(canonical_bytes({
        "schema_version": "1.0", "input_sha256": digest(payload), "split": args.split,
        "heuristic_not_factual_accuracy": True, "results": results,
    }))
    with (args.output / "claims.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["query_id", "claim_id", "status", "citations", "reasons"])
        for row in results:
            for item in row["report"]["claims"]:
                writer.writerow([row["query_id"], item["claim"]["claim_id"], item["status"],
                                 " ".join(item["claim"]["citation_markers"]),
                                 "; ".join(item["reasons"])])


if __name__ == "__main__":
    main()
