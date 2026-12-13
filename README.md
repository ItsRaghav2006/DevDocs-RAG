# DevDocs-RAG

## v1.1.0 development preview

This branch previews the Evaluation Lab, retrieval diagnostics, versioned source
snapshots, and optional answer verification and correction. It is intended for
local research and demonstrations. The included FastAPI comparison uses a
provisional, AI-assisted development set and supports comparisons within that run.
Adaptive experiments, benchmark execution, and sandboxed Python verification run
offline. See the [preview setup](docs/evaluation-lab.md) and
[third-party notices](docs/third-party-notices.md).

After building the current branch, start Compose with the optional read-only
Lab summary mount. The frontend's **Evaluation Lab** page opens the bundled
aggregate report without model inference or a corpus download.

```powershell
docker compose -f docker-compose.yml -f docker-compose.lab.yml up -d api
```

The local API can also load the bundled summary by setting
`DEVDOCS_LAB_DIR=benchmarks/lab-preview` in its environment before starting Uvicorn.

Research corpus acquisition and provenance for offline evaluation are documented in
[docs/research-corpus.md](docs/research-corpus.md).
The provisional pilot benchmark and its annotation method are documented in
[docs/pilot-benchmark.md](docs/pilot-benchmark.md).
Offline retrieval runner commands and experiment methodology are documented in
[docs/offline-retrieval-evaluation.md](docs/offline-retrieval-evaluation.md).

DevDocs-RAG is a local documentation search and question-answering application. The React frontend uses a FastAPI backend to manage knowledge bases, index documents, search passages, and generate cited answers through Ollama. Hybrid search combines FAISS vector retrieval and BM25 with reciprocal rank fusion and cross-encoder reranking.

The standard workflow is to create a knowledge base, upload TXT, Markdown, PDF, or DOCX files, and wait for indexing to report **Ready**. Use Search to inspect ranked passages and Chat to ask questions. Citations such as `[S1]` open the matching source card. A separate, read-only FastAPI documentation KB requires the corpus and index described below.

## Local quick start with Docker Compose

Use Docker Desktop with Compose and Linux containers, Ollama, and Node.js 24 with npm. The optional built-in corpus setup also uses Git and Python 3.11 on the host. The examples use Windows PowerShell. Run them from the repository root unless indicated otherwise.

1. Start Ollama on the host. If it is not already running, run `ollama serve` in a separate terminal. Download the default model with `ollama pull qwen2.5:3b`.
2. Build and start the API.
   ```powershell
   docker compose config --quiet
   docker compose --progress plain build api
   docker compose up -d --no-build api
   curl.exe --fail http://localhost:8000/health
   ```
3. In another terminal, start the frontend.
   ```powershell
   cd ui
   npm.cmd ci
   npm.cmd run dev -- --host localhost --port 5173 --strictPort
   ```
4. Open `http://localhost:5173`. Create a KB and upload a small document to exercise indexing, Search, and Chat. API documentation is available at `http://localhost:8000/docs`.

The API connects to host Ollama at `http://host.docker.internal:11434` by default. The Compose build uses a CPU-only PyTorch wheel for retrieval. Ollama runs separately and uses the host's resources. The first indexing or search operation may need to download the retrieval models. The health endpoint reports API liveness. Model availability and index readiness are checked when the corresponding operation runs.

The API has no authentication. Docker Compose binds port 8000 to `127.0.0.1` on the host, so use this setup on a trusted local machine. An existing API container must be recreated for a changed port binding to take effect.

## Fresh-checkout data and persistence

User-created KBs can be used immediately. To enable the built-in `fastapi` KB, prepare the official FastAPI documentation from a fresh checkout. Run the corpus acquisition once, since it expects the destination to be absent. The one-off ingestion container mounts a separate writable path for its output. The running API sees the same processed directory through its normal read-only mount.

```powershell
py -3.11 scripts/acquire_fastapi_docs.py
docker compose run --rm --no-deps -v "${PWD}/data/raw:/work/raw:ro" -v "${PWD}/data/processed:/work/processed" api python -m src.ingestion.build_index --input-dir /work/raw/fastapi/docs/en/docs --output /work/processed/fastapi_chunks.jsonl
docker compose run --rm --no-deps api python -m src.retrieval.build_vector_index --input data/processed/fastapi_chunks.jsonl --output-dir data/index --index-name fastapi
```

Prepare these files before first searching the built-in KB. The acquisition script uses Git sparse checkout. The ingestion CLI defaults to 400 whitespace-counted tokens per chunk with an overlap of 50. Use `--chunk-size` and `--chunk-overlap` to set these values when generating the built-in corpus.

| Location | Contents |
| --- | --- |
| `data/raw/fastapi` | Local FastAPI documentation checkout |
| `data/processed` | Built-in corpus JSONL, mounted read-only at `/app/data/processed` |
| `data/index` | Built-in FAISS index, metadata JSONL, and manifest, mounted at `/app/data/index` |
| `data/kbs` | Writable KB registry, uploaded files, processed chunks, indexes, and job records, mounted at `/app/data/kbs` |
| Compose volume `huggingface_cache` | Model downloads, mounted at `/root/.cache/huggingface` and reused across API recreations |

The data directories and model cache are local artifacts. Keep the mounts and the named volume when recreating the API. Select a writable KB for uploads. PDF ingestion requires extractable text. Run OCR on image-only scans before uploading.

## API examples

`/search` defaults to hybrid retrieval. To request vector-only search, set `mode` to `vector`. The examples use the built-in KB, so its corpus and index must be prepared first.

```powershell
$search = @{ query = 'How do I declare a dependency?'; mode = 'hybrid'; top_k = 5 } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://localhost:8000/knowledge-bases/fastapi/search -ContentType application/json -Body $search

$ask = @{ question = 'How do I declare a dependency?'; top_k = 5 } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://localhost:8000/knowledge-bases/fastapi/ask -ContentType application/json -Body $ask
```

Ask responses include an answer, an `answerable` flag, ordered sources, and timings. Citation numbers refer to that ordered source list. The API can retry once for missing citations and returns an unanswerable response when a usable grounded answer is unavailable.

## Configuration

Copy [`.env.example`](.env.example) to the repository root as `.env` for optional Compose overrides. Compose passes only the variables listed in its service configuration. For a directly launched API, set variables in the shell before starting Uvicorn. The frontend reads its own Vite environment from `ui/`.

### Effective settings

| Variable | Scope and default | Effect |
| --- | --- | --- |
| `OLLAMA_BASE_URL` | API and Compose. `http://host.docker.internal:11434` | Ollama address. For a directly launched API with Ollama on the same host, use `http://127.0.0.1:11434`. |
| `LLM_MODEL` | API and Compose. `qwen2.5:3b` | Ollama model name |
| `LLM_TIMEOUT_SECONDS` | API and Compose. `120` | Per-attempt limit within the shared 300-second answer budget |
| `MAX_UPLOAD_SIZE_BYTES` | API and Compose. `10485760` | Maximum upload size per file, 10 MiB by default |
| `CORS_ALLOWED_ORIGINS` | API and Compose. `http://localhost:5173` | Comma-separated browser origins, including scheme and port |
| `HF_HOME` | Hugging Face cache location. Compose sets `/root/.cache/huggingface` | Model cache location backed by the Compose volume |
| `KB_ROOT` | Direct API environment. Repository-level `data/kbs` with the standard checkout | Writable KB data and registry location |
| `VECTOR_INDEX_DIR` | Direct API environment. `data/index` | Built-in KB FAISS index directory |
| `PROCESSED_CHUNKS_PATH` | Direct API environment. `data/processed/fastapi_chunks.jsonl` | Built-in KB corpus used by BM25 |
| `EMBEDDING_MODEL` | Direct API environment. `BAAI/bge-small-en-v1.5` | Expected embedding model during retrieval. It must match index metadata. Writable KB indexing uses the default embedding model. |
| `RERANK_MODEL` | Direct API environment. `cross-encoder/ms-marco-MiniLM-L-6-v2` | Cross-encoder model used for hybrid search |
| `TOP_N_CANDIDATES`, `RERANK_CANDIDATES`, `RRF_K` | Direct API environment. `50`, `30`, `60` | Candidates per retriever, fused candidates passed to reranking, and RRF rank constant |
| `VITE_API_BASE_URL` | Frontend. `http://localhost:8000` | API base URL used for requests and Swagger links. Set it before starting Vite or building the frontend. |

The API settings above marked **Direct API environment** are read from the process environment. The current Compose file does not forward them from the root `.env`.

### Informational metadata

`GET /config` reports the provider from the generation implementation. `LLM_PROVIDER` is not a provider-selection variable. `CHUNK_SIZE`, `CHUNK_OVERLAP`, and `FINAL_TOP_K` affect reported metadata only. Configure built-in corpus chunking through the CLI. Upload indexing uses the default chunking configuration, and requests control result count through `top_k`, which defaults to 5.

## Development checks

The [offline evaluation contracts](docs/evaluation.md) describe the versioned
research schemas and deterministic retrieval metrics. The included synthetic
fixture verifies metric calculations; it is not a published benchmark.

For local backend development, use Python 3.11. From the repository root in PowerShell:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
python -m pytest -v
ruff check .
```

To launch the API directly after activating the environment:

```powershell
$env:OLLAMA_BASE_URL = 'http://127.0.0.1:11434'
python -m uvicorn src.api.main:app --reload
```

The production Docker image excludes development extras. This alternative installs the declared test extras in a disposable Compose test container and uses an isolated KB root.

```powershell
docker compose -f docker-compose.yml -f docker-compose.test.yml run --rm --no-deps -e KB_ROOT=/tmp/devdocs-test-kbs api sh -c "python -m pip install '.[dev]' && python -m pytest -v && python -m ruff check ."
```

From `ui/` in Windows PowerShell, run `npm.cmd run lint` and `npm.cmd run build`. With Edge installed and Vite running at `http://localhost:5173`, run `node tests/documents-loading.e2e.mjs` for the mocked Documents regression. See the [frontend guide](ui/README.md) for setup and routing requirements.

The current GitHub Actions workflow runs Python lint, pytest with coverage, and a Docker build in one job. A separate Node.js 24 job runs `npm ci`, `npm run lint`, and `npm run build` from `ui/`. The Edge Documents regression is a local check and does not run in CI.
