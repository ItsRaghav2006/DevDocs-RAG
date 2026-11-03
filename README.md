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

## Phase plan

1. Setup - complete
2. Ingestion
3. Vector search
4. Hybrid retrieval and re-ranking
5. Grounded generation
6. Streamlit UI
7. Evaluation
8. Hardening
