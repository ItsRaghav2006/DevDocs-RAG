# DevDocs RAG

A hybrid search and cited question-answering system for developer documentation.

## Current status

Phase 1 is complete: the repository has a Python 3.11 FastAPI service, a health endpoint, Docker packaging, continuous integration, and an API test. Ingestion, retrieval, generation, and the Streamlit UI will be added only in their respective approved phases.

## Run locally

```powershell
py -3.11 -m venv .venv
.\\.venv\\Scripts\\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
uvicorn src.api.main:app --reload
```

In another terminal:

```powershell
curl http://127.0.0.1:8000/health
pytest
ruff check .
```

Expected health response:

```json
{"status":"healthy"}
```

## Run with Docker

```powershell
docker build -t devdocs-rag .
docker run --rm -p 8000:8000 devdocs-rag
```

Then open `http://127.0.0.1:8000/health`.

## Phase 2: documentation ingestion

The initial corpus is the English Markdown documentation from the official [FastAPI repository](https://github.com/fastapi/fastapi), specifically `docs/en/docs`. It is acquired through a shallow sparse Git checkout, so the raw corpus stays under `data/raw/fastapi/` and is excluded from Git.

Acquire the source documentation:

```powershell
python scripts/acquire_fastapi_docs.py
```

Convert it to JSONL chunks (one record per line):

```powershell
python -m src.ingestion.build_index `
  --input-dir data/raw/fastapi/docs/en/docs `
  --output data/processed/fastapi_chunks.jsonl
```

The defaults are a 400 whitespace-token chunk size and a 50-token overlap. Change them for an experiment without changing code:

```powershell
python -m src.ingestion.build_index `
  --input-dir data/raw/fastapi/docs/en/docs `
  --output data/processed/fastapi_chunks_200.jsonl `
  --chunk-size 200 `
  --chunk-overlap 25
```

Raw source files live in `data/raw/`; generated JSONL lives in `data/processed/`. Each JSONL record contains `chunk_id`, `doc_id`, `source`, `heading_path`, `text`, and `token_count`. The tokenizer is intentionally a deterministic whitespace approximation at this phase; model-token counts will be introduced only when the embedding model is added.

## Phase 3: vector search

Vector search uses `BAAI/bge-small-en-v1.5` with Sentence Transformers, NumPy, and CPU-only FAISS. Document chunks are embedded as-is; user queries receive BGE's retrieval instruction prefix before embedding. All vectors are L2-normalized, allowing FAISS `IndexFlatIP` to perform exact cosine-similarity search.

Install the dependencies, then build the index from the Phase 2 JSONL output:

```powershell
python -m pip install -e ".[dev]"
python -m src.retrieval.build_vector_index `
  --input data/processed/fastapi_chunks.jsonl `
  --output-dir data/index `
  --batch-size 32
```

This writes three generated, Git-ignored files: `fastapi.faiss`, `fastapi.metadata.jsonl`, and `fastapi.manifest.json`. The manifest records the embedding-model identity, vector count, dimension, and a metadata checksum. The API refuses to serve an absent or incompatible artifact set.

Start the API and run a vector-only search:

```powershell
uvicorn src.api.main:app --reload
curl -X POST http://127.0.0.1:8000/search `
  -H "Content-Type: application/json" `
  -d '{"query":"How do I add a dependency before every request?","top_k":5}'
```

`/search` is intentionally vector-only in Phase 3. BM25, fusion, re-ranking, and answer generation are deferred to later approved phases.

## Phase plan

1. Setup - complete
2. Ingestion
3. Vector search
4. Hybrid retrieval and re-ranking
5. Grounded generation
6. Streamlit UI
7. Evaluation
8. Hardening

## Phase 5: local grounded answers with Ollama

Install Ollama for Windows from [ollama.com](https://ollama.com), then download and start the local model:

```powershell
ollama pull qwen2.5:3b
ollama serve
```

Local inference is free, but uses your computer's CPU, memory, and optionally GPU. Docker reaches Windows Ollama through `host.docker.internal`, never `localhost`. Configure:

```text
OLLAMA_BASE_URL=http://host.docker.internal:11434
LLM_MODEL=qwen2.5:3b
LLM_TIMEOUT_SECONDS=120
```

Ask a grounded question after building the retrieval indexes:

```powershell
curl -X POST http://127.0.0.1:8000/ask `
  -H "Content-Type: application/json" `
  -d '{"question":"How do I use FastAPI dependencies?","top_k":5}'
```

The response contains `answer`, `answerable`, numbered-citation sources, and stage timings. Answers without valid citations are replaced with a refusal.

Run checks in Docker:

```powershell
docker compose -f docker-compose.yml -f docker-compose.test.yml run --rm api sh -c "python -m pip install --no-cache-dir '.[dev]' && ruff check ."
docker compose -f docker-compose.yml -f docker-compose.test.yml run --rm api sh -c "python -m pip install --no-cache-dir '.[dev]' && pytest -v"
```
