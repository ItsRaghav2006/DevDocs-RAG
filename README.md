# DevDocs-RAG

**Local documentation search, cited answers, and inspectable RAG experiments.**

![Python 3.11](https://img.shields.io/badge/Python-3.11-3776AB)
![React and TypeScript](https://img.shields.io/badge/UI-React%20%2B%20TypeScript-3178C6)
![CPU compatible](https://img.shields.io/badge/Inference-CPU%20compatible-596579)
![Deployment](https://img.shields.io/badge/Deployment-local%20%2F%20self--hosted-596579)

DevDocs-RAG turns developer documentation into searchable knowledge bases and
answers with source citations. It combines FastAPI, a React/Vite workspace,
hybrid retrieval, and local Ollama inference. An offline evaluation layer makes
retrieval quality, computational cost, provenance, and failure cases inspectable.

**v1.1.0 trusted-local source release:** core document workflows are implemented; advanced
verification and retrieval policies remain experimental. This trusted-machine
application has no authentication or public-cloud deployment guarantee.
See the [final security validation](docs/phase10-security-final.md) for measured results, residual risks and release conditions.
The [release verification report](docs/final-release-verification.md) records the manual findings and regression results. The [acceptance guide](docs/manual-acceptance-v1.1.0.md) describes isolated local review.
The image retains unfixed OS and pip-vendored advisories; the validated offline
installation is not a security clearance for arbitrary networked builds or public deployment.
Post-fix live Ollama regression was deferred because available RAM was insufficient;
automated provider regressions passed. Historical live results are not post-fix verification.

## See the application

![Evaluation Lab with actual saved development results](docs/screenshots/01-evaluation-lab.png)

*Actual Edge capture of saved experiment summaries. These are preliminary
training/development results, not official benchmark scores.*

![Verified Chat and linked evidence](docs/screenshots/06-verified-chat-fixture.png)

*Actual UI with controlled answer/verification responses. This demonstrates the
interface, not live-model accuracy. A real Ollama smoke test is reported separately.*

[Full screenshot gallery](docs/screenshots/README.md): Dashboard, KBs, Documents,
Search, Chat, version comparison, Evaluation Lab, and Settings.

## Why this project

Developer questions depend on exact identifiers, code examples, and library
versions. Fluency alone does not establish documentation support. DevDocs-RAG
keeps passages visible, maps citations to sources, and offers optional checks
and controlled experiments to investigate retrieval and verification failures.

| Capability | Scope |
| --- | --- |
| KB and document management | Isolated KBs; TXT, Markdown, text PDF and DOCX; persistent jobs; reindex and delete |
| Hybrid Search | BGE + FAISS, BM25, RRF, MiniLM cross-encoder; vector-only alternative |
| Grounded Chat | Local Ollama, `[S1]` citations, safe Markdown, source cards, bounded citation retry |
| Retrieval diagnostics | Opt-in bounded candidate scores/ranks, fusion contributions and stage timings |
| Experimental context/policies | Structured chunks, parent context, adaptive routing, recovery, selective reranking; baseline defaults preserved |
| Verified answers | Opt-in claim/citation checks, source hashes, correction, partial answers and abstention; heuristics are not proof of truth |
| Documentation editions | Immutable snapshots, edition selection and change comparison; version-scoped BM25 separate from the hybrid index |
| Executable checks | Explicitly authorized offline Docker runner; no execution endpoint or API Docker socket |
| Evaluation Lab | Validated read-only summaries, compatible comparisons and exports; unavailable metrics stay unavailable |

Phase 9 JointVerify research remains on its separate branch. It is not a completed
release capability, human-validated benchmark, or demonstrated research advance.

## Architecture

```mermaid
flowchart LR
    Browser[React and Vite workspace] --> API[FastAPI]
    API --> KB[Filesystem KB registry and jobs]
    KB --> Index[Parser, chunks, embeddings and indexes]
    API --> Search[FAISS and BM25, RRF, cross-encoder]
    Search --> Context[Selected passages and citations]
    Context --> Ollama[Local Ollama]
    Ollama --> Grounding[Citation checks or opt-in verification]
    Grounding --> Browser
    Reports[Sanitized offline experiment summaries] --> API
    API --> Cache[Persistent Hugging Face cache]
```

Standard Chat retrieves evidence before generation. Verified and versioned paths
are explicit opt-ins; executable checks have a separate offline trust boundary.
[Eight detailed architecture/workflow diagrams](docs/architecture.md) cover every path.

## Local quick start

Prerequisites: Docker Desktop with Linux containers, Docker Compose, Ollama,
and Node.js 24. Local Python development requires **3.11**. Examples use Windows
PowerShell. First setup needs package/model downloads; inference uses local CPU
and RAM, with no paid API key.

```powershell
ollama pull qwen2.5:3b
# Run ollama serve only if the Ollama application is not already serving.

# Repository root
docker compose config --quiet
docker compose --progress plain build api
docker compose -f docker-compose.yml -f docker-compose.lab.yml up -d --no-build api
curl.exe --fail http://localhost:8000/health

# Another terminal
cd ui
npm.cmd ci
npm.cmd run dev -- --host localhost --port 5173 --strictPort
```

Open **http://localhost:5173**. Create a KB, upload a document, wait for **Ready**,
then use Search and Chat. Swagger: **http://localhost:8000/docs**.
The Lab overlay serves five saved aggregate summaries. It does not run experiments.
Fresh checkouts contain no user documents, indexes, or downloaded models.
The read-only FastAPI KB needs [separate initialization](docs/setup.md#fresh-checkout-data-and-persistence).

Compose binds the API to **127.0.0.1:8000** and reaches Windows Ollama through
`host.docker.internal:11434`. Keep `data/kbs`, `data/index`, `data/processed`, and
the named `huggingface_cache` volume when recreating the API. Serve the frontend separately.

### Configuration and API

Copy [`.env.example`](.env.example) to `.env` for settings explicitly forwarded
by Compose. Set `VITE_API_BASE_URL` in `ui/.env.local` before starting/building
Vite if needed. Never put secrets in browser-visible `VITE_*` variables.
`GET /config` exposes public metadata; it does not edit settings.

```powershell
$kb = 'my-docs' # An existing indexed KB
$body = @{ question = 'How is this API configured?'; top_k = 5 } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri "http://localhost:8000/knowledge-bases/$kb/ask" -ContentType application/json -Body $body
```

[Installation and effective configuration](docs/setup.md) ·
[API and errors](docs/api.md) · [Frontend and routing](ui/README.md)

## Measured retrieval results

These historical CPU experiments are **preliminary**. FastAPI annotations are
AI-assisted and provisional. External results use training subsets, not official
test splits. Values below are **nDCG@10**, not accuracy.

| Dataset/protocol | BM25 | Dense | Hybrid RRF | Reranked hybrid |
| --- | ---: | ---: | ---: | ---: |
| FastAPI Phase 1E: 30 development queries, 29 metric-eligible | 0.8951 | 0.9498 | 0.9452 | 0.9558 |
| SciFact: 200 training queries, full candidate corpus | 0.669 | 0.753 | 0.738 | 0.744 |
| StackOverflowQA: 300 training queries, full candidate corpus | 0.632 | 0.777 | 0.734 | 0.542 |

Reranking can be expensive and harmful. On StackOverflowQA, hybrid nDCG@10 fell
from 0.734 to 0.542 with reranking, while p50 increased from 1,007 to 6,516 ms.
On SciFact it improved nDCG@10 modestly but increased p50 from 63 to 6,792 ms.
Dense was the strongest tested external strategy at nDCG@10. Later adaptive
experiments did not establish superiority over hybrid RRF. Different corpus,
cutoff, threading and candidate protocols must not be pooled into one score.

[FastAPI protocol/results](docs/phase1e-baseline-results.md) ·
[External results](docs/external-baseline-results.md) ·
[Adaptive comparison](docs/development-retrieval-comparison.md) ·
[Refinement and settled cost](docs/adaptive-policy-refinement.md)

## Testing and reproducibility

```powershell
# In an activated Python 3.11 virtual environment; install dev extras once
python -m pip install -e ".[dev]"
python -m pytest -v
python -m ruff check .

# From ui/
npm.cmd run lint
npm.cmd run build
node tests/chat-layout.e2e.mjs
node tests/documents-loading.e2e.mjs
```

Edge regressions need Vite and use controlled API fixtures. The Evaluation Lab
test also uses an isolated API: [browser test instructions](ui/README.md#browser-regressions).
[Offline sandbox tests](docs/executable-code-verification.md) require explicit
execution authorization and an existing compatible Docker image.

The [release audit](docs/phase10-release-audit.md) separates passing Linux regression,
post-restart Windows environment failures, live inference, and mocked UI testing.
CI runs Python lint/tests/Docker build and frontend lint/build. Edge is a local check.

## Repository map

```text
src/api/           FastAPI contracts, diagnostics, editions and read-only Lab
src/ingestion/     Extraction, parser, fixed and structured chunking
src/retrieval/     Embeddings, FAISS, BM25, fusion, policies and context
src/generation/    Ollama, grounding, claim checks, correction and abstention
src/evaluation/    Research schemas, metrics, runners, exports and code sandbox
ui/src/            React workspace, services and typed API integration
ui/tests/          Headless Edge regressions
tests/             Backend and evaluation tests
benchmarks/        Small fixtures and sanitized Lab preview
scripts/           Acquisition and report preparation
docs/              Architecture, protocols, security, screenshots and setup
data/              Ignored local KBs, corpora, indexes and raw research
```

## Limitations and next work

- Trusted local, single-process deployment: no authentication or distributed worker.
- PDF needs extractable text; no OCR. Whitespace chunk counts are not model tokens.
- Chat returns complete answers rather than token streams. Conversation messages
  are page-local state, not a persisted server-side chat history; request defaults
  can be saved separately in browser storage.
- Citation validity, content integrity, lexical support and code execution establish
  different properties. None guarantees general semantic correctness.
- Operator-supplied version metadata is not authenticated upstream provenance.
  Missing originals or correct paraphrases can trigger conservative abstention.
- Sandboxes share a kernel/VM; no absolute isolation guarantee. Execution stays offline.
- Raw research artifacts are not shipped. Reproducing historical runs requires their
  inputs and protocols; the bundled Lab report is an aggregate preview.

Next: independent annotation review, controlled joint-verification research on its
separate branch, deployment hardening, and measured resource improvements.
No research superiority or production readiness is claimed.

## Documentation and attribution

[Architecture](docs/architecture.md) · [Security](docs/security.md) ·
[Release notes](docs/release-v1.1.0.md) · [Changelog](CHANGELOG.md) ·
[Evaluation methodology](docs/evaluation.md) · [Lab reproduction](docs/evaluation-lab.md)

**License status:** no project-wide license grant is currently present. Do not
assume an open-source license has been assigned. Dependencies and datasets retain
their owners' licenses: [third-party notices](docs/third-party-notices.md).
Choosing a project license requires maintainer approval.
