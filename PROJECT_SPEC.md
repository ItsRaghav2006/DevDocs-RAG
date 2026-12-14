# DevDocs-RAG architecture

DevDocs-RAG is a local retrieval-augmented search and question-answering application for developer documentation. The [README](README.md) describes the supported setup.

## Components

| Component | Implementation |
| --- | --- |
| Frontend | React, TypeScript, Vite, and React Router. Dashboard, Knowledge Bases, Documents, Search, Chat, Evaluation Lab, and Settings. |
| API | Python 3.11, FastAPI, and Uvicorn. Global and KB-scoped retrieval, KB management, document uploads, indexing status, and grounded answers. |
| Ingestion | TXT, Markdown, PDF with extractable text, and DOCX. Uploaded documents are chunked and indexed through an in-process job queue. |
| Retrieval | BGE embeddings, FAISS cosine-similarity search using normalized vectors, and BM25. Hybrid retrieval combines rankings with reciprocal rank fusion and scores candidates with a MiniLM cross-encoder. |
| Generation | Ollama using `qwen2.5:3b` by default. Answers use retrieved passages, and source markers such as `[S1]` refer to entries in the returned source list. |
| Deployment | Local Docker Compose API with CPU-only PyTorch and a persisted Hugging Face cache. The frontend is served separately. |

## Data flow

1. A user creates a writable KB and uploads documents. The backend stores the upload, record, and indexing job in that KB's directory. The built-in FastAPI KB uses a separately prepared corpus and index and is read-only.
2. The indexer extracts text, chunks it, embeds it, and writes the per-KB FAISS index and passage metadata. The processed corpus also provides the text for BM25. Jobs expose queued, processing, ready, or failed status.
3. Search ranks passages in the selected KB by default with hybrid retrieval. The API also supports explicit vector-only search. Search responses expose ranked passages, scores, and timings.
4. Chat sends the selected KB and question to the API. The API retrieves passages, calls Ollama, checks citation markers, and can retry once for missing citations. An unanswerable response is returned when a usable grounded answer is unavailable. Chat opens the corresponding source card for a citation.

## Storage and runtime

The Compose service uses bind mounts for the built-in corpus and index plus writable KB data. The named `huggingface_cache` volume holds the embedding and reranking downloads. Keep these mounts when recreating the API. Startup recovery requeues eligible queued jobs, marks interrupted processing as failed, and can restore an available valid index.

This deployment is intended for one API process on a trusted local machine. The API has no authentication. It uses local files and an in-process queue rather than a shared database or distributed worker.

## Configuration and verification

`GET /health` reports process liveness. `GET /config` exposes non-secret retrieval settings, informational defaults, and the provider identifier taken from the generation implementation. The [configuration reference](README.md#configuration) explains which values control execution.

Backend verification uses pytest and Ruff. Frontend verification uses ESLint, the TypeScript/Vite production build, and a standalone mocked Edge regression for Documents. The current CI workflow runs Python checks and a Docker build, plus a separate Node.js 24 job for frontend lint and build. The Edge regression does not run in CI.

## v1.1.0 opt-in and offline boundaries

The release adds bounded retrieval diagnostics, immutable documentation editions,
claim/citation verification, bounded correction and explicit abstention. These do
not change standard Search/Ask defaults. Versioned search uses edition-scoped BM25
rather than filtering the production hybrid index. Source integrity does not prove
publisher authenticity or semantic truth.

Adaptive retrieval, failure recovery, selective reranking and executable code
verification have offline research interfaces. The production API cannot execute
code or access Docker. The Evaluation Lab reads bounded sanitized result artifacts;
it does not launch experiments. Phase 9 JointVerify work remains on its research
branch and is outside this release. See [architecture](docs/architecture.md),
[API](docs/api.md), and [release verification](docs/phase10-release-audit.md).
