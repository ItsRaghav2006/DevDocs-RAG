> Current status: see [final security validation](phase10-security-final.md). Earlier results and approval text below are retained as historical records.

> Update: the three approved patches have now been tested. See [remediation results](phase10-remediation-results.md) for current results and newly found transitive blockers. Earlier findings below are historical.

# Phase 10 release-readiness audit

Date: 2026-12-14. Target: `release/v1.1.0`. **Verdict: NOT READY for publication.**
The presentation and feasible local verification work is complete; dependency
security remediation and final exact-environment checks remain release gates.
This is not a published release or a claim of production readiness.

## Branch and data safety

- Release work resumed from `bea933e87ecf6ca340d848d9732aab355ce42615`.
- Phase 9 remains preserved on `feature/research-validation` at
  `b33a4087479459fc419f41d6b1e9189edf45e2e3`; no research merge or experiment occurred.
- Stable local `main` remains `711f880ad7d8e10eb72ab44b7e45a7eb527c897f`.
  The release branch descends from v1.0.1. No push, merge, tag or publication is authorized.
- All new API smoke and browser writes used `data/research/phase10/` and loopback
  port 18008. No existing user KB, index, processed corpus or model volume was modified.
- The five unrelated untracked starter assets were preserved and excluded from
  the release commit. Research wheels and a root Vite cache were preserved but ignored.

## Feature-by-feature findings

| Feature | Verification and scope | Limitations |
| --- | --- | --- |
| KB/document CRUD and ingestion | Existing backend regression; isolated upload/API compatibility tests; Documents Edge regression | New dense indexing was not repeated after reboot; no OCR |
| Persistent jobs/index generations | Existing regression and previously documented isolated restart verification | Process-local locks/worker require one API process |
| Fixed/structured chunks | Existing deterministic source/range/chunk tests in Linux regression | Structured strategy remains opt-in; whitespace counts are not model tokens |
| FAISS/BM25/RRF/cross-encoder | Existing regression and preserved measured baselines | Windows native regression abort; no fresh dense-model smoke after reboot |
| Adaptive/recovery/selective policies | Existing deterministic fixtures and historical reports inspected | Offline, heuristic and opt-in; no demonstrated general quality gain |
| Diagnostics/tracing | Isolated API contract tests; controlled Edge rank traces | Live vector response in browser is mocked, not a model performance result |
| Standard Chat/citations/Markdown | Headless Edge long-answer/citation/layout regression | Controlled provider responses in browser; raw HTML remains disabled |
| Verified/corrected/abstaining answers | API/fixture regression plus one real versioned Ollama answer | Lexical/technical checks are not semantic entailment; live correction not exercised |
| Editions/snapshots/comparison | Actual isolated register/read/change detection, upload migration and versioned BM25 | Operator version metadata is not publisher authentication; separate from hybrid index |
| Executable verification | 11 current non-Docker unit tests passed; fail-closed offline design reviewed | 11 Docker opt-in tests not rerun after reboot; no API execution or Docker socket |
| Evaluation Lab/export | Actual saved summaries, compatibility warnings, native API export, report selection | Full historical catalog needs local artifacts; bundled preview is aggregate-only |
| Dashboard/Settings/navigation | Actual isolated config/capabilities; all seven routes checked at tablet/mobile sizes | Liveness does not prove model/index readiness; settings cannot change offline CPU policy |
| Docker/persistence configuration | Base, Lab and test Compose files validated without daemon | Docker Desktop stopped after reboot; no container recreation/build or new persistence test |

## Confirmed fixes and release changes

1. **Frontend bundle:** lazy-loaded Chat, retaining the existing route and loading
   state. Initial JS fell from 525.47 kB / 162.11 kB gzip to **386.32 kB / 120.41 kB
   gzip**. Chat is 139.18 kB / 42.16 kB gzip; Lab is 14.13 kB / 3.89 kB gzip.
   Initial gzip transfer decreased approximately 25.7%; opening Chat still loads
   its deferred code. CSS is 31.20 kB / 6.64 kB gzip. No latency claim follows from size alone.
2. **Frontend advisories:** compatible npm fixes cleared the ten reported findings.
   No declared dependency range/framework changed. All Edge regressions passed afterward.
3. **Actions runtime:** checkout v5, setup-python v6 and setup-node v6 use the
   supported Node 24 action runtime; frontend Node remains 24. YAML and required
   commands were checked locally. Hosted CI has not run for this local commit.
4. **Metadata:** Python package, FastAPI application and frontend package/lockfile
   consistently report 1.1.0. Search/Ask algorithms and API contracts did not change.
5. **Documentation:** professional README, eight actual workflow diagrams, API
   inventory from OpenAPI, detailed setup, security findings, release notes and
   changelog. Corrected the obsolete statement that legacy original-source
   resolution was entirely absent.
6. **Browser coverage:** Lab integration can use a strictly isolated local fixture
   root when Docker is stopped. Added tablet/mobile checks for all seven routes.
7. **Hygiene:** exclude root `.vite/` and downloaded research wheelhouses from Git
   and Docker context without deleting data or hiding required source.

## Executed tests and checks

| Check | Actual result |
| --- | --- |
| Isolated Linux full backend, before restart | **428 passed, 11 skipped, 2 warnings, 19.48 s**; recorded earlier in this Phase 10 execution |
| Post-restart system-Python full suite, no exclusions | **424 passed, 12 skipped, 3 failed, 1 warning, 5.90 s**; three synthetic-model adapter cases cannot import absent system-Python `torch` |
| Existing `.venv` full suite | Attempted with installed Torch 2.15.0+cpu and FAISS 1.10.0; **fatal native abort** at `faiss.omp_set_num_threads` in the dense synthetic-model adapter; no complete result |
| Clean-source API/upload/KB/diagnostics/Lab subset | **42 passed, 1 skipped, 1 warning, 1.72 s** using existing host dependencies and isolated storage |
| Offline execution unit file | **11 passed, 11 skipped, 0.36 s**; skipped cases explicitly require Docker opt-in |
| Ruff | **All checks passed!** |
| Frontend lint/build | Passed after bundle split, npm fixes and test updates |
| Chat Edge regression | Passed long Markdown, citations, expanded/collapsed sources, scrolling and 320×480 through desktop layouts |
| Documents Edge regression | Passed initial-load/upload overlap, polling/refresh overlap, rapid KB switching and failure recovery |
| Lab Edge integration | Passed actual catalog/export, snapshots/migration, versioned BM25, controlled verified Chat/vector diagnostics; all seven routes at 768×1024 and 390×800 without horizontal overflow |
| Clean frontend install | `npm.cmd ci --offline --ignore-scripts`, lint and build passed using existing cache in a source-only snapshot; no runtime KB data copied |
| Clean backend packaging | Offline Hatchling wheel build passed; required modules present; version 1.1.0 imports passed from the wheel outside the checkout |
| Compose | Base, Lab overlay and test overlay `config --quiet` passed |
| CI YAML | Parsed using existing PyYAML; backend/frontend jobs and commands checked; hosted execution pending |
| Mermaid | All **eight diagrams rendered** in headless Edge with Mermaid 11.12.2, strict mode; GitHub-specific visual acceptance remains manual |
| Screenshots | Ten genuine PNGs validated; nine desktop 1440×900, one mobile 390×800; gallery captions distinguish fixtures |
| Git/secret checks | Whitespace and integrity checks passed; scoped current/outgoing-history credential/artifact scan found no matches; not a comprehensive secret-scanner guarantee |

The native abort's precise runtime cause is not established. No Windows protection
was disabled, tests weakened, `KMP_DUPLICATE_LIB_OK` workaround used, or dependencies
installed to conceal it. Use isolated Linux for final full verification. The system
Python and `.venv` are different environments; their results must not be conflated.

The clean frontend snapshot initially lacked a Git boundary, causing Tailwind to
scan the enclosing tree and emit 65.01 kB CSS. Establishing an isolated Git boundary
restored 31.20 kB. Lint/build/install passed; exact byte-for-byte cross-directory
JS hash reproducibility is not claimed. The first offline wheel attempt lacked
Hatchling. Its already-declared small build backend and dependencies were then
placed in an isolated audit directory from the existing pip cache (Hatchling
1.33.0; approximately 371 kB of cached wheels), without changing host or application
dependencies. The offline wheel build and outside-checkout import subsequently
passed. A complete fresh backend dependency installation and a fresh Docker
build were not performed after reboot.

## Real-model smoke and resources

Before generation, host free physical memory was approximately **6.13 GiB**.
Ollama listed cached `qwen2.5:3b`; no model download, replacement or server restart occurred.
One synthetic, newly created KB snapshot used explicit `demo` version `1.0.0`.
Version-specific **BM25** avoided allocating dense/reranking models simultaneously.

- Question: **What is the release token?**
- Actual answer: **`[S1] The release token is copper-compass.`**
- Decision: **full**, with `static_support_only_not_semantic_truth`.
- Citation: `[S1]` maps to the intact `release-guide.md` snapshot; correspondence
  verified, upstream identity not authenticated.
- End-to-end: **6.175 s**; generation **6,152.02 ms**; client process CPU **15.625 ms**.
- One model call, zero corrections. Server CPU and peak memory were not measured.

The temporary KB was deleted successfully (204). The audit harness then attempted
to parse that empty deletion response as JSON and raised a harness-only error;
inventory verification confirmed the temporary live KB was absent. This did not
invalidate the persisted successful Ask result or indicate an application failure.
No further live calls were made. Browser Chat screenshots use controlled responses,
not this live answer. Raw measurements remain ignored under `data/research/phase10/`.

Chat currently returns complete responses, not token streams, and keeps conversation
messages in page-local state. Saved browser request defaults are a separate feature;
there is no persistent server-side conversation store.

## Security and licensing gates

- Frontend npm audit is now zero; direct backend pins still have advisories in
  `sentence-transformers`, `python-multipart`, and development `pytest`.
  The model-loader patch requires a major-version compatibility review. See
  [exact findings and primary sources](security.md).
- The API is unauthenticated and intended for loopback, trusted-machine use.
  Docker API runs as root; strict snippet containers have a different non-root boundary.
- A full transitive/OS image vulnerability scan remains outstanding.
- No root project license exists. Third-party licenses/notices are retained.
  Maintainer approval is required to assign a license.
- No generated indexes, model files, datasets, private diagnostics or unrelated
  starter assets are included. No historical benchmark results were overwritten.

## Documentation and presentation deliverables

- [README](../README.md), [architecture and eight diagrams](architecture.md),
  [API inventory](api.md), [setup/configuration/troubleshooting](setup.md).
- [Security](security.md), [screenshot gallery](screenshots/README.md),
  [draft release notes and GitHub description/topics](release-v1.1.0.md),
  [changelog](../CHANGELOG.md).
- Existing retrieval, evaluation, version and executable-verification guides remain
  authoritative for technical details and historical measurements.
- Documentation links are checked without rewriting frozen corpus/annotation text.
  A corpus-relative `path-params.md` link in the historical held-out review worksheet
  is not a repository navigation target; no benchmark annotations were changed.

## Manual acceptance checklist

- [ ] Approve and regression-test patched backend dependency pins, including the major model-loader upgrade.
- [ ] Approve Docker Desktop startup with awareness that unrelated restart-policy containers may resume.
- [ ] Run full current Linux regression and Docker sandbox/isolation/cleanup tests; do not mount real KB data.
- [ ] Run the final exact-environment backend clean install and dependency/OS scan.
- [ ] Review screenshots, fixture labels, benchmark caveats and all diagrams in GitHub's renderer.
- [ ] Choose a project license or explicitly approve releasing without one.
- [ ] Review the local Phase 10 commit and hosted CI after separately approving publication.
- [ ] Only then approve push/tag/release; no publication has been performed here.
