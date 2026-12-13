"""Controlled seven-way FastAPI development comparison using a read-only saved index."""
from __future__ import annotations

import argparse
import csv
import json
import random
from pathlib import Path
from threading import Event, Thread
from time import perf_counter, process_time, time

from scripts.run_baseline_experiment import EMBEDDING_REVISION, RERANKER_REVISION
from src.evaluation.baselines import RetrievalBaseline
from src.evaluation.corpus import FASTAPI_SPEC
from src.evaluation.metrics import aggregate_query_metrics, evaluate_retrieval
from src.evaluation.research_index import canonical_bytes, digest, load_inputs
from src.evaluation.runner import environment, percentile
from src.evaluation.schemas import RankedResult
from src.retrieval.adaptive import AdaptiveConfig
from src.retrieval.resources import InferenceConfig, memory_usage

STRATEGIES = ("bm25", "dense", "hybrid", "reranked", "adaptive",
              "adaptive_recovery", "adaptive_recovery_selective")


def policies():
    return {
        "adaptive": AdaptiveConfig(),
        "adaptive_recovery": AdaptiveConfig.model_validate({"recovery": {}}),
        "adaptive_recovery_selective": AdaptiveConfig.model_validate(
            {"recovery": {}, "reranking_policy": {}}),
    }


def drain(runtime, deadline):
    while runtime.snapshot()["consumption"]["active"]:
        if perf_counter() >= deadline:
            raise TimeoutError("experiment budget expired while settling model work")
        Event().wait(.01)


def evaluate_subset(dataset, records, observations):
    by_id = {record["chunk_id"]: record for record in records}
    queries = {query.query_id: query for query in dataset.queries}
    for item in observations:
        ranked = [RankedResult(rank=i, chunk_id=key, document_id=by_id[key]["doc_id"])
                  for i, key in enumerate(item["ranked_chunk_ids"], 1)]
        item["metrics"] = evaluate_retrieval(queries[item["query_id"]], ranked, (10,))
    return {key: value.model_dump() for key, value in
            aggregate_query_metrics(row["metrics"] for row in observations).items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("smoke", "full"), required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--index", type=Path, required=True)
    args = parser.parse_args()
    startup = perf_counter()
    budget = json.loads((args.output.parent/"budget.json").read_bytes())
    deadline = startup + max(0, budget["started_epoch"]+1200-time()-10)
    args.output.mkdir(parents=True, exist_ok=False)
    manifest, dataset = load_inputs(Path("data/research"), FASTAPI_SPEC,
                                    Path("benchmarks/fastapi_pilot_v0.1.json"))
    development = [q for q in dataset.queries if q.split == "dev"]
    shuffled = random.Random(0).sample(
        sorted(development, key=lambda q: q.query_id), len(development)
    )
    if args.mode == "smoke":
        selected = shuffled[:2]
    else:
        selection = json.loads((args.output.parent/"selection.json").read_bytes())
        mapping = {q.query_id: q for q in development}
        selected = [mapping[key] for key in selection["query_ids"]]
    records = [json.loads(line) for line in
               (args.index/"research.metadata.jsonl").read_text(encoding="utf-8").splitlines()]
    resources = InferenceConfig(cpu_threads=2, embedding_batch_size=32, rerank_batch_size=32,
                                cache_capacity=0, timeout_seconds=30)
    engine = RetrievalBaseline(
        records, args.index, "reranked", candidate_limit=50, rerank_limit=30, threads=2,
        embedding_revision=EMBEDDING_REVISION, reranker_revision=RERANKER_REVISION,
        reuse_index=True, inference_config=resources, trace_enabled=True)
    engine.adaptive_top_k = 10
    runtime = engine.inference_runtime
    initialization = perf_counter()-startup
    policy = policies()
    provenance = {
        "label": "preliminary provisional FastAPI development comparison",
        "benchmark_sha256": digest(Path("benchmarks/fastapi_pilot_v0.1.json").read_bytes()),
        "corpus_manifest_sha256": digest(canonical_bytes(manifest)),
        "index_hashes": {p.name: digest(p.read_bytes()) for p in args.index.glob("research.*")},
        "index_path": str(args.index), "models": engine.models, "environment": environment(),
        "inference": resources.model_dump(),
        "policies": {k: v.model_dump() for k, v in policy.items()},
        "initialization_seconds": initialization, "selected": [q.query_id for q in selected],
        "mode": args.mode,
        "host_git": json.loads((args.output.parent/"host-git.json").read_bytes()),
        "script_sha256": digest(Path(__file__).read_bytes()),
        "output_window": "first 10 chunks, then existing unique-document metrics at K=10",
        "cache": "query cache disabled; models shared; disk cache uncontrolled",
    }
    (args.output/"provenance.json").write_bytes(canonical_bytes(provenance))
    reports = {}
    for strategy in STRATEGIES:
        engine.strategy = strategy if strategy in STRATEGIES[:4] else "adaptive"
        engine.adaptive_config = policy.get(strategy)
        vector, sparse = engine.vector, engine.bm25
        if strategy == "bm25":
            engine.vector = None
        if strategy == "dense":
            engine.bm25 = None
        observations = []
        try:
            drain(runtime, deadline)
            # One fixed development warmup, recorded separately from measured requests.
            warm_start = perf_counter()
            engine.search(selected[0].question)
            drain(runtime, deadline)
            warmup_seconds = perf_counter()-warm_start
            for query in selected:
                if perf_counter() >= deadline:
                    raise TimeoutError("experiment runtime limit reached")
                drain(runtime, deadline)
                observed_memory = [memory_usage()["process_rss_bytes"] or 0]
                stop = Event()

                def sample():
                    while not stop.wait(.01):
                        observed_memory.append(memory_usage()["process_rss_bytes"] or 0)

                sampler = Thread(target=sample, daemon=True)
                sampler.start()
                started, cpu = perf_counter(), process_time()
                try:
                    ranked, timings = engine.search(query.question)
                    response_ms = (perf_counter()-started)*1000
                    drain(runtime, deadline)
                    settled_ms = (perf_counter()-started)*1000
                    cpu_ms = (process_time()-cpu)*1000
                finally:
                    stop.set()
                    sampler.join()
                trace = engine.last_trace
                item = {
                    "query_id": query.query_id, "category": query.category,
                    "ranked_chunk_ids": [r["chunk_id"] for r in ranked[:10]],
                    "response_ms": response_ms, "settled_ms": settled_ms, "cpu_ms": cpu_ms,
                    "observed_peak_rss_bytes": max(observed_memory),
                    "stage_timings_ms": timings, "trace": trace.model_dump(mode="json"),
                }
                observations.append(item)
                with (args.output/f"{strategy}.jsonl").open("a", encoding="utf-8") as stream:
                    stream.write(json.dumps(item, ensure_ascii=False)+"\n")
                print(args.mode, strategy, query.query_id, round(response_ms, 1), flush=True)
            aggregate = evaluate_subset(dataset, records, observations)
            selective = [r["trace"].get("selective_reranking") for r in observations]
            recovery = [r["trace"].get("recovery") for r in observations]
            reranked_counts = [
                next((s["candidate_count"] for s in row["trace"]["stages"]
                      if s["name"] == "cross_encoder"), 0) for row in observations]
            model_pairs = [
                row["trace"].get("routing", {}).get("resources", {}).get(
                    "reranked_count", reranked_counts[i])
                for i, row in enumerate(observations)
            ]
            reports[strategy] = {
                "metrics": aggregate, "queries": observations, "warmup_seconds": warmup_seconds,
                "p50_ms": percentile([q["response_ms"] for q in observations], .5),
                "p95_ms": percentile([q["response_ms"] for q in observations], .95),
                "settled_p95_ms": percentile([q["settled_ms"] for q in observations], .95),
                "cpu_seconds": sum(q["cpu_ms"] for q in observations)/1000,
                "cpu_one_core_percent": 100*sum(q["cpu_ms"] for q in observations) /
                                        sum(q["settled_ms"] for q in observations),
                "observed_peak_rss_mib": max(q["observed_peak_rss_bytes"]
                                             for q in observations)/1048576,
                "lifetime_peak_rss_mib": memory_usage()["process_peak_rss_bytes"]/1048576,
                "reranking_frequency": sum(n > 0 for n in model_pairs)/len(observations),
                "mean_rerank_candidates": sum(model_pairs)/len(observations),
                "pair_reduction_vs_standard_30": 1-sum(model_pairs)/(30*len(observations)),
                "recovery_accepted": sum(a["outcome"] == "accepted" for r in recovery if r
                                         for a in r["attempts"]),
                "recovery_attempts": sum(len(r["attempts"]) for r in recovery if r),
                "unresolved_queries": sum(bool(r["unresolved_reasons"]) for r in recovery if r),
                "fallback_queries": sum(any(d["action"] == "fallback" for d in
                    r["trace"].get("routing", {}).get("decisions", [])) for r in observations),
                "selective_outcomes": {outcome: sum(bool(r) and r["outcome"] == outcome
                                                   for r in selective)
                                       for outcome in ("bypass", "accepted", "fallback")},
            }
            (args.output/f"{strategy}.json").write_bytes(canonical_bytes(reports[strategy]))
        finally:
            engine.vector, engine.bm25 = vector, sparse
    (args.output/"summary.json").write_bytes(canonical_bytes(reports))
    (args.output/"elapsed.json").write_bytes(canonical_bytes(
        {"elapsed_seconds": perf_counter()-startup, "initialization_seconds": initialization}))
    (args.output/"checksums.json").write_bytes(canonical_bytes({
        p.name: digest(p.read_bytes()) for p in args.output.iterdir() if p.is_file()
    }))
    with (args.output/"metrics.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["configuration", "recall@10", "mrr@10", "ndcg@10", "p50_ms", "p95_ms"])
        for name, report in reports.items():
            writer.writerow([name, *[report["metrics"][m]["mean"] for m in
                                     ("recall@10", "mrr@10", "ndcg@10")],
                             report["p50_ms"], report["p95_ms"]])


if __name__ == "__main__":
    main()
