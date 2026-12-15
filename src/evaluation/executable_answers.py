"""Explicitly authorized offline execution and optional grounded correction for saved answers."""
from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from time import perf_counter

from pydantic import Field

from src.evaluation.code_analysis import analyze, code_blocks
from src.evaluation.code_sandbox import EndpointCheck, SandboxCleanupError, run_sandbox
from src.generation.ollama import OllamaProvider
from src.generation.verification_schemas import VerificationModel
from src.generation.verified_qa import DecisionPolicy, run_verified_qa
from src.retrieval.versioned import Scope, claim_in_version


class FunctionalCheck(VerificationModel):
    stdout: str | None = Field(default=None, max_length=8192)
    endpoint: EndpointCheck | None = None


class SavedCodeAnswer(VerificationModel):
    question: str = Field(min_length=1, max_length=10_000)
    answer: str = Field(max_length=20_000)
    sources: list[dict] = Field(max_length=50)
    source_texts: dict[str, str] = Field(default_factory=dict)
    checks: dict[int, FunctionalCheck] = Field(default_factory=dict)
    requirements: dict[str, str] = Field(default_factory=dict)
    scope: Scope | None = None
    # Documentation edition numbers and package versions may differ.
    version_package: str = Field(default="fastapi", pattern=r"^[a-z0-9_-]+$")


def executable_answer(
    fixture: SavedCodeAnswer, *, authorized: bool = False,
    correction: Callable[..., str] | None = None, timeout: float = 5,
) -> dict:
    initial = code_blocks(fixture.answer)
    if len(initial) > 4 or any(key not in range(1, len(initial)+1) for key in fixture.checks):
        raise ValueError("expected at most four code blocks and checks for existing block numbers")
    requirements = dict(fixture.requirements)
    if fixture.scope is not None:
        if any(any(row.get(k) != v for k, v in fixture.scope.model_dump().items())
               for row in fixture.sources):
            raise ValueError("sources outside the requested documentation edition")
        if fixture.version_package not in requirements:
            raise ValueError("versioned examples require an explicit package version pin")
    original_imports = [set(analyze(block)[2]) for block in initial]
    original_pins = [analyze(block)[3] for block in initial]
    runs = []
    cleanup_errors = []

    def feedback(answer: str, deadline: float) -> list[str]:
        blocks = code_blocks(answer)
        attempt = {"answer_sha256": hashlib.sha256(answer.encode()).hexdigest(), "blocks": []}
        runs.append(attempt)
        if not blocks or len(blocks) != len(initial):
            attempt["reason"] = "code_block_count_changed_or_empty"
            return [attempt["reason"]]
        failures = []
        for i, block in enumerate(blocks):
            status, reason, imports, pins = analyze(block)
            check = fixture.checks.get(i+1, FunctionalCheck())
            functional_check = check.stdout is not None or check.endpoint is not None
            record = {"block": i+1, "language": block.language, "imports": imports,
                      "requirements": {**requirements, **original_pins[i]},
                      "has_functional_check": functional_check}
            if status == "eligible":
                incompatible = any(k in requirements and v != requirements[k]
                                   for k, v in pins.items())
                if (not set(imports) <= original_imports[i] or pins != original_pins[i]
                        or incompatible):
                    status, reason = "dependency_unavailable", "dependency_or_version_change"
                elif (remaining := deadline-perf_counter()) <= 0:
                    status, reason = "timeout", "verification_budget_expired"
                else:
                    try:
                        result = run_sandbox({
                            "code": block.code, "imports": imports,
                            "requirements": record["requirements"], "expected_stdout": check.stdout,
                            "endpoint": check.endpoint.model_dump() if check.endpoint else None,
                        }, authorized=authorized, timeout=min(timeout, remaining))
                    except SandboxCleanupError as error:
                        cleanup_errors.append(error)
                        raise
                    record.update(result)
                    status, reason = result["status"], result["reason"]
            record.update(status=status, reason=reason)
            attempt["blocks"].append(record)
            if status != "passed":
                failures.append(f"block {i+1}: {status}: {reason}")
        return failures

    calls = 0
    def generate(prompt: str, *, deadline: float) -> str:
        nonlocal calls
        calls += 1
        if calls == 1:
            return fixture.answer
        if correction is None:
            raise RuntimeError("correction provider unavailable")
        return correction(prompt, deadline=deadline)

    verified = run_verified_qa(
        fixture.question, lambda: fixture.sources, generate,
        source_texts=fixture.source_texts,
        policy=DecisionPolicy(max_corrections=int(authorized and correction is not None),
                              timeout_seconds=180, allow_partial=False),
        execution_feedback=feedback,
        claim_scope=(lambda value: claim_in_version(value, fixture.scope))
        if fixture.scope is not None else None,
    )
    if cleanup_errors:
        raise cleanup_errors[0]
    final = runs[-1]["blocks"] if runs else []
    statuses = Counter(item["status"] for item in final)
    executed = [b for b in final if "image_id" in b
                and b["status"] in {"passed", "failed", "timeout"}]
    checks = [item for item in final if item["has_functional_check"]]
    corrections = verified.corrections
    metrics = {
        "status_counts": dict(statuses),
        "execution_success": sum(b["status"] == "passed" for b in executed)/len(executed)
        if executed else None,
        "functional_check_pass_rate": sum(b["status"] == "passed" for b in checks)/len(checks)
        if checks else None,
        "verification_coverage": statuses["passed"]/len(initial) if initial else None,
        "correction_success": sum(a.accepted for a in corrections)/len(corrections)
        if corrections else None,
    }
    return {"schema_version": "1.0", "authorized": authorized,
            "execution_status": "reported" if runs else "not_run_static_verification_gate",
            "answer": verified.model_dump(mode="json"), "executions": runs, "metrics": metrics}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--authorize-execution", action="store_true")
    parser.add_argument("--correct-with-local-ollama", action="store_true")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("output already exists")
    if args.correct_with_local_ollama and not args.authorize_execution:
        parser.error("correction requires execution authorization")
    with args.input.open("rb") as stream:
        payload = stream.read(8*1024**2+1)
    if len(payload) > 8*1024**2:
        parser.error("input exceeds 8 MiB")
    fixture = SavedCodeAnswer.model_validate_json(payload)
    correction = (OllamaProvider("http://localhost:11434", "qwen2.5:3b", 60).generate
                  if args.correct_with_local_ollama else None)
    result = executable_answer(fixture, authorized=args.authorize_execution, correction=correction)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2)


if __name__ == "__main__":
    main()
