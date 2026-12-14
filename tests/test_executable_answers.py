"""Synthetic code, correction and independent Docker enforcement checks."""
import hashlib
import os
from functools import partial
from unittest.mock import Mock

import pytest

from src.evaluation.code_analysis import CodeBlock, analyze, code_blocks
from src.evaluation.code_sandbox import _docker, run_sandbox
from src.evaluation.executable_answers import FunctionalCheck, SavedCodeAnswer, executable_answer


@pytest.fixture(autouse=True)
def selected_sandbox_image(monkeypatch):
    """Allow an explicitly selected local test image without changing production tags."""
    image = os.environ.get("PHASE7_DOCKER_IMAGE")
    if image:
        selected = partial(run_sandbox, image=image)
        monkeypatch.setattr(__import__(__name__, fromlist=["run_sandbox"]),
                            "run_sandbox", selected)
        monkeypatch.setattr("src.evaluation.executable_answers.run_sandbox", selected)


FASTAPI_FIXTURE_VERSION = os.environ.get("PHASE7_FASTAPI_VERSION", "0.133.0")

APP = (
    "from fastapi import FastAPI\napp = FastAPI()\n\n"
    "@app.get('/answer')\ndef answer():\n    return {'answer': 42}"
)


def cited(code):
    return "```python\n"+code+"\n```\n[S1]"


def fixture(code, *, alternative=None):
    text = cited(code) + ("\n\n"+cited(alternative) if alternative else "")
    row = {"chunk_id": "c", "doc_id": "d", "source": "fixture.md", "score": 1, "text": text,
           "source_start_char": 0, "source_end_char": len(text),
           "source_sha256": hashlib.sha256(text.encode()).hexdigest()}
    return SavedCodeAnswer(question="Return the example output.", answer=cited(code), sources=[row],
                           source_texts={"d": text},
                           checks={1: FunctionalCheck(stdout="42\n")})


@pytest.mark.parametrize(("language", "code", "status"), [
    ("bash", "echo 42", "unsupported"),
    ("python", "def incomplete(): ...", "unsupported"),
    ("python", "def broken(", "unsupported"),
    ("python", "import socket", "unsafe"),
    ("python", "open('/tmp/example')", "unsafe"),
    ("python", "import unrelated_fixture_dependency", "dependency_unavailable"),
    ("python", APP, "eligible"),
])
def test_eligibility(language, code, status):
    assert analyze(CodeBlock("id", language, code))[0] == status


def test_extract_language_and_pin():
    block, = code_blocks("~~~fastapi\n# requires: fastapi==0.128.0\n"+APP+"\n~~~\n[S1]")
    assert block.language == "fastapi"
    assert analyze(block)[2:] == (["fastapi"], {"fastapi": "0.128.0"})


def test_unauthorized_path_never_invokes_docker(monkeypatch):
    docker = Mock(side_effect=AssertionError("Docker called without authorization"))
    monkeypatch.setattr("src.evaluation.code_sandbox._docker", docker)
    result = executable_answer(fixture("print(42)"))
    assert result["answer"]["decision"] == "abstain"
    assert result["executions"][0]["blocks"][0]["reason"] == (
        "explicit_execution_authorization_required")
    docker.assert_not_called()


def test_correction_reverifies_claims_and_checks_same_contract(monkeypatch):
    runner = Mock(side_effect=[{"status": "failed", "reason": "stdout_expectation_mismatch"},
                               {"status": "passed", "reason": "checks_passed"}])
    monkeypatch.setattr("src.evaluation.executable_answers.run_sandbox", runner)
    provider = Mock(return_value=cited("print(42)"))
    result = executable_answer(fixture("print(41)", alternative="print(42)"),
                               authorized=True, correction=provider)
    assert result["answer"]["decision"] == "full"
    assert result["metrics"]["correction_success"] == 1
    assert runner.call_count == 2
    assert all(call.args[0]["expected_stdout"] == "42\n" for call in runner.call_args_list)
    assert "stdout_expectation_mismatch" in provider.call_args.args[0]


def test_correction_cannot_introduce_dependencies(monkeypatch):
    runner = Mock(return_value={"status": "failed", "reason": "stdout_expectation_mismatch"})
    monkeypatch.setattr("src.evaluation.executable_answers.run_sandbox", runner)
    revised = "import math\nprint(math.floor(42.1))"
    result = executable_answer(fixture("print(41)", alternative=revised), authorized=True,
                               correction=Mock(return_value=cited(revised)))
    assert result["answer"]["decision"] == "abstain"
    assert result["executions"][-1]["blocks"][0]["reason"] == "dependency_or_version_change"
    assert runner.call_count == 1


@pytest.mark.skipif(os.environ.get("PHASE7_DOCKER_TESTS") != "1",
                    reason="explicit local Docker execution test opt-in")
@pytest.mark.parametrize(("code", "options", "expected"), [
    (APP, {"imports": ["fastapi"], "requirements": {"fastapi": FASTAPI_FIXTURE_VERSION},
           "endpoint": {"app": "app", "path": "/answer", "status": 200,
                        "json_body": {"answer": 42}}}, ("passed", None)),
    (APP, {"requirements": {"fastapi": "0.0.0"}}, ("dependency_unavailable", None)),
    ("from fastapi import FastAPI\nFastAPI().missing_fixture_method()", {},
     ("failed", "AttributeError")),
    ("print(42)", {"requirements": {"missing-phase-seven-fixture": "1.0"}},
     ("dependency_unavailable", "required_package_missing")),
    ("print(41)", {"expected_stdout": "42\n"}, ("failed", "stdout_expectation_mismatch")),
    ("print('x'*9000)", {}, ("failed", "output_limit")),
    ("assert False", {}, ("failed", "AssertionError")),
    ("a = bytearray(300*1024*1024)", {}, ("failed", "memory_limit")),
    ("while True: pass", {}, ("timeout", "execution_deadline")),
    # Trusted probes bypass AST filtering and exercise the actual isolation boundary.
    ("import errno, socket\n"
     "try:\n    open('/phase7-probe', 'w')\n"
     "except OSError as e:\n    assert e.errno in (errno.EROFS, errno.EACCES)\n"
     "else:\n    assert False\n"
     "with socket.socket() as sock:\n"
     "    sock.settimeout(0.5)\n"
     "    try:\n        sock.connect(('192.0.2.1', 80))\n"
     "    except OSError as e:\n        assert e.errno == errno.ENETUNREACH\n"
     "    else:\n        assert False",
     {}, ("passed", None)),
])
def test_real_sandbox(code, options, expected):
    before = _docker("ps", "-a", "--filter", "name=devdocs-code-", "--format", "{{.Names}}")
    payload = {"code": code, "requirements": {}, "imports": [], **options}
    result = run_sandbox(payload, timeout=5, authorized=True)
    assert result["status"] == expected[0], result
    if expected[1]:
        assert result["reason"] == expected[1], result
    if result["status"] == "passed":
        assert all(result["isolation"].values())
    after = _docker("ps", "-a", "--filter", "name=devdocs-code-", "--format", "{{.Names}}")
    assert after == before


@pytest.mark.skipif(os.environ.get("PHASE7_DOCKER_TESTS") != "1",
                    reason="explicit local Docker execution test opt-in")
def test_real_execution_and_mocked_grounded_correction():
    result = executable_answer(fixture("print(41)", alternative="print(42)"),
                               authorized=True, correction=Mock(return_value=cited("print(42)")))
    first, second = result["executions"]
    assert first["blocks"][0]["reason"] == "stdout_expectation_mismatch"
    assert second["blocks"][0]["status"] == "passed"
    assert result["answer"]["decision"] == "full"
