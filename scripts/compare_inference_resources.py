"""Small offline CPU thread comparison using cached models and synthetic passages."""
from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
from pathlib import Path
from statistics import median
from time import perf_counter, process_time

import numpy as np

from scripts.run_baseline_experiment import EMBEDDING_REVISION, RERANKER_REVISION
from src.retrieval.embeddings import DEFAULT_EMBEDDING_MODEL, EmbeddingService
from src.retrieval.reranker import DEFAULT_RERANK_MODEL, CrossEncoderReranker
from src.retrieval.resources import InferenceConfig, InferenceRuntime, memory_usage

DOCUMENTS = [
    "FastAPI dependencies use Depends to share reusable request logic.",
    "Pydantic models validate request bodies and document JSON schemas.",
    "Use HTTPException with status_code 404 for missing resources.",
    "Async functions await network operations without blocking other tasks.",
    "Path parameters identify resources while query parameters filter responses.",
    "Application lifespan initializes resources and cleans up on shutdown.",
]
QUERIES = ["How do FastAPI dependencies work?", "How are request bodies validated?",
           "How do I return a missing resource error?"]


def main():
    from sentence_transformers import CrossEncoder, SentenceTransformer

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--threads", type=int, choices=(1, 2, 4), required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise ValueError("performance output already exists")
    args.output.mkdir(parents=True)
    started, cpu = perf_counter(), process_time()
    config = InferenceConfig(cpu_threads=args.threads, embedding_batch_size=8, rerank_batch_size=8,
                             timeout_seconds=30)
    runtime = InferenceRuntime(config)
    model = SentenceTransformer(DEFAULT_EMBEDDING_MODEL, device="cpu", revision=EMBEDDING_REVISION,
                                local_files_only=True)
    cross = CrossEncoder(DEFAULT_RERANK_MODEL, device="cpu", revision=RERANKER_REVISION,
                         local_files_only=True)
    load_ms = (perf_counter()-started)*1000
    embedder = EmbeddingService(model=model, resources=runtime, model_revision=EMBEDDING_REVISION)
    reranker = CrossEncoderReranker(model=cross, resources=runtime)
    vectors = embedder.embed_documents(DOCUMENTS)
    passages = [{"chunk_id": str(i), "text": text} for i, text in enumerate(DOCUMENTS)]
    embedder.embed_queries(QUERIES)
    reranker.rerank(QUERIES[0], passages)
    query_times, rerank_times = [], []
    for _ in range(5):
        runtime.clear_query_cache()
        mark = perf_counter()
        queries = embedder.embed_queries(QUERIES)
        query_times.append((perf_counter()-mark)*1000)
        mark = perf_counter()
        rankings = [
            [row["chunk_id"] for row in reranker.rerank(query, passages)] for query in QUERIES
        ]
        rerank_times.append((perf_counter()-mark)*1000)
    hits_before = runtime.snapshot()["consumption"]["cache_hits"]
    cached = []
    for _ in range(5):
        mark = perf_counter()
        embedder.embed_queries(QUERIES)
        cached.append((perf_counter()-mark)*1000)
    result = {
        "configuration": config.model_dump(), "model_initialization_ms": load_ms,
        "embedding_batch_median_ms": median(query_times),
        "rerank_three_queries_median_ms": median(rerank_times),
        "embedding_queries_per_second": 3000/median(query_times),
        "rerank_queries_per_second": 3000/median(rerank_times),
        "cached_query_batch_median_ms": median(cached),
        "measured_cached_hits": runtime.snapshot()["consumption"]["cache_hits"]-hits_before,
        "dense_rankings": np.argsort(-(queries @ vectors.T), axis=1, kind="stable").tolist(),
        "reranked_rankings": rankings, "elapsed_seconds": perf_counter()-started,
        "process_cpu_seconds": process_time()-cpu, "resources": runtime.snapshot(),
        "memory": memory_usage(), "embedding_revision": model[0].auto_model.config._commit_hash,
        "reranker_revision": cross.model.config._commit_hash,
        "packages": {name: importlib.metadata.version(name) for name in
                     ("torch", "sentence-transformers", "numpy")},
        "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "scope": "five warm repetitions; 3 fixed queries, 6 short synthetic passages; no index",
    }
    (args.output/"result.json").write_text(json.dumps(result, indent=2)+"\n", encoding="utf-8")
    print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
