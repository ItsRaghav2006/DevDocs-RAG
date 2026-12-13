"""Claim metric definitions and saved-answer exports use manually checked fixtures."""
import json
import sys

import pytest

from src.evaluation.answer_verification import (
    SavedAnswer,
    claim_metrics,
    evaluate_saved_answers,
    main,
)
from src.generation.grounded import REFUSAL
from src.generation.verification import verify_answer


def record(**updates):
    return SavedAnswer(query_id=updates.pop("query_id", "q1"),
                       answer=updates.pop("answer", "A fact without citation."),
                       sources=updates.pop("sources", []), **updates)


def test_hand_calculated_claim_label_metrics_and_unlabeled_rates():
    report = verify_answer("First fact. Second fact.", [])
    first, second = [c.claim.claim_id for c in report.claims]
    metrics = claim_metrics(report, {first: "supported", second: "unsupported"})
    assert metrics["uncited_claim_rate"] == 1
    assert metrics["invalid_citation_rate"] is None
    assert metrics["label_accuracy"] == .5
    # supported F1=0, unsupported TP=1, FP=1, FN=0: F1=2/3; macro mean=1/3.
    assert metrics["label_macro_f1"] == pytest.approx(1/3)
    assert metrics["confusion_matrix"]["supported"]["unsupported"] == 1
    assert claim_metrics(report)["label_accuracy"] is None
    assert claim_metrics(report)["labeled_claims"] == 0


def test_partial_gold_coverage_unknown_labels_and_empty_claim_denominators():
    report = verify_answer("First fact. Second fact.", [])
    key = report.claims[0].claim.claim_id
    assert claim_metrics(report, {key: "unsupported"})["label_accuracy"] == 1
    with pytest.raises(ValueError, match="gold claim IDs"):
        claim_metrics(report, {"invented": "supported"})
    with pytest.raises(ValueError, match="expected claim status"):
        claim_metrics(report, {key: "wrong"})
    metrics = claim_metrics(verify_answer(REFUSAL, []))
    assert metrics["uncited_claim_rate"] is None
    assert metrics["label_macro_f1"] is None


def test_invalid_citation_rate_counts_distinct_markers_not_repetitions():
    report = verify_answer("Fact. [S2] [S2] [s1]", [])
    assert len(report.citations) == 2
    assert claim_metrics(report)["invalid_citation_rate"] == 1


def test_split_selection_defaults_and_held_out_authorization():
    records = [record(), record(query_id="held-out", split="test")]
    assert [row["query_id"] for row in evaluate_saved_answers(records)] == ["q1"]
    with pytest.raises(ValueError, match="explicit authorization"):
        evaluate_saved_answers(records, split="test")
    # Synthetic records only; this does not load or evaluate the pilot held-out split.
    assert evaluate_saved_answers(records, split="test", authorize_held_out=True)[0][
        "query_id"] == "held-out"
    with pytest.raises(ValueError, match="unique"):
        evaluate_saved_answers([record(), record()])


def test_labels_require_provenance_and_are_never_created_automatically():
    row = record()
    report = verify_answer(row.answer, row.sources)
    row.expected_statuses = {report.claims[0].claim.claim_id: "unsupported"}
    with pytest.raises(ValueError, match="explicit provenance"):
        evaluate_saved_answers([row])
    row.label_provenance = "synthetic"
    result = evaluate_saved_answers([row])[0]
    assert result["metrics"]["label_accuracy"] == 1
    assert result["label_provenance"] == "synthetic"


def test_offline_cli_exports_json_csv_and_refuses_overwrite(tmp_path, monkeypatch):
    payload = tmp_path / "answers.jsonl"
    payload.write_text(record().model_dump_json()+"\n", encoding="utf-8")
    output = tmp_path / "verification"
    monkeypatch.setattr(sys, "argv", ["verify", "--input", str(payload), "--output", str(output)])
    main()
    result = json.loads((output / "verification.json").read_text(encoding="utf-8"))
    assert result["schema_version"] == "1.0" and result["split"] == "dev"
    assert result["heuristic_not_factual_accuracy"] is True
    assert result["results"][0]["metrics"]["label_accuracy"] is None
    assert (output / "claims.csv").read_text(encoding="utf-8").startswith("query_id,claim_id")
    with pytest.raises(FileExistsError):
        main()


def test_cli_empty_split_does_not_create_output(tmp_path, monkeypatch):
    payload = tmp_path / "answers.jsonl"
    payload.write_text(record(split="test").model_dump_json()+"\n", encoding="utf-8")
    output = tmp_path / "verification"
    monkeypatch.setattr(sys, "argv", ["verify", "--input", str(payload), "--output", str(output)])
    with pytest.raises(ValueError, match="no saved answers"):
        main()
    assert not output.exists()
