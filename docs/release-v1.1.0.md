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
The bundled Lab summary works without downloading external research datasets.
Keep KB/index mounts and the Hugging Face volume when recreating the API.

## Verification and publication gates

See [the Phase 10 audit](phase10-release-audit.md) for exact environment-dependent
test results, live-model smoke evidence and browser fixture boundaries.
Do not publish until dependency-advisory remediation and remaining acceptance
checks are reviewed. No project license has been assigned.

## Suggested GitHub metadata

Description: **Local developer-documentation RAG with hybrid search, cited Ollama
answers, source provenance, and an inspectable evaluation workspace.**

Topics: `rag`, `retrieval-augmented-generation`, `developer-tools`, `fastapi`,
`react`, `typescript`, `ollama`, `faiss`, `bm25`, `information-retrieval`,
`evaluation`, `self-hosted`, `cpu-inference`.
