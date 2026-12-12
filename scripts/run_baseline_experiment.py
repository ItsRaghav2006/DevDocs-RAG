"""Fixed development-only Phase 1E protocol, including one cold query before measurement."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from time import perf_counter, process_time

from src.evaluation import runner
from src.evaluation.baselines import BASELINES, RetrievalBaseline
from src.evaluation.corpus import FASTAPI_SPEC
from src.evaluation.research_index import canonical_bytes, load_inputs, research_chunks
from src.ingestion.chunker import ChunkingConfig

EMBEDDING_REVISION = "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a"
RERANKER_REVISION = "233902d25c440f23af6f7d6e94d2946bac0bee0a"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", choices=BASELINES, default="reranked")
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--repetition", type=int, default=1, choices=(1, 2, 3))
    parser.add_argument("--output", type=Path, default=Path("data/research/phase1e"))
    args = parser.parse_args()
    root = Path("data/research")
    benchmark = Path("benchmarks/fastapi_pilot_v0.1.json")
    _, dataset = load_inputs(root, FASTAPI_SPEC, benchmark)
    development = [query for query in dataset.queries if query.split == "dev"]
    assert len(development) == 30 and dataset.dataset_version == "0.2.1"
    output = args.output.resolve()
    allowed = (Path(__file__).resolve().parents[1] / "data/research").resolve()
    if output != allowed and allowed not in output.parents:
        raise ValueError("experiment output must be under data/research")
    output.mkdir(parents=True, exist_ok=True)
    host_git = output / "host-git.json"
    if not host_git.is_file():
        raise ValueError("capture host Git provenance in host-git.json before execution")
    git = json.loads(host_git.read_bytes())
    runner.git_metadata = lambda _: git
    measurements = {}
    startup, startup_cpu = perf_counter(), process_time()

    class MeasuredBaseline(RetrievalBaseline):
        def __init__(self, *positional, **settings):
            started, cpu = perf_counter(), process_time()
            super().__init__(*positional, **settings)
            measurements["backend_wall_ms"] = (perf_counter() - started) * 1000
            measurements["backend_cpu_ms"] = (process_time() - cpu) * 1000
            measurements["build_stages_ms"] = self.build_timings_ms
            started, cpu = perf_counter(), process_time()
            results, timings = self.search(development[0].question)
            if not results:
                raise RuntimeError("cold-query smoke returned no results")
            measurements["cold_query"] = {
                "query_id": development[0].query_id,
                "wall_ms": (perf_counter() - started) * 1000,
                "cpu_ms": (process_time() - cpu) * 1000,
                "stages_ms": timings,
                "ranked_chunk_ids": [item["chunk_id"] for item in results],
            }
            measurements["ready_wall_ms"] = (perf_counter() - startup) * 1000
            measurements["ready_cpu_ms"] = (process_time() - startup_cpu) * 1000

    settings = {
        "candidate_limit": 50, "rerank_limit": 30, "rrf_k": 60, "batch_size": 32,
        "embedding_revision": EMBEDDING_REVISION, "reranker_revision": RERANKER_REVISION,
        "seed": 0, "threads": 1,
    }
    if args.smoke:
        directory = output / "smoke"
        directory.mkdir(exist_ok=False)
        baseline = MeasuredBaseline(
            research_chunks(root, FASTAPI_SPEC, ChunkingConfig()),
            directory, "reranked", **settings,
        )
        measurements["models"] = baseline.models
        measurements["environment"] = runner.environment()
        measurements["git"] = git
    else:
        directory = runner.run(
            root, benchmark, args.baseline, split="dev", output_root=output / "runs",
            backend_factory=MeasuredBaseline, **settings,
        )
        payload = json.loads((directory / "result.json").read_bytes())
        if payload["result"]["failures"]:
            raise RuntimeError("measured run contains query failures")
        assert len(payload["result"]["queries"]) == 30
    measurements.update({
        "baseline": "reranked" if args.smoke else args.baseline,
        "repetition": args.repetition, "smoke": args.smoke,
        "split": "dev", "warmup_query": development[0].query_id,
        "cold_definition": "first query in this process; operating-system disk cache uncontrolled",
    })
    (directory / "measurements.json").write_bytes(canonical_bytes(measurements))
    print(directory, flush=True)


if __name__ == "__main__":
    main()
