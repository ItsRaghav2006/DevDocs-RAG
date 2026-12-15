# v1.1.0 final release verification

December 15, 2026. The maintainer completed manual acceptance on the patched
environment. This follow-up addresses the findings on the release branch.

| Finding | Cause and release change |
| --- | --- |
| Verified Ask refused a false premise despite a documented value | The prompt did not explain how to handle contradicted assumptions or request the literal wording required by static verification. The correction loop also stopped on any initial refusal. Verified generation now requests the cited corrective fact and can reconsider a refusal within the existing budget when verified evidence is present. |
| One edition sometimes abstained in a version comparison | Edition instructions and the question were combined, and the first edition could spend the entire shared deadline. Both generation and correction now get explicit edition instructions. Evidence checks receive the original question and scoped passages. Each unfinished edition gets a share of the remaining deadline. |
| Evaluation Lab showed Phase 4E only | The bundled-report publisher explicitly limited the projection to the first saved run. The bundled catalog now adds Phase 4F, SciFact and StackOverflowQA training subsets, and the synthetic verified-answer smoke. All five projections omit per-query values, source text, traces and local paths. Phase 4E's bundle and historical runs were preserved. |
| Version labels and Search status text contained question marks | Visible punctuation in those strings was replaced with the intended separators and ellipsis. |
| Search input appeared white on a dark surface | The native control palette lacked a dark preference and there was no focused WebKit autofill override. Search now opts out of autofill and uses the dark palette and background styling. Edge checked the computed color scheme and rendered the dark field. |
| Standard Chat ignored saved Top K | The standard route used a literal 5. All Chat modes and Search now use saved Top K. Verified modes also send the saved context, deadline and correction policy. Standard generation keeps its existing budget. |

Correction still passes the existing literal, provenance and citation checks.
The test fixture for an absent answer repeats its refusal and abstains. Invalid
citations, conflicting evidence and cross-edition claims still fail the existing
checks. A semantically correct paraphrase can still fail static verification. A
literal match does not establish answer relevance, completeness or semantic truth.

The edition tests reproduced an initial refusal with recoverable evidence and a
first-edition timeout which leaves time for the second. The manual session's
request logs did not contain generated drafts, so the cause of each original
edition outcome could not be attributed to one of those paths.

## Verification

- Full Linux regression in the validated CPU image with current source and isolated
  storage. **432 passed, 11 Docker-opt-in skips, 3 third-party warnings**.
- The Lab integration ran in Edge against the patched Linux API serving the
  bundled preview. It covered edition-scoped retrieval, snapshot migration,
  saved request payloads, distinct cohort and scoring protocol warnings,
  export, citation and provenance UI, and layout at desktop and mobile sizes.
- Chat layout and Documents loading Edge regressions passed. Model-generated
  answers in the browser suite used controlled responses. Linux regression
  covers generation and correction with deterministic providers.
- Frontend lint and production build, Ruff, Compose configuration, and Git
  whitespace and integrity checks passed. The 22 Docker-enabled sandbox tests
  from the validated image were reused. Sandbox code and dependencies were
  outside this change.
- No live Ollama generation was started in this pass. Free physical RAM was
  approximately 1.1 GiB and Ollama reported no resident model when checked. The
  historical live smoke and cached model compatibility results remain recorded
  in the [security validation](phase10-security-final.md).

The [gallery](screenshots/README.md) includes refreshed Edge captures for the
affected views. The updated Lab screenshot shows actual saved Phase 4E and 4F
aggregates and the incompatible-cohort warning. Chat answers and vector
diagnostics remain fixture-labeled. No benchmark rerun or data migration occurred.

## Security and publication

The npm advisory check reported zero findings. Runtime dependency pins and the
patched image are the same ones covered by the final security scan. The retained
scan reported **197 Debian package/advisory pairs** with no listed fix, including
47 HIGH, and **nine pip-vendored pairs**, including one CRITICAL in the installer's
certificate store. Their applicability and trusted-local mitigation are
documented in the [final security report](phase10-security-final.md).
The API does not run pip. The validated installation used verified artifacts
offline. Publishing the image or changing the deployment scope requires explicit
risk review. Scope is loopback, one API process and trusted local users.

The maintainer explicitly authorized trusted-local source publication and accepted
the documented non-blocking residual risks on December 15, 2026. Repository
licensing remains unchanged; no Apache-2.0 or other project-wide grant is assigned.
Third-party notices are retained; external corpus rows and model files are excluded. The [acceptance and publication guide](manual-acceptance-v1.1.0.md)
records the earlier isolated acceptance procedure. Hosted CI remains a required gate before merging.

## Final publication follow-up (December 15, 2026)

- Confirmed and removed the empty generic Search Results panel in versioned mode;
  edition results keep their own empty state and pending searches have an accessible
  status message. The Edge regression asserts the generic panel is absent.
- Edge again verified actual version-scoped BM25, saved settings payloads, all five
  saved reports, incompatible-history warnings, JSON export and responsive routes.
  Model responses remain fixtures. The harness now permits a separate container
  name and waits for the result heading, rather than an edition picker label.
- Linux current-source backend regression and Ruff passed again. The first test
  invocation lacked `/app` on Python's path; corrected isolated configuration
  explicitly selects the mounted current source. No production source workaround
  was needed. Frontend lint and production build passed.
- Available host memory was approximately 1.8–2.4 GiB with no resident Ollama
  model. No live inference was forced. Post-fix standard/verified and edition
  comparison live Ollama regressions remain deferred; passing automated tests do
  not establish live-model semantic accuracy.
- The retained advisory inventory and applicability review were checked, not
  replaced with a claim of a clean scan. No new dependencies were downloaded.

Publication is limited to source, documentation, small fixtures and sanitized
aggregate reports. Original application data, the separate research branch and
unrelated starter assets are preserved. CI success, exact merged/tagged commit
verification and GitHub rendering are publication gates checked after pushing.

### Hosted build correction

The first final-branch CI runs passed backend tests/lint and frontend lint/build,
but Docker construction failed because the PyTorch-only index had no pinned
`filelock==4.3.0`. The CPU Torch bootstrap now uses `--no-deps`; the following
normal PyPI dependency resolution still applies the existing pins (including
Torch's dependencies), and final `pip check` remains mandatory. No package
version, security floor, application behavior or test assertion changed. This
corrects an observed fresh-build failure; it does not waive the CI success gate
or assert that a new networked image is covered by the offline security scan.
