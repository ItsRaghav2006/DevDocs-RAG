# v1.1.0 final manual acceptance

Prepared 2026-12-15. Baseline: `release/v1.1.0` at
`52701ca972de7a5b1875eb8e1ff51d5b215ffd07`. The maintainer completed manual acceptance on this baseline. The [follow-up report](final-release-verification.md) records the fixes and verification on its descendant.
No dependency remediation, feature work or CI change is requested here.

## Acceptance decision and security scope

Target: a trusted-local, single-process application. There is no authentication,
public-cloud hardening or multi-tenant isolation. Keep the API and Vite on loopback.
Do not upload sensitive/untrusted data from other users or expose the ports remotely.

The final reviewed scan contains 47 HIGH OS package/advisory pairs (11 distinct
HIGH IDs), other OS findings, and one CRITICAL plus eight other pip-vendored findings.
They are **not fixed or waived**. The [final security report](phase10-security-final.md)
and [complete sanitized inventory](security-validation-summary.json) remain authoritative.

| Findings | Applicability and release impact |
| --- | --- |
| Privileged mount/nsenter, pathname ACL operations | Local privileged helper preconditions; no such API workflow. Keep privileged mode, extra capabilities and shell endpoints disabled |
| SQLite FTS5/session processing | No SQLite KB store/database-upload workflow; reassess before adding one |
| infocmp, systemd-homed, Perl archive processing | Not application request-processing paths; do not invoke these tools on untrusted input |
| pip-vendored CRITICAL certificate store and installer/cache components | Shipped code, not a false positive. API does not invoke pip. Validated setup was offline/hash-verified. Do not treat arbitrary networked installs/builds as covered by that validation |
| MEDIUM/LOW/UNKNOWN records | No blanket acceptance; retain the inventory for deployment-specific review and vendor updates |

**Genuine approval gates:** maintainer acceptance of residual image risks; manual
acceptance of the actual application; explicit publication approval. A production
rebuild/rescan/deployment needs separate authorization before calling the live service
patched. Ownership confirmation is required before an Apache-2.0 grant.

**Documented limitations:** Windows OpenMP conflict, single-process storage,
no OCR/authentication, heuristic verification, preliminary benchmark labels, and
resource-dependent local inference. These are not failing tests. A live standard
and verified Ask check remains outstanding; do it below if RAM permits and record
otherwise. Do not present mocked screenshots or prior live results as new inference.

The optional CPU-install CI change is deferred: no hosted failure currently proves
it necessary. Existing CI remains unchanged. Its actual status must be checked after
an approved push; do not assume local tests establish hosted success.

## Exact safe local launch: copied storage only

These PowerShell commands are for the maintainer to run during acceptance. They
have not been executed as part of this preparation. No image build, pull, package
installation or model download is included. Use existing Node.js 24 dependencies.

1. Docker Desktop must already be available. If stopped, starting it can resume
   unrelated restart-policy containers. Review that side effect before manually
   starting it (`docker desktop start`); do not stop unrelated services to obtain RAM.
2. Ensure no API/indexer or other writer is changing `data/kbs`, `data/index` or
   `data/processed` while making the copy. Abort rather than stopping a service
   automatically. Also abort if existing jobs are queued/processing.
3. Use sufficient free disk for copies. Do not use the real data directories as
   writable mounts. The Hugging Face cache alone is shared, read-only.

```powershell
Set-Location D:\DevDocs_RAG
if ((git branch --show-current) -ne 'release/v1.1.0') { throw 'Wrong branch' }
git merge-base --is-ancestor 52701ca972de7a5b1875eb8e1ff51d5b215ffd07 HEAD
if ($LASTEXITCODE -ne 0) { throw 'Unexpected release history' }
docker info
if ($LASTEXITCODE -ne 0) { throw 'Docker is unavailable; stop here' }

$image = 'devdocs-phase10-security:validated'
$expectedImage = 'sha256:d4adfff547395d9e96e9175556f6f782b697a390c743acc5594e55f702d27f8c'
$imageId = docker image inspect $image --format '{{.Id}}'
if ($LASTEXITCODE -ne 0 -or $imageId -ne $expectedImage) { throw 'Expected local image unavailable; do not pull/rebuild' }
docker volume inspect devdocs_rag_huggingface_cache
if ($LASTEXITCODE -ne 0) { throw 'Existing model cache unavailable' }
if (Get-NetTCPConnection -LocalPort 18000 -State Listen -ErrorAction SilentlyContinue) { throw 'Port 18000 occupied' }

$root = (Get-Location).Path
$stamp = (Get-Date -Format 'yyyyMMdd-HHmmss') + '-' + [guid]::NewGuid().ToString('N').Substring(0, 6)
$acceptRoot = Join-Path $root "data/research/manual-acceptance-$stamp"
$container = "devdocs-manual-$stamp"
if (Test-Path -LiteralPath $acceptRoot) { throw 'Acceptance directory already exists' }

foreach ($kb in Get-ChildItem -LiteralPath "$root/data/kbs" -Directory) {
    $jobs = Join-Path $kb.FullName 'jobs'
    if (Test-Path -LiteralPath $jobs) {
        foreach ($file in Get-ChildItem -LiteralPath $jobs -Filter '*.json' -File) {
            $job = Get-Content -LiteralPath $file.FullName -Raw | ConvertFrom-Json
            if ($job.status -in @('queued', 'processing')) { throw 'Active source jobs; stop before copying' }
        }
    }
}

New-Item -ItemType Directory -Path $acceptRoot -ErrorAction Stop | Out-Null
foreach ($name in @('kbs', 'index', 'processed')) {
    $source = Join-Path "$root/data" $name
    if (-not (Test-Path -LiteralPath $source)) { throw "Missing source: $name" }
    $links = Get-ChildItem -LiteralPath $source -Recurse -Force -Attributes ReparsePoint
    if ($links) { throw "Review links in $name before copying" }
    $destination = Join-Path $acceptRoot $name
    New-Item -ItemType Directory -Path $destination -ErrorAction Stop | Out-Null
    Get-ChildItem -LiteralPath $source -Force | Copy-Item -Destination $destination -Recurse -ErrorAction Stop
}

# Retain these values for the second terminal and cleanup.
@{ container = $container; copyRoot = $acceptRoot; image = $imageId } |
    ConvertTo-Json | Set-Content -LiteralPath "$acceptRoot/session.json" -Encoding utf8

$dockerArgs = @(
    'run', '--detach', '--pull', 'never', '--name', $container,
    '--publish', '127.0.0.1:18000:8000', '--memory', '3g', '--cpus', '2',
    '--env', 'KB_ROOT=/acceptance/kbs',
    '--env', 'VECTOR_INDEX_DIR=/acceptance/index',
    '--env', 'PROCESSED_CHUNKS_PATH=/acceptance/processed/fastapi_chunks.jsonl',
    '--env', 'HF_HOME=/root/.cache/huggingface',
    '--env', 'HF_HUB_OFFLINE=1', '--env', 'TRANSFORMERS_OFFLINE=1',
    '--env', 'OLLAMA_BASE_URL=http://host.docker.internal:11434',
    '--env', 'LLM_MODEL=qwen2.5:3b', '--env', 'DEVDOCS_LAB_DIR=/lab',
    '--env', 'CORS_ALLOWED_ORIGINS=http://localhost:5173',
    '--mount', "type=bind,source=$acceptRoot/kbs,target=/acceptance/kbs",
    '--mount', "type=bind,source=$acceptRoot/index,target=/acceptance/index,readonly",
    '--mount', "type=bind,source=$acceptRoot/processed,target=/acceptance/processed,readonly",
    '--mount', "type=bind,source=$root/src,target=/app/src,readonly",
    '--mount', "type=bind,source=$root/benchmarks/lab-preview,target=/lab,readonly",
    '--mount', 'type=volume,source=devdocs_rag_huggingface_cache,target=/root/.cache/huggingface,readonly',
    $image, 'python', '-m', 'uvicorn', 'src.api.main:app', '--host', '0.0.0.0', '--port', '8000'
)
docker @dockerArgs
if ($LASTEXITCODE -ne 0) { throw 'Acceptance container did not start; inspect before proceeding' }
Start-Sleep -Seconds 3
Invoke-RestMethod http://127.0.0.1:18000/health
Invoke-RestMethod http://127.0.0.1:18000/config
docker port $container
```

Expect liveness `healthy`, provider `ollama`, and only `127.0.0.1:18000` published.
A health response does not prove index or model readiness. Missing cached models
must produce an explicit error, not trigger a download: offline flags are enabled.
The image includes test tools and is the validated acceptance image, not a new
production deployment. It loads the current release source via a read-only bind
so it includes the manual acceptance fixes. Startup recovery writes to the copied KB store.

In a **second PowerShell terminal**:

```powershell
Set-Location D:\DevDocs_RAG\ui
if (-not (Test-Path node_modules)) { throw 'Existing frontend dependencies unavailable; do not install automatically' }
if (Get-NetTCPConnection -LocalPort 5173 -State Listen -ErrorAction SilentlyContinue) { throw 'Port 5173 occupied; do not stop an unrelated process' }
$env:VITE_API_BASE_URL = 'http://127.0.0.1:18000'
npm.cmd run dev -- --host localhost --port 5173 --strictPort
```

Open `http://localhost:5173`. Swagger is `http://127.0.0.1:18000/docs`.
Use only these acceptance URLs, not an existing port-8000 production frontend/API.
No Ollama download command is needed. Confirm the existing 3B model is available;
if it is not, record the limitation. Do not change another service/model to free RAM.

## Page-by-page acceptance record

Record browser/viewport, RAM, API image ID, dates, timings, errors and screenshots
locally under the acceptance directory. Mark each item Pass, Fail or Not tested;
never infer a pass from the previous automated suites.

| Page | Manual checks |
| --- | --- |
| Dashboard | API status; copied KB/document counts; navigation actions; refresh/error recovery; no invented live metrics |
| Knowledge Bases | Existing copied inventory; create a uniquely named **acceptance-only** KB; reject duplicate name/ID; inspect snapshots; built-in deletion protection; delete only the newly created acceptance KB at the end |
| Documents | Select the acceptance-only KB; upload small TXT/MD/text PDF/DOCX fixtures; job progress through Ready; duplicate-file rejection; invalid extension; rapid KB switching and Refresh; delete acceptance uploads; ensure no stale rows/loading lock |
| Search | Select an indexed copied KB read-only; known passage; ranked text/source cards; vector/hybrid selection; diagnostics replay; missing-index state on a new empty acceptance KB; no cross-KB results |
| AI Chat: Standard | One known-answer question if RAM permits; valid `[S1]` mapping; safe Markdown/code; expanded/collapsed sources; long conversation scrolling; composer remains unobscured; pending submission disabled; timeout/error/unanswerable state |
| AI Chat: Verified/versioned | Inspect claim/provenance report; actual full/partial/abstain decision; missing provenance must not be fabricated; compare separate edition citation numbering; use only acceptance-created snapshots for writes; record whether answer is live or fixture-derived |
| Evaluation Lab | Bundled report loads; preliminary/dev labels; metric switches; missing metrics shown as unavailable; export JSON works; incompatible comparisons warned if richer local reports are provided; no experiment-execution button |
| Settings | Effective API URL is 127.0.0.1:18000; provider from `/config` is Ollama; metadata vs editable browser defaults distinguished; validation works; Swagger link and reload persistence of browser defaults |
| Shared layout | Sidebar/header navigation; Ctrl+K focuses Search; Help opens correct Swagger; keyboard focus and citation activation; desktop, tablet and 320x480 Chat; no clipped composer or horizontal page overflow |

For live Chat, avoid concurrent retrieval/indexing/generation. Record free RAM
before and after. If headroom is insufficient, mark **Not tested: RAM**, not pass.
Verified mode can legitimately abstain on correct paraphrases or missing provenance;
that is distinct from an endpoint failure. Never execute generated code through the
API: executable verification is an explicit offline operator workflow.

An optional persistence check may restart **only `$container`**, because it uses
copies. Record acceptance KB/document/job identifiers first. Do not restart an
existing production API. Confirm copied records persist after `docker restart $container`.

Cleanup in the first terminal (after verifying the saved name is your test container):

```powershell
docker inspect $container --format '{{.Name}} {{.Config.Image}}'
# Only after confirming this is the newly created devdocs-manual-* container:
docker stop $container
docker rm $container
```

Stop the acceptance Vite terminal with Ctrl+C and remove its process-only API override
with `Remove-Item Env:VITE_API_BASE_URL`. Preserve the copied folder and evidence for
review. No volume deletion, original-data deletion or shared-image removal is needed.

## Final README and screenshot review

- [ ] Local/trusted-machine limits, loopback binding, single API process and no authentication are prominent.
- [ ] No cloud/production security, semantic correctness or research-superiority claims.
- [ ] Quick-start vs **already-patched acceptance image** instructions are distinct.
- [ ] Windows uses npm.cmd; Docker is the supported native-inference workaround.
- [ ] README links, eight Mermaid diagrams and BrowserRouter fallback instructions render correctly on GitHub.
- [ ] All ten genuine PNGs are present; desktop/mobile dimensions and captions are accurate.
- [ ] Chat/vector diagnostic fixtures are labeled; screenshots are not presented as fresh live-model evidence.
- [ ] No personal paths, private documents, secrets or debug overlays in screenshots.
- [ ] Historical benchmark versions/protocols and negative results remain unchanged.
- [ ] Test counts and remaining warnings match the final security report; hosted CI is not falsely marked passed.
- [ ] Draft notes explicitly retain OS/installer risk, deferred live testing and licensing status.

## Licensing decision

No project-wide license grant has been added. Apache-2.0 is preferred, but the
maintainer must confirm ownership and permission to license original contributions,
including any employer/third-party rights that apply. One Git author is evidence
of contribution history, not independent proof of legal title. Do not label this
an Apache-licensed release yet. A source-available release without a project grant
is a different choice that must be explicit.

Retain the FastAPI MIT attribution. Third-party dependency/image notices and model
terms survive any project license choice. Do not ship external corpus rows without
resolving attribution/share-alike obligations, including StackOverflowQA post-level
attribution. Research payloads, weights, indexes and user data remain excluded.
See [third-party notices](third-party-notices.md).

## Publication sequence: NOT AUTHORIZED TO EXECUTE YET

No command in this section was executed. First complete this checklist, review the
final release diff and obtain explicit publication approval. Keep the
existing commit and history; no amend, reset, squash or force push.

```powershell
Set-Location D:\DevDocs_RAG
git switch release/v1.1.0
git rev-parse HEAD
git status --short
git diff --check

# Review the committed release changes before any publication.
git fetch origin
if ($LASTEXITCODE -ne 0) { throw 'Fetch failed' }
# These are the last locally recorded remote baselines, not a new live verification.
if ((git rev-parse origin/main) -ne '711f880ad7d8e10eb72ab44b7e45a7eb527c897f') { throw 'Remote main changed; review before publication' }
if ((git rev-parse origin/release/v1.1.0) -ne 'bea933e87ecf6ca340d848d9732aab355ce42615') { throw 'Remote release branch changed; review before publication' }
$counts = ((git rev-list --left-right --count origin/release/v1.1.0...HEAD).Trim() -split '\s+')
if ([int]$counts[0] -ne 0) { throw 'Remote commits are missing locally; stop' }
git log --oneline --left-right origin/release/v1.1.0...HEAD
git rev-list --left-right --count origin/release/v1.1.0...HEAD
git merge-base --is-ancestor origin/release/v1.1.0 HEAD
# Stop if remote advanced/diverged or unexpected commits/files appear.
git diff --name-only origin/main..HEAD
git ls-tree -r --name-only HEAD

# ONLY after explicit approval naming the reviewed hash:
$approvedHead = 'PASTE-EXPLICITLY-APPROVED-40-CHARACTER-COMMIT-SHA'
if ($approvedHead -notmatch '^[0-9a-f]{40}$') { throw 'Set the approved commit first' }
if ((git rev-parse HEAD) -ne $approvedHead) { throw 'HEAD is not approved' }
if ((git branch --show-current) -ne 'release/v1.1.0') { throw 'Wrong branch' }
git diff --quiet
if ($LASTEXITCODE -ne 0) { throw 'Uncommitted tracked changes' }
git diff --cached --quiet
if ($LASTEXITCODE -ne 0) { throw 'Uncommitted staged changes' }
git push origin release/v1.1.0
if ($LASTEXITCODE -ne 0) { throw 'Push failed; do not force push' }
git ls-remote origin refs/heads/release/v1.1.0
$prs = @(gh pr list --state open --base main --head release/v1.1.0 --json number,url,isDraft | ConvertFrom-Json)
if ($LASTEXITCODE -ne 0 -or $prs.Count -ne 1) { throw 'Review PR state before proceeding' }
# Reuse the existing draft PR; do not create a duplicate.
$prNumber = $prs[0].number
gh pr checks $prNumber --watch
```

Verify the remote branch equals the approved HEAD; confirm main/v1.0.1 remain
unchanged. If CI fails, inspect actual logs before considering any change. Marking
a PR ready, merging, assigning Apache-2.0, creating v1.1.0 tags and publishing a
release are separate later approvals. Do not infer permission from a branch push.

Acceptance record: reviewer/date ______; pages ______; real standard/verified
answers and timings ______; residual-risk decision ______; license decision ______;
final approved commit ______; publication approval ______.
