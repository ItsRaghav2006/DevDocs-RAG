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

**Publication remains pending** explicit owner authorization and acceptance of
the documented residual risks. The required license decision is separate.
Apache-2.0 requires ownership and contribution permission confirmation. Retain
third-party notices and omit external corpus rows and model files. A
source-available publication without a project license grant should be described
as such. The [acceptance and publication guide](manual-acceptance-v1.1.0.md)
contains the gated Git commands. Hosted CI for the new commit is pending an
approved push.
