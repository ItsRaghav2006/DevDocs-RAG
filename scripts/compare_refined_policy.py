"""Small matched-depth Phase 4F comparison, using cached models and a saved index."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from time import perf_counter, process_time

from scripts.compare_development_retrieval import drain
from scripts.run_baseline_experiment import EMBEDDING_REVISION, RERANKER_REVISION
from src.evaluation.baselines import RetrievalBaseline
from src.evaluation.corpus import FASTAPI_SPEC
from src.evaluation.metrics import evaluate_retrieval
from src.evaluation.research_index import canonical_bytes, digest, load_inputs
from src.evaluation.runner import environment, percentile
from src.evaluation.schemas import RankedResult
from src.retrieval.adaptive import AdaptiveConfig
from src.retrieval.resources import InferenceConfig, memory_usage

METRICS = ("recall@10", "mrr@10", "ndcg@10")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--index", type=Path, required=True)
    args = parser.parse_args()
    started = perf_counter()
    deadline = started + 600
    selection = json.loads((args.output / "selection.json").read_bytes())
    if (args.output / "provenance.json").exists():
        raise ValueError("refuse to overwrite a measured run")
    manifest, dataset = load_inputs(Path("data/research"), FASTAPI_SPEC,
                                    Path("benchmarks/fastapi_pilot_v0.1.json"))
    dev = {q.query_id: q for q in dataset.queries if q.split == "dev"}
    queries = [dev[key] for key in selection["query_ids"]]
    records = [json.loads(line) for line in
               (args.index / "research.metadata.jsonl").read_text(encoding="utf-8").splitlines()]
    by_id = {r["chunk_id"]: r for r in records}
    resources = InferenceConfig(cpu_threads=2, cache_capacity=0)
    policy = AdaptiveConfig.model_validate(selection["policy"])
    engine = RetrievalBaseline(
        records, args.index, "reranked", candidate_limit=50, rerank_limit=30, threads=2,
        embedding_revision=EMBEDDING_REVISION, reranker_revision=RERANKER_REVISION,
        reuse_index=True, inference_config=resources, trace_enabled=True)
    engine.adaptive_top_k = 10
    runtime = engine.inference_runtime
    provenance = {
        "label": "preliminary Phase 4F development regression comparison; no held-out requests",
        "selection": selection, "models": engine.models, "environment": environment(),
        "inference": resources.model_dump(), "policy": policy.model_dump(),
        "candidate_depth_per_retriever": 50, "output_depth": 10, "rrf_k": 60,
        "benchmark_sha256": digest(Path("benchmarks/fastapi_pilot_v0.1.json").read_bytes()),
        "corpus_manifest_sha256": digest(canonical_bytes(manifest)),
        "index_hashes": {p.name: digest(p.read_bytes()) for p in args.index.glob("research.*")},
        "script_sha256": digest(Path(__file__).read_bytes()),
        "host": json.loads((args.output / "host.json").read_bytes()),
        "initialization_seconds": perf_counter()-started,
        "limitations": ["one warm pass", "shared process RSS", "fixed configuration order",
                        "trace-informed development subset, not representative sampling"],
    }
    (args.output / "provenance.json").write_bytes(canonical_bytes(provenance))
    reports = {}
    for strategy in ("hybrid", "refined"):
        engine.strategy = "hybrid" if strategy == "hybrid" else "adaptive"
        engine.adaptive_config = policy if strategy == "refined" else None
        warm = perf_counter()
        engine.search(queries[0].question)
        drain(runtime, deadline)
        warmup_ms = (perf_counter()-warm)*1000
        observations = []
        for query in queries:
            if perf_counter() >= deadline:
                raise TimeoutError("ten-minute experiment cap reached")
            drain(runtime, deadline)
            before = runtime.snapshot()["consumption"]
            mark, cpu = perf_counter(), process_time()
            ranked, timings = engine.search(query.question)
            response_ms = (perf_counter()-mark)*1000
            active = runtime.snapshot()["consumption"]["active"]
            drain(runtime, deadline)
            settled_ms = (perf_counter()-mark)*1000
            cpu_ms = (process_time()-cpu)*1000
            after = runtime.snapshot()["consumption"]
            hits = [RankedResult(rank=i, chunk_id=r["chunk_id"],
                                 document_id=by_id[r["chunk_id"]]["doc_id"])
                    for i, r in enumerate(ranked[:10], 1)]
            scores = evaluate_retrieval(query, hits, (10,))
            item = {
                "query_id": query.query_id, "ranked_chunk_ids": [h.chunk_id for h in hits],
                "metrics": {key: scores[key] for key in METRICS}, "response_ms": response_ms,
                "settled_ms": settled_ms, "cpu_ms": cpu_ms, "active_at_response": active,
                "inference_wall_ms": after["inference_wall_ms"]-before["inference_wall_ms"],
                "inference_cpu_ms": after["process_cpu_ms"]-before["process_cpu_ms"],
                "timings_ms": timings, "trace": engine.last_trace.model_dump(mode="json"),
                "memory": memory_usage(),
            }
            observations.append(item)
            with (args.output / f"{strategy}.jsonl").open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(item)+"\n")
            print(strategy, query.query_id, round(response_ms, 2), flush=True)
        metrics = {}
        for key in METRICS:
            values = [q["metrics"][key] for q in observations if q["metrics"][key] is not None]
            metrics[key] = {"mean": sum(values)/len(values) if values else None,
                            "eligible": len(values)}
        reports[strategy] = {
            "metrics": metrics, "queries": observations, "warmup_ms": warmup_ms,
            "response_p50_ms": percentile([q["response_ms"] for q in observations], .5),
            "response_p95_ms": percentile([q["response_ms"] for q in observations], .95),
            "settled_p95_ms": percentile([q["settled_ms"] for q in observations], .95),
            "cpu_seconds": sum(q["cpu_ms"] for q in observations)/1000,
            "inference_wall_ms": sum(q["inference_wall_ms"] for q in observations),
            "inference_cpu_ms": sum(q["inference_cpu_ms"] for q in observations),
            "lifetime_peak_rss_mib": memory_usage()["process_peak_rss_bytes"]/1048576,
        }
    changes = []
    for before, after in zip(reports["hybrid"]["queries"], reports["refined"]["queries"],
                             strict=True):
        changes.append({"query_id": before["query_id"], **{
            key: after["metrics"][key]-before["metrics"][key]
            if after["metrics"][key] is not None else None for key in METRICS},
            "same_chunks": before["ranked_chunk_ids"] == after["ranked_chunk_ids"]})
    (args.output / "summary.json").write_bytes(canonical_bytes(reports))
    with (args.output / "per-query.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(changes[0]))
        writer.writeheader()
        writer.writerows(changes)
    elapsed = perf_counter()-started
    if elapsed >= 600:
        raise TimeoutError("experiment exceeded ten minutes")
    (args.output / "elapsed.json").write_bytes(canonical_bytes({"elapsed_seconds": elapsed}))
    (args.output / "checksums.json").write_bytes(canonical_bytes({
        p.name: digest(p.read_bytes()) for p in args.output.iterdir() if p.is_file()
    }))
    print(json.dumps({"elapsed_seconds": elapsed, "comparison": {
        name: {k: v for k, v in report.items() if k != "queries"}
        for name, report in reports.items()}, "changes": changes}, indent=2))


if __name__ == "__main__":
    main()
