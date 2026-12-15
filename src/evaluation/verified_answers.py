"""Descriptive verified-QA exports and explicitly labeled fixture decision metrics."""
import csv
from pathlib import Path

from src.evaluation.research_index import canonical_bytes
from src.generation.verified_qa import VerifiedAnswer


def decision_metrics(results: dict[str, VerifiedAnswer], answerable: dict[str, bool]) -> dict:
    if set(answerable)-results.keys():
        raise ValueError("labels refer to missing results")
    positives = [key for key, value in answerable.items() if value]
    negatives = [key for key, value in answerable.items() if not value]
    return {
        "labeled_examples": len(answerable),
        "false_abstention_rate": sum(results[k].decision == "abstain" for k in positives)
        /len(positives) if positives else None,
        "false_acceptance_rate": sum(results[k].decision != "abstain" for k in negatives)
        /len(negatives) if negatives else None,
        "scope": "decision agreement with supplied labels, not semantic verification accuracy",
    }


def export_verified_answers(
    directory: Path, results: dict[str, VerifiedAnswer], *,
    version_diagnostics: dict | None = None,
) -> None:
    directory.mkdir(parents=True, exist_ok=False)
    (directory / "answers.json").write_bytes(canonical_bytes({
        "schema_version": "1.0", "results": {k: v.model_dump(mode="json")
                                              for k, v in results.items()},
        **({"version_diagnostics": version_diagnostics} if version_diagnostics is not None else {}),
    }))
    with (directory / "decisions.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["query_id", "decision", "model_calls", "wall_ms", "cpu_ms",
                         "support_rate", "citation_validity", "coverage_proxy", "corrections"])
        for key, value in results.items():
            m = value.metrics
            writer.writerow([key, value.decision, m["model_calls"], m["wall_ms"],
                             m["process_cpu_ms"], m["supported_claim_rate"],
                             m["citation_validity_rate"], m["answer_coverage_proxy"],
                             m["corrections_accepted"]])
