# Phase 7 executable code verification

The offline runner accepts a saved generated answer, cited passages and trusted
original document text. It passes the saved answer through the existing grounded
claim verifier, executes eligible snippets, and can send bounded failure reasons
to the existing correction pipeline. A correction must pass claim verification,
retain supported prose and satisfy the same execution tests. It has one retry
and keeps the number of code blocks and declared version pins fixed. Newly
introduced imports are rejected. If execution is requested and a snippet fails,
the final answer abstains and retains the diagnostic reports.

The production API has no execution endpoint or Docker access. The offline CLI
requires the operator to pass `--authorize-execution` for a specific saved answer.

```powershell
py -3.11 -m src.evaluation.executable_answers saved-answer.json verification.json --authorize-execution
```

Add `--correct-with-local-ollama` to allow one correction with the existing
`qwen2.5:3b` model on localhost. The output path must be new. The input fields
are `question`, `answer`, `sources` and optional `source_texts`, `checks`,
`requirements`, `scope` and `version_package`. Checks use 1-based code block
numbers. For example, a check can be
`{"1":{"stdout":"42\n"}}` or
`{"1":{"endpoint":{"app":"app","path":"/answer","status":200,"json_body":{"answer":42}}}}`.
The ASGI client issues an in-process GET and compares its status and JSON body.
It currently supports neither application lifespan nor other HTTP methods.

Python and FastAPI fences are supported. AST analysis detects imports, dynamic
operations barred by the eligibility policy, syntax trouble and obvious
placeholders. Missing or unknown imports and dependency mismatches are reported.
Optional `# requires: package==version` declarations and the fixture's
`requirements` use exact installed versions. A supplied documentation scope must
match the source metadata and include an explicit package version pin. This
allows the operator to map documentation releases to package versions without
assuming their version strings or compatibility rules are identical.

## Isolation and threat model

Treat snippets, source documents, model output and diagnosis text as untrusted
data. The service reads no execution instructions from retrieved documents.
The offline runner requires a trusted existing Linux image via a local Docker
socket, rejects image-declared volumes and pins the image ID. It uses `--pull never`.
It inspects the container before attaching stdin. Each block gets a disposable
container with networking disabled, user/group 65534, read-only root, no binds or
volumes, no Docker socket, private cgroup namespace, no shared IPC, no added
devices, all capabilities dropped, no-new-privileges and default seccomp.
The process starts with a cleared environment. Trusted bootstrap checks effective
kernel settings before accepting code. Failure to establish the controls yields
an unavailable result.

Limits are half a CPU, 256 MiB memory with no extra swap allocation, 32 processes,
64 open file descriptors, disabled file writes via the file-size limit, bounded
stdio and a default five-second attached-process deadline. Input travels over
stdin. Docker logging is disabled. The host independently bounds the attached
output and force-removes its exact container on every exit, including timeouts.
A cleanup error stops the run and identifies the container. Docker control
operations have separate bounded waits, so management overhead is included in
wall time but can extend beyond the snippet deadline.

Docker and the local image are part of the trusted computing base. The
container shares a kernel with its Docker host or VM. AST filtering cannot
prove safe behavior, and a container is not an absolute boundary against kernel
or runtime vulnerabilities. Use an image free of private material. Snippets
can read image content and have access to Linux pseudo-files within their
isolation boundary. The worker reports measured process CPU and peak RSS when
it exits normally. Abrupt termination can omit both.

## Reports and tests

JSON output includes per-block status, reason, imports, version pins, image ID,
isolation measurements, wall time, process CPU and peak RSS when available,
plus claim and correction reports. Functional check pass rate uses blocks with
operator-supplied stdout or endpoint checks. Verification coverage is the share
of extracted blocks that pass. Correction success is the accepted share of
attempted corrections. Success is behavior observed on these inputs and checks.
It provides no general guarantee about semantic correctness or safety.

```powershell
$env:PHASE7_DOCKER_TESTS = '1'
py -3.11 -m pytest tests/test_executable_answers.py -q
Remove-Item Env:PHASE7_DOCKER_TESTS
```

The standalone Docker checks require explicit opt-in because the backend test
container does not receive a Docker socket. Trusted isolation probes bypass AST
filtering and exercise the root write and network boundary directly.

The initial live sandbox assertion used the existing DevDocs image and passed
all 11 bootstrap checks. Its wall time including Docker control operations
was 3.98 s. The worker reported 665.27 ms CPU and 27,272 KiB peak RSS. This
single measurement includes interpreter startup and serves as a smoke check.
The end-to-end correction fixture uses real disposable containers and a
deterministic provider response. It observes a wrong output, reverifies the
cited replacement and executes the same output check again. Live model
correction was outside this measurement.

The targeted suite passed 22 tests in 39.58 s, including all 11 tests that
require a local Docker socket. The offline Linux backend suite passed 423 tests
in 10.42 s, with those same 11 opt-in tests skipped and two third-party
deprecation warnings. Ruff and staged Git whitespace checks passed.

## Security-remediation image tests

To test a patched local image without retagging production, set
`PHASE7_DOCKER_IMAGE=devdocs-phase10-security:validated` and
`PHASE7_FASTAPI_VERSION=0.133.0` alongside `PHASE7_DOCKER_TESTS=1`.
The optional image/version overrides are test-only; all isolation, strict version
checks and cleanup assertions remain enabled. Production API execution remains
unavailable. See [final security validation](phase10-security-final.md).
