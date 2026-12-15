> Current status: see [final security validation](phase10-security-final.md). Earlier results and approval text below are retained as historical records.

# Phase 10 blocker remediation results

Date: 2026-12-14. Verdict: **NOT READY for publication**. The three approved
package fixes passed compatibility/regression; a wider audit found further
transitive and image-tooling advisories requiring a separate approved plan.

## Approved changes and installation

`sentence-transformers` 3.4.1 -> 5.6.0; `python-multipart` 0.0.20 -> 0.0.31;
`pytest` 9.0.2 -> 9.0.3. All three wheel hashes and sizes matched the saved
manifest: 1,001,656 bytes total. No additional dependencies, images or models
were downloaded. Existing pure-Python test tools were copied with their metadata
from local installations; these are not new downloads. The current project was
installed offline to replace stale base-image metadata. `pip check` passed.

Installation occurred only in disposable `devdocs-phase10-patched`, using existing
CPU image `0ab101d88986`, network disabled, 2 CPUs, 3 GiB RAM, read-only source and
model cache, and temporary KB/index storage. No production KB/index was mounted.
Docker Desktop startup resumed 13 unrelated containers, as approved. None were
manually stopped or changed. Production deployment/image was not rebuilt or updated.

## Regression and clean checkout

- Full patched Linux suite: **428 passed, 11 skipped, 2 warnings, 13.97 s**.
- Docker-enabled sandbox suite: **22 passed, 51.65 s**. The offline host operator
  used its existing virtual environment; snippets executed in Linux containers.
  The full Linux regression separately used patched pytest 9.0.3. No `devdocs-code-` containers
  remained after testing. These offline operator tests did not expose Docker to the API.
- Fresh source archive plus patched pins, independent of the mounted working tree:
  **428 passed, 11 skipped, 2 warnings, 7.80 s**. Import location was asserted.
- Clean-source offline wheel build passed. No fresh dependency-network resolution
  or production Docker build was attempted: only three downloads were approved.
- Ruff, Git whitespace and integrity checks passed. Frontend source/dependencies
  were unchanged; prior Edge/lint/build coverage is preserved. Npm audit repeated.
- Two Linux warnings remain: Starlette/AnyIO alias and FAISS/NumPy private namespace.

## Cached model and index compatibility

Real CPU model comparison used the same cached BGE-small and MiniLM cross-encoder,
with two inference threads and synthetic questions, not benchmark/held-out labels.
Both old and patched Sentence Transformers produced:

- 384-dimensional document/query vectors; unit norms within float32 tolerance.
- Maximum document-vector delta **0.0** and query-vector delta **0.0**.
- Maximum cross-encoder score delta **0.0**; identical candidate ordering.
- Identical dense rankings when the patched embedder queried a baseline-written index.

A copied historical 109-chunk FastAPI research index loaded with existing manifest,
model and dimension validation. Its original SHA-256 matched the copied file.
A real hybrid BM25/dense/RRF/cross-encoder query returned identical top-three IDs
and scores before/after the library upgrade: 5.1180334, 2.6509335, 2.1922302.
No existing index was rebuilt or modified. This small compatibility check does
not prove invariance across all queries; historical experiments remain unchanged
and their original software versions must remain part of their provenance.

## Windows native diagnosis

System Python lacks Torch, whereas `.venv` has Torch 2.15.0+cpu. This explains the
missing-import failures without implicating production dependency declarations.
A fresh process running FAISS alone succeeds. A second process loading Torch then
FAISS exits with OpenMP Error #15: LLVM `libomp140.x86_64.dll` encounters already
initialized Intel `libiomp5md.dll`. This confirms a Windows native-runtime collision.
No OS protection or duplicate-runtime safety check was disabled; no DLL was removed.
Use supported isolated Linux testing until a separately reviewed Windows native
package combination is available.

## Expanded security findings

Primary PyPI version metadata checked **65 installed distributions**. The three
approved patched pins have no reported advisories. Five other packages do:

| Existing image package | Observed version | Listed patch boundaries / constraint |
| --- | --- | --- |
| Transformers | 4.57.6 | Several advisories, fixes up through 5.10.0; some records list no fixed version |
| Starlette | 0.50.0 | Fixes up through 1.3.1; FastAPI 0.128.0 requires Starlette <0.51.0 |
| filelock | 4.2.4 | Most listed fixes 4.3.0; overlapping records need deduplication/applicability review |
| pip | 24.0 | Tooling fixes up through 26.2.0 |
| setuptools | 79.0.1 | Tooling fixes up through 84.1.0 |

These are package-level findings, not demonstrated exploits. Further downloads
are **not authorized**, and Starlette cannot simply be upgraded past FastAPI's
bound. A compatible FastAPI/Starlette and Transformers/transitive upgrade plan,
with precise sizes/hashes and applicability review, requires approval. No complete
Python/OS-image security clearance is claimed. Existing production image remains
older; changing source pins alone does not deploy the fixes.

## Resources and live integration

After unrelated containers resumed, free host RAM fell near 1.1 GiB and later
recovered to approximately 3 GiB. Cached model comparisons ran sequentially and
finished successfully. Another 3B Ollama generation was deferred to preserve
headroom rather than forcing memory pressure or stopping unrelated services.
The previous Phase 10 live answer (6.175 s) remains evidence from before this patch;
it is not relabeled as a new patched-environment live result.

## Licensing

Git history names one author, Raghav Deshpande; no copyright/SPDX declarations were
found in original `src`, `ui/src`, or `scripts`. FastAPI MIT notice and third-party
notices remain preserved. Git authorship alone does not establish legal ownership
or permission for every contribution. Apache-2.0 remains the maintainer's preferred
license, but no grant was added pending ownership/permission confirmation.
External corpus post-level attribution remains unresolved for redistribution;
raw corpora, wheels, indexes, models and private results stay excluded.

## Remaining approval gates

1. Approve a separately reviewed dependency/tooling remediation set; do not blindly
   force Starlette beyond FastAPI's compatibility bound.
2. Confirm ownership/permission to license original project code under Apache-2.0.
3. Reserve sufficient RAM for a final patched live Ollama smoke.
4. Perform approved production build/deployment and image security review afterward.
5. Hosted CI and GitHub visual review remain publication-time acceptance checks.

The professional README, eight diagrams and ten screenshots remain intact. No
Phase 9 work, historical benchmark changes, push, merge, tag or publication occurred.
