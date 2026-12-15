# Draft release: DevDocs-RAG v1.1.0 — Inspectable Local RAG

**Draft only. Not published; pending the security and verification gates below.**

## Highlights

- FastAPI and React/Vite local documentation workspace with persistent KBs and
  TXT, Markdown, PDF and DOCX ingestion.
- Inspectable FAISS/BM25 hybrid retrieval, RRF, cross-encoder ranking and bounded
  diagnostics; existing Search and Ask defaults preserved.
- Optional claim/citation checking, bounded self-correction and explicit abstention.
- Documentation editions, immutable local snapshots and source comparison.
- Read-only Evaluation Lab for sanitized experiment summaries and exports.
- Offline research runners and explicitly authorized executable verification.
- CPU-only Docker support and persistent model cache; responsive Chat and source cards.

## Evidence and scope

Historical FastAPI development and external training-subset experiments are
preliminary; AI-assisted annotations are not human-reviewed ground truth.
Dense retrieval outperformed the other tested external configurations at nDCG@10.
Reranking harmed StackOverflowQA performance and was substantially more expensive.
Adaptive retrieval has not established superiority over hybrid RRF.

Verified means passing specified static checks, not semantic truth. Code execution
is offline only and never available through the API. The application is for trusted
local/self-hosted use, not a public cloud deployment. Phase 9 research remains separate.

## Getting started

Follow the [README](../README.md) and [setup guide](setup.md). Use Node.js 24,
Python 3.11 for local development, Docker Linux containers and host Ollama.
The five bundled Lab aggregate reports work without external dataset downloads.
Keep KB/index mounts and the Hugging Face volume when recreating the API.

## Verification and publication gates

See [the Phase 10 audit](phase10-release-audit.md) for exact environment-dependent
test results, live-model smoke evidence and browser fixture boundaries.
Publication requires review of the residual security findings and explicit owner
approval. No project license has been assigned.

## Suggested GitHub metadata

Description: **Local developer-documentation RAG with hybrid search, cited Ollama
answers, source provenance, and an inspectable evaluation workspace.**

Topics: `rag`, `retrieval-augmented-generation`, `developer-tools`, `fastapi`,
`react`, `typescript`, `ollama`, `faiss`, `bm25`, `information-retrieval`,
`evaluation`, `self-hosted`, `cpu-inference`.

## Final manual acceptance scope (2026-12-15)

The reviewed security-remediation commit is
`52701ca972de7a5b1875eb8e1ff51d5b215ffd07`. The application is conditionally ready
for trusted-local source review, **not public/multi-tenant deployment**. The API is
unauthenticated; keep it loopback-only and use one process. No production service
has been redeployed by the audit.

The reviewed scan retains 197 OS package/advisory pairs with no listed Debian fix
and nine pip-vendored component findings, including one CRITICAL. The API does not
invoke pip; offline hash-verified installation limits the tested exposure. These
findings are documented, not fixed, suppressed or universally accepted. A fresh
networked build is outside the validated offline claim. Maintainer risk acceptance
is required before publication. See [final security results](phase10-security-final.md).

Linux regression (428 passed, 11 skipped), the separate Docker sandbox suite
(22 passed), all three Edge suites and clean-source packaging passed. The manual acceptance fixes passed 432 Linux tests with 11 Docker-opt-in skips
and all three Edge suites. Verified Chat rechecks a refusal within budget,
edition comparison reserves time for each edition, and saved Top K reaches
standard Chat. The Lab now ships five validated aggregate reports.
New live Ollama regression for the changed answer modes awaits sufficient RAM. Controlled
browser responses and historical live results must not be presented as a new live test.

See the [final verification report](final-release-verification.md) and the [copied-storage launch guide](manual-acceptance-v1.1.0.md). Confirm ownership/contribution permissions before adding Apache-2.0;
no project license has been assigned. Optional CI changes remain deferred unless
an actual hosted failure establishes necessity. No push, merge, tag or publication
is authorized by these notes.
