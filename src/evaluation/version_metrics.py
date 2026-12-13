"""Version diagnostics and label-based metrics for explicitly supplied fixtures."""
from collections.abc import Sequence

from src.generation.verified_qa import VerifiedAnswer
from src.retrieval.versioned import Scope, VersionResult


def version_metrics(
    selection: VersionResult, *, expected: Sequence[Scope],
    outdated: Sequence[bool] | None = None,
    answers: Sequence[VerifiedAnswer | None] = (),
    expected_answers: Sequence[str] | None = None,
) -> dict[str, float | None]:
    scopes = [group.scope for group in selection.groups]
    passages = [(group.scope, row) for group in selection.groups for row in group.results]
    if outdated is not None and len(outdated) != len(expected):
        raise ValueError("outdated labels must align with expected scopes")
    if expected_answers is not None and len(expected_answers) != len(expected):
        raise ValueError("answer labels must align with expected scopes")
    matched = scopes == list(expected)
    return {
        "version_selection_accuracy": float(matched),
        "version_retrieval_accuracy": (
            sum(scope in expected and all(row.get(k) == v
                for k, v in scope.model_dump().items()) for scope, row in passages)
            /len(passages) if passages else None
        ),
        "cross_version_contamination": (
            sum(any(row.get(k) != v for k, v in scope.model_dump().items())
                for scope, row in passages)/len(passages) if passages else None
        ),
        "outdated_evidence_label_agreement": (
            float(matched and [g.potentially_outdated for g in selection.groups] == list(outdated))
            if outdated is not None else None
        ),
        "version_answer_exact_match": (
            float(matched and [a.answer if a and a.decision == "full" else None for a in answers]
                  == list(expected_answers)) if expected_answers is not None else None
        ),
    }
