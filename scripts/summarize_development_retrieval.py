"""Validate and summarize a completed Phase 4E development comparison."""
from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path

from src.evaluation.research_index import canonical_bytes, digest


def main():
    root = Path("data/research/phase4e")
    for folder in ("smoke", "full"):
        directory = root/folder
        for name, expected in json.loads((directory/"checksums.json").read_bytes()).items():
            if digest((directory/name).read_bytes()) != expected:
                raise ValueError(f"artifact mismatch {folder}/{name}")
    data = json.loads((root/"full/summary.json").read_bytes())
    provenance = json.loads((root/"full/provenance.json").read_bytes())
    selection = json.loads((root/"selection.json").read_bytes())
    assert provenance["selected"] == selection["query_ids"]
    assert provenance["inference"]["cpu_threads"] == 2
    assert all(len(report["queries"]) == len(selection["query_ids"]) for report in data.values())
    names = ["bm25", "dense", "hybrid", "reranked", "adaptive",
             "adaptive_recovery", "adaptive_recovery_selective"]
    lines = [
        "# Phase 4E controlled development comparison", "",
        "Preliminary results on provisional AI-assisted FastAPI annotations.",
        f"Frozen selection contains {len(selection['query_ids'])} development queries.",
        "All seven configurations use the same saved index and two CPU threads.", "",
        "| Configuration | Recall@10 | MRR@10 | nDCG@10 | p50/p95 ms | Settled p95 ms | "
        "CPU s / one-core % | Observed peak RSS MiB |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for name in names:
        report = data[name]
        metrics = [report["metrics"][key]["mean"] for key in ("recall@10", "mrr@10", "ndcg@10")]
        lines.append(f"| {name} | " + " | ".join(f"{value:.3f}" for value in metrics) +
                     f" | {report['p50_ms']:.1f}/{report['p95_ms']:.1f} | "
                     f"{report['settled_p95_ms']:.1f} | {report['cpu_seconds']:.2f} / "
                     f"{report['cpu_one_core_percent']:.1f} | "
                     f"{report['observed_peak_rss_mib']:.1f} |")
    lines += [
        "",
        "| Configuration | Reranked queries | Mean pairs | Pair reduction vs 30 | "
        "Accepted recovery / attempts | Unresolved queries | Fallback queries |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for name in names:
        r = data[name]
        lines.append(
            f"| {name} | {r['reranking_frequency']*100:.1f}% | {r['mean_rerank_candidates']:.1f} | "
            f"{r['pair_reduction_vs_standard_30']*100:.1f}% | "
            f"{r['recovery_accepted']} / {r['recovery_attempts']} | "
            f"{r['unresolved_queries']} | {r['fallback_queries']} |"
        )
    changes = []
    lookup = {name: {q["query_id"]: q for q in report["queries"]} for name, report in data.items()}
    lines += ["", "## Per-query nDCG@10 changes", ""]
    for name, reference in [
        ("dense", "bm25"), ("hybrid", "dense"), ("reranked", "hybrid"),
        ("adaptive", "hybrid"), ("adaptive_recovery", "adaptive"),
        ("adaptive_recovery_selective", "adaptive_recovery"),
    ]:
        improved, regressed, unchanged = [], [], []
        for query in selection["query_ids"]:
            a = lookup[reference][query]["metrics"]["ndcg@10"]
            b = lookup[name][query]["metrics"]["ndcg@10"]
            if a is None or b is None:
                continue
            delta = b-a
            change = {"query_id": query, "configuration": name, "reference": reference,
                      "ndcg_before": a, "ndcg_after": b, "delta": delta}
            for metric in ("recall@10", "mrr@10"):
                before = lookup[reference][query]["metrics"][metric]
                after = lookup[name][query]["metrics"][metric]
                change.update({f"{metric}_before": before, f"{metric}_after": after,
                               f"{metric}_delta": after-before})
            changes.append(change)
            (improved if delta > 1e-12 else regressed if delta < -1e-12 else unchanged).append(
                f"{query} ({delta:+.3f})")
        lines.extend([
            f"### {name} versus {reference}", "",
            f"Improved {len(improved)}, regressed {len(regressed)}, unchanged {len(unchanged)}.",
            "Improvements: " + (", ".join(improved) or "none"),
            "Regressions: " + (", ".join(regressed) or "none"), "",
        ])
    selective = data["adaptive_recovery_selective"]
    reasons = Counter(q["trace"]["selective_reranking"]["reason"] for q in selective["queries"])
    lines += ["## Policy outcomes", "", f"Selective outcomes: {selective['selective_outcomes']}.",
              f"Selective reasons: {dict(reasons)}.", ""]
    count = data["bm25"]["metrics"]["ndcg@10"]["evaluated_queries"]
    lines += [
        f"Quality metrics have {count} eligible answerable queries. Undefined scores for "
        "unanswerable queries are excluded. All selected queries contribute to latency.", "",
    ]
    (root/"comparison.md").write_text("\n".join(lines), encoding="utf-8")
    with (root/"per-query-changes.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(changes[0]))
        writer.writeheader()
        writer.writerows(changes)
    (root/"comparison.json").write_bytes(canonical_bytes(
        {"selection": selection, "selective_reasons": dict(reasons), "per_query_changes": changes}
    ))
    print("\n".join(lines))


if __name__ == "__main__":
    main()
