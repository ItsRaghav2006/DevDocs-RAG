"""Consolidate the fixed Phase 1E development experiment outputs without retrieval."""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path
from statistics import mean

from src.evaluation.baselines import BASELINES
from src.evaluation.corpus import FASTAPI_SPEC, corpus_directory
from src.evaluation.research_index import canonical_bytes, digest, evidence_for_chunk
from src.evaluation.runner import percentile

METRICS = ("precision", "recall", "hit_rate", "mrr", "ndcg", "all_required_evidence")


def consolidate(root: Path) -> str:
    dataset = json.loads(Path("benchmarks/fastapi_pilot_v0.1.json").read_bytes())
    queries = {q["query_id"]: q for q in dataset["queries"] if q["split"] == "dev"}
    groups = {baseline: [] for baseline in BASELINES}
    for path in sorted((root / "runs").glob("*/result.json")):
        result = json.loads(path.read_bytes())
        measurements = json.loads((path.parent / "measurements.json").read_bytes())
        if result["provenance"]["split"] != "dev":
            raise ValueError("held-out results found")
        if {q["query_id"] for q in result["result"]["queries"]} != set(queries):
            raise ValueError("run query inventory differs")
        groups[result["result"]["config"]["retrieval"]["strategy"]].append(
            (path, result, measurements)
        )
    if any(len(runs) != 3 for runs in groups.values()):
        raise ValueError("exactly three runs per configuration are required")
    if any({m["repetition"] for _, _, m in runs} != {1, 2, 3} for runs in groups.values()):
        raise ValueError("missing repetition")
    hashes = {p["provenance"]["benchmark_sha256"] for runs in groups.values() for _, p, _ in runs}
    corpus_hashes = {
        p["provenance"]["corpus_manifest_sha256"] for runs in groups.values() for _, p, _ in runs
    }
    if len(hashes) != 1 or len(corpus_hashes) != 1:
        raise ValueError("inputs differ between repetitions")
    all_runs = [payload for runs in groups.values() for _, payload, _ in runs]
    chunk_hashes = {
        payload["provenance"]["index_artifact_hashes"]["chunks.json"] for payload in all_runs
    }
    if len(chunk_hashes) != 1:
        raise ValueError("chunk artifacts differ between configurations")
    fixed_settings = {
        json.dumps({
            "chunking": payload["result"]["config"]["chunking"],
            "candidate_limit": payload["result"]["config"]["retrieval"]["candidate_limit"],
            "rerank_limit": payload["result"]["config"]["retrieval"]["rerank_limit"],
            "rrf_k": payload["result"]["config"]["retrieval"]["rrf_k"],
            "seed": payload["provenance"]["seed"], "threads": payload["provenance"]["threads"],
        }, sort_keys=True) for payload in all_runs
    }
    if len(fixed_settings) != 1:
        raise ValueError("experiment configuration changed")
    first = groups["bm25"][0]
    chunks = json.loads((first[0].parent / "index/chunks.json").read_bytes())
    manifest = json.loads((
        corpus_directory(Path("data/research"), FASTAPI_SPEC) / "manifest.json"
    ).read_bytes())
    source_root = corpus_directory(Path("data/research"), FASTAPI_SPEC) / "source"
    sources = {d["document_id"]: (source_root / d["source_path"]).read_bytes().decode()
               for d in manifest["documents"]}
    by_doc = {}
    for chunk in chunks:
        by_doc.setdefault(chunk["doc_id"], []).append(chunk)
    evidence_audit = {}
    from src.evaluation.schemas import BenchmarkDataset

    validated = BenchmarkDataset.model_validate(dataset)
    for query in validated.queries:
        if query.split != "dev":
            continue
        evidence_audit[query.query_id] = []
        for span in query.evidence_spans:
            source = sources[span.document_id]
            lines = source.splitlines(keepends=True)
            start = sum(len(line) for line in lines[:span.start_line - 1])
            selected = "".join(lines[span.start_line - 1:span.end_line])
            tokens = {(start + m.start(), start + m.end()) for m in re.finditer(r"\S+", selected)}
            candidates = by_doc[span.document_id]
            available = {tuple(pair) for chunk in candidates
                         for pair in chunk["source_token_offsets"]}
            fits = any(span.span_id in evidence_for_chunk(chunk, query, source)
                       for chunk in candidates)
            missing = tokens - available
            heading_ranges = []
            cursor = 0
            for line in lines:
                if re.match(r"^#{1,6}\s+", line):
                    heading_ranges.append((cursor, cursor + len(line)))
                cursor += len(line)
            only_headings = bool(missing) and all(
                any(a <= left and right <= b for a, b in heading_ranges)
                for left, right in missing
            )
            reason = (
                "omitted_heading" if only_headings else
                "parser_omission" if missing else
                "chunk_boundary" if not fits else "matchable"
            )
            evidence_audit[query.query_id].append({
                "span_id": span.span_id, "document_id": span.document_id,
                "start_line": span.start_line, "end_line": span.end_line,
                "matchable_in_one_chunk": fits, "cause": reason,
            })
    all_matchable = [
        key for key, spans in evidence_audit.items()
        if spans and all(span["matchable_in_one_chunk"] for span in spans)
    ]
    summary = {
        "label": "Preliminary; AI-assisted provisional annotations",
        "benchmark_sha256": next(iter(hashes)), "corpus_sha256": next(iter(corpus_hashes)),
        "chunks": len(chunks), "documents": len(manifest["documents"]),
        "shared_chunks_sha256": next(iter(chunk_hashes)),
        "evidence_matchability": evidence_audit,
        "analysis_script_sha256": digest(Path(__file__).read_bytes()),
        "all_required_matchable_queries": all_matchable, "baselines": {},
    }
    report = [
        "# Preliminary Phase 1E development baseline experiments", "",
        "These results use AI-assisted provisional benchmark v0.2.1.",
        "Development questions were evaluated exclusively. Three runs per baseline.",
        f"Frozen corpus {len(manifest['documents'])} documents, {len(chunks)} production chunks.",
        f"Benchmark SHA-256 `{next(iter(hashes))}`.", "",
        "## Retrieval quality", "",
        "Means below pool successful development queries across three runs.",
        "Document metrics deduplicate documents within the returned pool.",
        "Evidence success uses the first K chunks. Undefined metrics are excluded.", "",
        "| Baseline | K | Precision | Recall | Hit rate | MRR | nDCG | Required evidence |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for baseline, runs in groups.items():
        observations = [q for _, p, _ in runs for q in p["result"]["queries"]]
        successful = [q for q in observations if not q["failure"]]
        metrics = {}
        for name in METRICS:
            for k in (1, 3, 5, 10):
                key = f"{name}@{k}"
                values = [
                    q["metrics"][key] for q in successful if q["metrics"].get(key) is not None
                ]
                metrics[key] = {"mean": mean(values) if values else None, "eligible": len(values)}
        category = {}
        for label in sorted({q["category"] for q in queries.values()}):
            subset = [q for q in successful if queries[q["query_id"]]["category"] == label]
            category[label] = {}
            for name in ("mrr@5", "recall@5", "all_required_evidence@5"):
                values = [q["metrics"][name] for q in subset if q["metrics"].get(name) is not None]
                category[label][name] = {
                    "mean": mean(values) if values else None, "eligible": len(values),
                }
        warm = [q["timings_ms"]["total"] for q in successful]
        stage_latencies = {
            stage: {
                "p50_ms": percentile([q["timings_ms"][stage] for q in successful
                                     if stage in q["timings_ms"]], .5),
                "p95_ms": percentile([q["timings_ms"][stage] for q in successful
                                     if stage in q["timings_ms"]], .95),
            }
            for stage in sorted({stage for q in successful for stage in q["timings_ms"]})
        }
        phases = [m["build_stages_ms"] for _, _, m in runs]
        initial = [
            sum(v for key, v in phase.items() if "import" in key or "model_load" in key)
            for phase in phases
        ]
        index = [
            sum(v for key, v in phase.items() if key in (
                "bm25_index", "document_embedding", "faiss_index"
            )) for phase in phases
        ]
        rankings = [{q["query_id"]: [h["chunk_id"] for h in q["ranked_results"]]
                     for q in p["result"]["queries"]} for _, p, _ in runs]
        quality_misses = {
            qid: {
                "category": queries[qid]["category"],
                "missing_doc_at_1": sum(
                    q["metrics"].get("hit_rate@1") == 0
                    for q in observations if q["query_id"] == qid
                ),
                "incomplete_evidence_at_10": sum(
                    q["metrics"].get("all_required_evidence@10") == 0
                    for q in observations if q["query_id"] == qid
                ),
            } for qid in queries if queries[qid]["answerable"]
        }
        summary["baselines"][baseline] = {
            "metrics": metrics, "category_metrics": category, "latency": stage_latencies,
            "warm_total_p50_ms": percentile(warm, .5), "warm_total_p95_ms": percentile(warm, .95),
            "initialization_mean_ms": mean(initial), "index_build_mean_ms": mean(index),
            "ready_mean_ms": mean(m["ready_wall_ms"] for _, _, m in runs),
            "cold_first_query_mean_ms": mean(m["cold_query"]["wall_ms"] for _, _, m in runs),
            "warm_cpu_mean_ms": mean(q["cpu_time_ms"] for q in successful),
            "backend_cpu_mean_ms": mean(m["backend_cpu_ms"] for _, _, m in runs),
            "failures": [q for q in observations if q["failure"]],
            "quality_misses": quality_misses,
            "ranking_identical_across_repeats": rankings[0] == rankings[1] == rankings[2],
            "run_paths": [str(p.parent) for p, _, _ in runs],
        }
        for k in (1, 3, 5, 10):
            values = [metrics[f"{name}@{k}"]["mean"] for name in METRICS]
            report.append(f"| {baseline} | {k} | " + " | ".join(
                f"{value:.4f}" if value is not None else "undefined" for value in values
            ) + " |")
    report += [
        "", "## Latency and CPU cost", "",
        "| Baseline | Init ms | Index build ms | Ready ms | Cold query ms | Warm p50 ms | "
        "Warm p95 ms | Warm CPU mean ms |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for baseline, values in summary["baselines"].items():
        fields = ("initialization_mean_ms", "index_build_mean_ms", "ready_mean_ms",
                  "cold_first_query_mean_ms", "warm_total_p50_ms", "warm_total_p95_ms",
                  "warm_cpu_mean_ms")
        report.append(f"| {baseline} | " + " | ".join(f"{values[k]:.2f}" for k in fields) + " |")
    report += [
        "", "Initialization includes imports and model loads. Index build includes BM25 creation,",
        "document embedding and FAISS construction. Ready also includes chunking, persistence",
        "and a cold first query. Warm totals include evidence matching and metrics.",
        "Cold query timings omit evidence matching and metric calculation.",
        "OS file caching is uncontrolled, so cold means first query in a fresh process.",
        "Ready excludes interpreter/container launch and entry-module imports.",
        "", "## Category results at K=5", "",
        "| Baseline | Category | MRR | Recall | Required evidence | Eligible observations |",
        "| --- | --- | ---: | ---: | ---: | ---: |",
    ]
    for baseline, values in summary["baselines"].items():
        for category, data in values["category_metrics"].items():
            fields = [data[key]["mean"] for key in (
                "mrr@5", "recall@5", "all_required_evidence@5"
            )]
            report.append(f"| {baseline} | {category} | " + " | ".join(
                f"{value:.4f}" if value is not None else "undefined" for value in fields
            ) + f" | {data['mrr@5']['eligible']} |")
    causes = Counter(s["cause"] for spans in evidence_audit.values() for s in spans)
    report += [
        "", "## Evidence limitations", "",
        f"Span matchability counts {dict(causes)}.",
        f"All required spans can fit individually in chunks for {len(all_matchable)} of "
        f"{sum(q['answerable'] for q in queries.values())} answerable development queries.",
        "The strict single-chunk span policy can impose a ceiling independent of rank quality.",
        "A heading omitted by the parser or evidence split across chunks can prevent a match.",
        "No annotations or chunk settings were adjusted using these results.",
        "", "| Query | Unmatchable span cause | Source lines |",
        "| --- | --- | --- |",
    ]
    for qid, spans in evidence_audit.items():
        for span in spans:
            if not span["matchable_in_one_chunk"]:
                report.append(f"| {qid} | {span['cause']} | "
                              f"{span['start_line']}–{span['end_line']} |")
    report += [
        "", "## Query failures and repeated quality misses", "",
        "| Baseline | Query errors | Queries missing a relevant document at rank 1 | "
        "Ranking stable across repetitions |",
        "| --- | ---: | --- | --- |",
    ]
    for baseline, values in summary["baselines"].items():
        misses = [
            qid for qid, data in values["quality_misses"].items()
            if data["missing_doc_at_1"]
        ]
        report.append(
            f"| {baseline} | {len(values['failures'])} | {', '.join(misses) or 'none'} | "
            f"{values['ranking_identical_across_repeats']} |"
        )
    report += [
        "", "## Reproducibility and interpretation", "",
        "Each result.json records fixed configuration, corpus and benchmark hashes, model",
        "revisions, package versions, Git provenance, and all rankings and per-query metrics.",
        "The summary records ranking stability across repeats and all per-query failures.",
        "Three repetitions reuse the same questions and do not represent independent samples.",
        "The development set has only one unanswerable item. It supplies no retrieval metric",
        "denominator and this experiment measures no generation or abstention behavior.",
        "", "## Recommendations", "",
        "Retain BM25 as the low-cost lexical reference. Compare dense retrieval with RRF",
        "using both graded ranking and evidence success before justifying the extra stage.",
        "Assess reranking's incremental quality against its measured CPU cost.",
        "Prioritize source-preserving chunk provenance and evidence coverage semantics",
        "before interpreting strict evidence failures as ranking failures.",
        "Keep these findings preliminary pending human benchmark adjudication.",
    ]
    (root / "comparison.json").write_bytes(canonical_bytes(summary))
    text = "\n".join(report) + "\n"
    (root / "comparison.md").write_text(text, encoding="utf-8")
    return text


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    print(consolidate(parser.parse_args().root))
