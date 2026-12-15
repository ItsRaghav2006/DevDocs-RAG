# Changelog

## v1.1.0 — 2026-12-15

### Added

- Offline reproducible corpus/benchmark schemas, retrieval metrics, baseline runners,
  provenance, checkpoints, external dataset adapters and controlled comparisons.
- Optional structured retrieval traces and bounded API diagnostics.
- Opt-in structure-aware chunking, context selection, adaptive retrieval/recovery,
  resource-aware inference and selective reranking for offline experimentation.
- Claim-level static checks, bounded correction, partial answers and abstention.
- Immutable versioned source snapshots, edition-scoped retrieval and comparison.
- Explicitly authorized offline Python/FastAPI sandbox checks.
- Evaluation Lab and integrated diagnostics, provenance and verified-answer UI.

### Release preparation

- Professional setup, architecture, security and API documentation; eight Mermaid
  workflow diagrams and genuine, clearly labeled Edge screenshots.
- Lazy-loaded Chat to reduce initial JavaScript; compatible frontend dependency
  security fixes; supported Node 24 GitHub Actions runtimes.
- Consistent application/package version metadata and generated-output exclusions.
- Corrected stale documentation about legacy source resolution.

### Release scope and residual risks

Trusted-local portfolio/research source release with maintainer acceptance of the
documented residual security risks. No public deployment or semantic-verification
guarantee; no repository license grant is added. Phase 9 remains separate.
Post-fix live Ollama regression was deferred for insufficient free RAM; deterministic
generation/correction regressions passed. See [final verification](docs/final-release-verification.md).

### Manual acceptance fixes

- Verified Chat can reconsider an initial refusal when independently checked source text
  is available, using the existing bounded correction and citation checks.
- Edition comparison reserves part of the shared deadline for each edition and
  keeps each answer and correction scoped to its own evidence.
- Versioned Search no longer displays a redundant empty generic results panel.
- Search uses dark input controls. Chat and versioned Search show readable
  labels. Saved Top K applies across Search and Chat, and verified policy
  defaults remain attached to verified requests.
- Evaluation Lab ships five sanitized saved aggregates with compatibility
  warnings and validated JSON export.

### Final security remediation follow-up

- Applied approved Python and Debian updates in an offline isolated image; all
  27 artifact hashes verified. Added Linux dependency constraints and OS version floors.
- Validated 428 Linux tests and 22 Docker sandbox tests, cached model/index parity,
  clean-source packaging and all three Edge regressions.
- Documented remaining Debian and pip-vendored advisories without suppression or
  claiming public-deployment security. See [final findings](docs/phase10-security-final.md).

## v1.0.1

- Chat composer no longer overlaps long answers or expanded source passages.
- Dedicated conversation scrolling and responsive layout regression coverage.

## v1.0.0

- Initial local FastAPI/React application: KBs, document ingestion/indexing, hybrid
  search and grounded Ollama answers with source citations and persistent storage.
