# DevDocs-RAG v1.1.0 — Inspectable Local RAG

## Highlights

- FastAPI and React/Vite documentation workspace with persistent knowledge bases,
  document/job management and TXT, Markdown, text PDF and DOCX ingestion.
- BGE/FAISS and BM25 hybrid search, RRF, cross-encoder ranking, source cards and
  optional bounded retrieval diagnostics.
- Local Ollama answers with citations; opt-in static claim/provenance checks,
  bounded correction, partial answers and explicit abstention.
- Immutable documentation snapshots, edition-scoped retrieval and comparison.
- Read-only Evaluation Lab with five sanitized historical/synthetic aggregate
  reports, protocol/cohort compatibility warnings and JSON export.
- Opt-in research components for structured chunking, context selection, adaptive
  retrieval, recovery and resource-aware/selective reranking. Defaults preserved.
- Explicitly authorized offline Docker code verification, never an API execution
  endpoint. CPU-only Docker setup with persistent indexes and model cache.

## Fixed during acceptance

- Verified answers may reconsider a refusal using verified evidence within the
  existing correction budget; false premises request the cited corrective fact.
- Edition comparison keeps evidence isolated and reserves time for each edition.
- Saved request defaults reach Search and the relevant Chat modes. Search uses
  dark input controls, readable edition labels and a single edition-results area.
- Restored all five legitimate bundled aggregate reports without publishing source
  rows, per-query payloads, raw traces or local paths.

## Getting started

See the [README](https://github.com/ItsRaghav2006/DevDocs-RAG/blob/v1.1.0/README.md)
and [setup guide](https://github.com/ItsRaghav2006/DevDocs-RAG/blob/v1.1.0/docs/setup.md).
Use Node.js 24, Python 3.11 for local development, Docker Linux containers and
host Ollama. The API is loopback-only by default; use one API process. Preserve
KB/index mounts and the Hugging Face volume when recreating containers. The Lab's
bundled summaries require no external dataset download.

## Verification and scope

- Current-source Linux backend regression: **432 passed, 11 Docker-opt-in skips,
  3 third-party warnings**. Separate patched-image sandbox suite: **22 passed**.
- Frontend lint/build and all three headless Edge regression suites passed;
  responsive Chat includes 320×480 and all routes were checked on tablet/mobile.
- Cached embedding/reranking and existing-index compatibility, clean-source
  packaging and isolated restart persistence were verified in the recorded runs.
- Browser-generated answers use controlled responses. **Post-fix live Ollama
  regression was deferred for insufficient available RAM**, despite passing
  deterministic provider/correction regressions. Historical live smoke results
  are not post-fix verification or an accuracy benchmark.

This is a **trusted-local portfolio and research source release**, not a public
cloud deployment or a production-readiness/security claim. The API has no
authentication. Static/lexical support, valid citations and successful execution
establish different limited properties; none proves semantic correctness.
Historical experiments are preliminary development/training subsets and include
AI-assisted provisional annotations. Adaptive retrieval has not established
superiority over hybrid RRF. Phase 9 JointVerify remains on its separate branch.

## Security, licensing and limitations

The maintainer accepted documented non-blocking residual risks for this scope.
The retained scan reports 197 Debian package/advisory pairs (47 HIGH, no listed
vendor fix in the scanned feed) and nine pip-vendored pairs, including a CRITICAL
installer certificate-store finding. No affected supported API request path was
identified; these are **not fixed findings** or proof of vulnerability freedom.
The validated installation was offline with hash-verified artifacts. Arbitrary
networked builds, privileged operator workflows and public/multi-tenant hosting
are outside that assurance. See the [applicability review](https://github.com/ItsRaghav2006/DevDocs-RAG/blob/v1.1.0/docs/phase10-security-final.md).

Repository licensing is unchanged: **no project-wide license grant is assigned**.
Retain [third-party notices](https://github.com/ItsRaghav2006/DevDocs-RAG/blob/v1.1.0/docs/third-party-notices.md).
No KB data, model weights, indexes, downloaded datasets or raw experiment artifacts
are release attachments. Windows native OpenMP/FAISS conflicts use the supported
Linux Docker workflow; no security protection is bypassed. Other limitations
include no OCR, single-process storage and conservative static-check abstention.
