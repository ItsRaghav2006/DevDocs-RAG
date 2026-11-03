# DevDocs RAG: Hybrid Search and Cited Q&A System

This repository implements the project specification supplied by the project owner. The canonical source is the accompanying PDF specification.

## Stack

- Python 3.11
- FastAPI and Uvicorn
- Sentence Transformers, FAISS, BM25, Reciprocal Rank Fusion, and a Cross-Encoder
- A pluggable LLM provider for grounded cited answers
- Streamlit, pytest, Docker, and GitHub Actions

## System goal

Index developer documentation, retrieve relevant passages through vector, keyword, and hybrid search, optionally re-rank candidates, and produce concise answers grounded in retrieved passages with numbered citations. The system must decline to answer when the evidence does not support an answer.

## Required data flow

Offline ingestion parses Markdown, chunks it while retaining metadata, produces embeddings and a FAISS index, and builds a BM25 index using the same chunk identifiers. The online API retrieves candidates, fuses hybrid results with RRF (initial k=60), optionally cross-encoder re-ranks them, and later supplies passages to the answer generator.

## API configuration endpoint

`GET /config` returns the active, non-secret retrieval configuration used for experiments. It may expose model names and numeric retrieval settings, but must never expose API keys, passwords, database URLs, or other credentials.

## Build phases

1. Setup: repository, Python environment, FastAPI health endpoint, Docker, deployment.
2. Ingestion: corpus acquisition, Markdown parser, chunker, and tests.
3. Vector search: embeddings, FAISS, vector-mode `/search`.
4. Hybrid retrieval: BM25, RRF, cross-encoder, retrieval modes.
5. Generation: grounded prompt, pluggable LLM client, cited `/ask`.
6. UI: Streamlit answer, sources, and timing display.
7. Evaluation: fixed question set and Recall@k, MRR, NDCG experiments.
8. Hardening: CI, load testing, caching, final documentation, and architecture image.

Only one phase may be implemented at a time with explicit approval before beginning the next phase.
