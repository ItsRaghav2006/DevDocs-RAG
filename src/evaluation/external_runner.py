"""Training-only external experiments with shared native-unit research indexes."""
from __future__ import annotations

import argparse
import copy
import csv
import json
import os
import random
import tempfile
from pathlib import Path
from time import perf_counter, process_time

from scripts.run_baseline_experiment import EMBEDDING_REVISION, RERANKER_REVISION
from src.evaluation.baselines import BASELINES, RetrievalBaseline
from src.evaluation.external import ExternalProvenance, adapt_rows, evaluate_external
from src.evaluation.research_index import canonical_bytes, digest
from src.evaluation.runner import environment, percentile

SIZES = {"scifact": 200, "stackoverflow": 300}
SETTINGS = {
    "candidate_limit": 50, "rerank_limit": 30, "rrf_k": 60, "batch_size": 32,
    "embedding_revision": EMBEDDING_REVISION, "reranker_revision": RERANKER_REVISION,
    "seed": 0, "threads": 1,
}


def load_training(root: Path, name: str):
    directory = root / "converted" / name
    source = ExternalProvenance.model_validate_json(
        (directory / "provenance-train.json").read_bytes()
    )
    if source.split != "train":
        raise ValueError("only official training qrels are permitted")
    rows = []
    for filename in ("corpus.jsonl", "queries.jsonl", "qrels/train.jsonl"):
        data = (directory / filename).read_bytes()
        if digest(data) != source.file_sha256[filename]:
            raise ValueError(f"checksum mismatch: {filename}")
        rows.append([json.loads(line) for line in data.splitlines() if line.strip()])
    return adapt_rows(*rows, source)


def select_queries(benchmark, count: int, seed: int) -> list[str]:
    if benchmark.provenance.split != "train":
        raise ValueError("training split required")
    return sorted(random.Random(seed).sample(benchmark.evaluation_query_ids, count))


def search_strategy(engine, strategy: str, query: str):
    # Share the exact sparse index, vector index and models; production code stays unchanged.
    original = engine.strategy, engine.vector, engine.bm25
    try:
        engine.strategy = strategy
        if strategy == "bm25":
            engine.vector = None
        if strategy == "dense":
            engine.bm25 = None
        return engine.search(query)
    finally:
        engine.strategy, engine.vector, engine.bm25 = original


def write_json(path: Path, value) -> None:
    data = canonical_bytes(value)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)


def execute(
    root: Path, output: Path, name: str, smoke: bool, host_git: dict, trace: bool = False
) -> dict:
    import resource

    benchmark = load_training(root, name)
    selected = select_queries(benchmark, SIZES[name], 0)
    output.mkdir(parents=True, exist_ok=True)
    selection = {"seed": 0, "split": "train", "query_ids": selected}
    selection_path = output / "selection.json"
    if selection_path.exists():
        if json.loads(selection_path.read_bytes()) != selection:
            raise ValueError("existing query selection differs")
    else:
        write_json(selection_path, selection)
    records = benchmark.retrieval_records()
    if smoke:
        # Representative seeded units; this is a cost diagnostic, never a benchmark score.
        records = random.Random(0).sample(records, 128)
    started, cpu = perf_counter(), process_time()
    reuse_index = (output / "research.manifest.json").exists()
    if reuse_index:
        checks = json.loads((output / "index-checksums.json").read_bytes())
        if any(digest((output / filename).read_bytes()) != expected
               for filename, expected in checks.items()):
            raise ValueError("existing index checksums differ")
    engine = RetrievalBaseline(records, output, "reranked", reuse_index=reuse_index, **SETTINGS)
    engine.trace_enabled = trace
    construction = {"wall_ms": (perf_counter()-started)*1000,
                    "cpu_ms": (process_time()-cpu)*1000, "stages_ms": engine.build_timings_ms}
    index_hashes = {p.name: digest(p.read_bytes()) for p in output.iterdir() if p.is_file()}
    index_hashes = {name: value for name, value in index_hashes.items()
                    if name in {"chunks.json", "research.faiss", "research.manifest.json",
                                "research.metadata.jsonl"}}
    if not reuse_index:
        write_json(output / "index-checksums.json", index_hashes)
    runs = {}
    for strategy in BASELINES:
        warmup_start = perf_counter()
        search_strategy(engine, strategy, benchmark.queries[selected[0]])
        warmup_ms = (perf_counter()-warmup_start)*1000
        checkpoint = output / f"{strategy}.checkpoint.json"
        prior = json.loads(checkpoint.read_bytes()) if checkpoint.exists() else {}
        observations = prior.get("queries", [])
        if any((item.get("trace") is not None) != trace for item in observations):
            raise ValueError("checkpoint tracing setting differs; use a new output directory")
        failures = prior.get("failures", [])
        completed = {item["query_id"] for item in observations + failures}
        if not completed <= set(selected):
            raise ValueError("checkpoint contains queries outside selection")
        scores = {
            item["query_id"]: {
                result["doc_id"]: float(len(item["ranked"]) - rank)
                for rank, result in enumerate(item["ranked"])
            } for item in observations
        }
        for query_id in selected[:3] if smoke else selected:
            if query_id in completed:
                continue
            started, cpu = perf_counter(), process_time()
            try:
                ranked, timings = search_strategy(engine, strategy, benchmark.queries[query_id])
                # Scores encode returned ordering, preserving stable production tie order.
                scores[query_id] = {item["doc_id"]: float(len(ranked)-i)
                                    for i, item in enumerate(ranked)}
                observations.append({"query_id": query_id, "ranked": ranked,
                                     "wall_ms": (perf_counter()-started)*1000,
                                     "cpu_ms": (process_time()-cpu)*1000, "stages_ms": timings})
                if engine.last_trace is not None:
                    observations[-1]["trace"] = engine.last_trace.model_dump(mode="json")
            except Exception as exc:
                failures.append({"query_id": query_id, "error": str(exc)})
            write_json(checkpoint, {"queries": observations, "failures": failures})
            if len(failures) >= 3:
                raise RuntimeError("persistent query failures; stopping experiment")
            print(name, strategy, len(observations) + len(failures), flush=True)
        subset = copy.copy(benchmark)
        subset.qrels = {q: benchmark.qrels[q] for q in selected if q in scores}
        runs[strategy] = {
            "queries": observations, "failures": failures, "warmup_ms": warmup_ms,
            "p50_ms": percentile([q["wall_ms"] for q in observations], .5),
            "p95_ms": percentile([q["wall_ms"] for q in observations], .95),
            "cpu_ms": sum(q["cpu_ms"] for q in observations),
            "metric_population": "successful queries only; failures reported separately",
            "requested_count": 3 if smoke else len(selected),
            "successful_count": len(scores),
            "metrics": None if smoke or not scores else evaluate_external(subset, scores),
        }
        write_json(output / f"{strategy}.json", runs[strategy])
    elapsed_build = construction["wall_ms"] / 1000
    projected = elapsed_build * len(benchmark.corpus) / len(records)
    projected += sum((r["p95_ms"] or 0)/1000 * len(selected) for r in runs.values())
    report = {
        "label": "cost smoke diagnostic" if smoke else "preliminary training-subset experiment",
        "dataset": name, "provenance": benchmark.provenance.model_dump(),
        "row_hashes": benchmark.row_sha256, "settings": SETTINGS, "models": engine.models,
        "host_git": host_git, "environment": environment(), "construction": construction,
        "index_hashes": index_hashes,
        "index_bytes": sum((output / p).stat().st_size for p in index_hashes),
        "peak_process_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "memory_scope": "Linux process lifetime high-water mark; shared across strategies",
        "selected_queries": selected, "smoke": smoke, "runs": runs,
        "projected_full_seconds": projected,
        "projection_method": "linear smoke build scaling plus per-strategy p95 query cost",
        "mrr_semantics": "reciprocal rank of first positive native-unit qrel within K",
        "cold_definition": "model load and index build separate; OS cache uncontrolled",
    }
    write_json(output / "result.json", report)
    with (output / "summary.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["strategy", "p50_ms", "p95_ms", "cpu_ms", "failures"])
        for strategy, data in runs.items():
            writer.writerow([strategy, data["p50_ms"], data["p95_ms"], data["cpu_ms"],
                             len(data["failures"])])
    (output / "report.md").write_text(
        f"# {report['label']}\n\nDataset: {name}; train only.\n\n"
        + "\n".join(f"- {s}: p50 {r['p50_ms']} ms; p95 {r['p95_ms']} ms"
                     for s, r in runs.items()), encoding="utf-8")
    write_json(output / "checksums.json", {
        p.name: digest(p.read_bytes()) for p in output.iterdir() if p.is_file()
    })
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("data/research/external/frozen-v1"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--dataset", choices=tuple(SIZES), required=True)
    parser.add_argument("--execute", action="store_true", help="Run full training subset")
    parser.add_argument("--approved-hours", type=float, default=2)
    parser.add_argument("--trace", action="store_true")
    args = parser.parse_args()
    allowed = Path("data/research").resolve()
    if allowed not in args.output.resolve().parents:
        raise ValueError("output must be a new research directory")
    if args.execute:
        projected = sum(
            json.loads((args.output.parent / f"{name}-smoke/result.json").read_bytes())[
                "projected_full_seconds"
            ] for name in SIZES
        )
        if projected > args.approved_hours * 3600:
            raise ValueError("projected runtime exceeds approved budget")
    host_git = json.loads((args.output.parent / "host-git.json").read_bytes())
    report = execute(args.root, args.output, args.dataset, not args.execute, host_git, args.trace)
    print(args.dataset, "projected seconds", report["projected_full_seconds"], flush=True)


if __name__ == "__main__":
    main()
