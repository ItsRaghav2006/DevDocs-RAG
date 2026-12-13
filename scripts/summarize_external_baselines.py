"""Summarize completed Phase 1F.2 training runs without changing raw results."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from src.evaluation.research_index import digest


def summarize(root: Path) -> str:
    lines = [
        "# Preliminary external training-subset retrieval results",
        "",
        "These are fixed training subsets, not official benchmark scores.",
        "SciFact uses 200 queries; StackOverflowQA uses 300. No test split was run.",
        "",
    ]
    for dataset in ("scifact", "stackoverflow"):
        directory = root / f"{dataset}-full"
        checks = json.loads((directory / "checksums.json").read_bytes())
        for name, expected in checks.items():
            if digest((directory / name).read_bytes()) != expected:
                raise ValueError(f"raw output checksum mismatch: {dataset}/{name}")
        data = json.loads((directory / "result.json").read_bytes())
        expected_count = 200 if dataset == "scifact" else 300
        selected = json.loads((directory / "selection.json").read_bytes())["query_ids"]
        if selected != data["selected_queries"] or len(selected) != expected_count:
            raise ValueError("query selection mismatch")
        lines.extend([
            f"## {dataset}", "",
            f"Index build: {data['construction']['wall_ms'] / 1000:.1f} s; "
            f"CPU: {data['construction']['cpu_ms'] / 1000:.1f} s; "
            f"artifacts: {data['index_bytes'] / 1048576:.1f} MiB; "
            f"peak process RSS: {data['peak_process_rss_kib'] / 1024:.1f} MiB.",
            "",
            "| Strategy | P@1/3/5/10 | Recall@1/3/5/10 | MAP@1/3/5/10 | "
            "nDCG@1/3/5/10 | MRR@1/3/5/10 | p50/p95 ms | CPU s | Failures |",
            "| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: |",
        ])
        runs = data["runs"]
        for strategy in ("bm25", "dense", "hybrid", "reranked"):
            run = runs[strategy]
            if len(run["queries"]) != expected_count or run["failures"]:
                raise ValueError(f"incomplete experiment: {dataset}/{strategy}")
            aggregate = run["metrics"]["aggregate"]

            def values(metric: str) -> str:
                return "/".join(
                    f"{aggregate[f'{metric}@{k}']['mean']:.3f}" for k in (1, 3, 5, 10)
                )

            lines.append(
                f"| {strategy} | {values('precision')} | {values('recall')} | "
                f"{values('map')} | {values('ndcg')} | {values('mrr')} | "
                f"{run['p50_ms']:.1f}/{run['p95_ms']:.1f} | "
                f"{run['cpu_ms'] / 1000:.1f} | {len(run['failures'])} |"
            )
        before = runs["hybrid"]["metrics"]["per_query"]
        after = runs["reranked"]["metrics"]["per_query"]
        deltas = {
            query: after[query]["ndcg@10"] - before[query]["ndcg@10"]
            for query in selected
        }
        helped = sorted((q, delta) for q, delta in deltas.items() if delta > 1e-12)
        harmed = sorted((q, delta) for q, delta in deltas.items() if delta < -1e-12)
        lines.extend([
            "",
            f"Reranking versus hybrid nDCG@10: {len(helped)} helped, "
            f"{len(harmed)} harmed, {expected_count - len(helped) - len(harmed)} unchanged.",
            "Largest gains: " + ", ".join(
                f"{q} ({delta:+.3f})" for q, delta in
                sorted(helped, key=lambda item: -item[1])[:5]
            ),
            "Largest losses: " + ", ".join(
                f"{q} ({delta:+.3f})" for q, delta in
                sorted(harmed, key=lambda item: item[1])[:5]
            ),
            "",
        ])
    lines.extend([
        "MRR is the reciprocal rank of the first positively judged native unit "
        "within each cutoff. Results are conditional on complete query coverage.",
        "Stage timings, per-query rankings, environment, model revisions, Git "
        "provenance and hashes remain in the raw JSON artifacts.",
        "",
    ])
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("data/research/phase1f2"))
    args = parser.parse_args()
    report = summarize(args.root)
    output = args.root / "comparison.md"
    if output.exists():
        if output.read_text(encoding="utf-8") != report:
            raise ValueError("existing comparison differs")
    else:
        output.write_text(report, encoding="utf-8")
    print(output)


if __name__ == "__main__":
    main()
