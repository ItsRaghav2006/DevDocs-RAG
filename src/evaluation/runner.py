"""Offline retrieval evaluation, reproducibility metadata, and portable exports."""

from __future__ import annotations

import argparse
import csv
import importlib.metadata
import json
import math
import os
import platform
import random
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter, process_time
from uuid import uuid4

from src.evaluation.baselines import EVALUATION_STRATEGIES, RetrievalBaseline
from src.evaluation.corpus import FASTAPI_SPEC, CorpusSpec, corpus_directory
from src.evaluation.evidence import match_evidence_union
from src.evaluation.metrics import aggregate_query_metrics, evaluate_retrieval
from src.evaluation.research_index import (
    canonical_bytes,
    digest,
    evidence_for_chunk,
    load_inputs,
    research_chunks,
)
from src.evaluation.schemas import (
    ChunkingSettings,
    ExperimentConfig,
    ExperimentFailure,
    ExperimentResult,
    QueryResult,
    RankedResult,
    RetrievalSettings,
)
from src.ingestion.chunker import ChunkingConfig
from src.ingestion.structured import StructureChunkingConfig, chunk_markdown
from src.retrieval.adaptive import AdaptiveConfig
from src.retrieval.context import ContextConfig, assemble_context
from src.retrieval.resources import InferenceConfig
from src.retrieval.tracing import RetrievalTrace


def git_metadata(repository: Path) -> dict:
    def git(*arguments: str) -> str:
        return subprocess.check_output(
            ["git", "-C", str(repository), *arguments], stderr=subprocess.DEVNULL
        ).decode("utf-8").strip()

    try:
        status = git("status", "--porcelain", "--untracked-files=all")
        diff = subprocess.check_output(["git", "-C", str(repository), "diff", "HEAD", "--binary"])
        untracked = git("ls-files", "--others", "--exclude-standard").splitlines()
        files = {
            name: digest((repository / name).read_bytes())
            for name in untracked if (repository / name).is_file()
        }
        return {
            "revision": git("rev-parse", "HEAD"), "dirty": bool(status),
            "tracked_diff_sha256": digest(diff), "untracked_file_hashes": files,
        }
    except (OSError, subprocess.CalledProcessError):
        return {"revision": "unavailable", "dirty": None}


def environment() -> dict:
    packages = {}
    for name in ("numpy", "torch", "sentence-transformers", "faiss-cpu", "rank-bm25", "pydantic"):
        try:
            packages[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            packages[name] = None
    return {
        "platform": platform.platform(), "machine": platform.machine(),
        "processor": platform.processor() or None, "logical_cpu_count": os.cpu_count(),
        "python": sys.version, "packages": packages,
    }


def percentile(values: list[float], fraction: float) -> float | None:
    """Linearly interpolate sorted observations, including single-query runs."""
    if not values:
        return None
    ordered = sorted(values)
    point = (len(ordered) - 1) * fraction
    low, high = math.floor(point), math.ceil(point)
    return ordered[low] + (ordered[high] - ordered[low]) * (point - low)


def evaluate_queries(
    dataset, chunks, sources, baseline, split, k_values,
    context_config: ContextConfig | None = None, parents: list[dict] | None = None,
    evidence_protocol: str = "strict-single-chunk-v1",
) -> list[QueryResult]:
    """Keep errors separate from successful zero-hit queries and undefined metrics."""
    by_id = {item["chunk_id"]: item for item in chunks}
    observations = []
    for query in dataset.queries:
        if query.split != split:
            continue
        started, cpu_started = perf_counter(), process_time()
        timings = {}
        context = None
        query_trace = None
        try:
            candidates, timings = baseline.search(query.question)
            query_trace = getattr(baseline, "last_trace", None)
            if context_config is not None:
                context_started = perf_counter()
                query_trace = query_trace or RetrievalTrace()
                context = assemble_context(
                    query.question, candidates, config=context_config, parents=parents,
                    source_texts=sources, trace=query_trace,
                )
                timings["context"] = (perf_counter()-context_started)*1000
            ranked = []
            seen = set()
            for candidate in candidates:
                key = candidate["chunk_id"]
                if key not in by_id or key in seen:
                    raise ValueError("retriever returned an unknown or duplicate chunk")
                seen.add(key)
                record = by_id[key]
                ranked.append(RankedResult(
                    rank=len(ranked) + 1, chunk_id=key, document_id=record["doc_id"],
                    score=float(candidate["score"]),
                    evidence_span_ids=evidence_for_chunk(
                        record, query, sources[record["doc_id"]]
                    ),
                ))
            metrics = evaluate_retrieval(query, ranked, k_values)
            if evidence_protocol == "source-token-union-v2":
                for k in k_values:
                    coverage = match_evidence_union(candidates[:k], query, sources)
                    value = coverage.all_required_covered
                    metrics[f"union_all_required_evidence@{k}"] = (
                        float(value) if value is not None else None
                    )
                if context is not None:
                    coverage = match_evidence_union(context.sources, query, sources)
                    value = coverage.all_required_covered
                    metrics["context_union_all_required_evidence"] = (
                        float(value) if value is not None else None
                    )
            failure = None
        except Exception as exc:
            query_trace = query_trace or getattr(baseline, "last_trace", None)
            ranked, metrics = [], {}
            failure = f"{type(exc).__name__}: {exc}"
        timings = {**timings, "total": (perf_counter() - started) * 1000}
        observations.append(QueryResult(
            query_id=query.query_id, ranked_results=ranked, timings_ms=timings,
            cpu_time_ms=(process_time() - cpu_started) * 1000,
            metrics=metrics, failure=failure,
            trace=query_trace, context=context,
            context_token_count=context.selection.token_count if context is not None else None,
        ))
    return observations


def export_run(directory: Path, result: ExperimentResult, provenance: dict, dataset) -> None:
    categories = {query.query_id: query for query in dataset.queries}
    successful = [query for query in result.queries if query.failure is None]
    stages = sorted({stage for query in result.queries for stage in query.timings_ms})
    latency = {
        stage: {
            "observations": sum(stage in query.timings_ms for query in successful),
            "p50_ms": percentile(
                [query.timings_ms[stage] for query in successful if stage in query.timings_ms], .5
            ),
            "p95_ms": percentile(
                [query.timings_ms[stage] for query in successful if stage in query.timings_ms], .95
            ),
        } for stage in stages
    }
    groups = {}
    for label, answerable in (("answerable", True), ("unanswerable", False)):
        subset = [query for query in result.queries if categories[query.query_id].answerable
                  == answerable]
        groups[label] = {
            "selected": len(subset), "failed": sum(q.failure is not None for q in subset),
            "aggregate_metrics": {
                key: value.model_dump() for key, value in
                aggregate_query_metrics(q.metrics for q in subset if q.failure is None).items()
            },
        }
    payload = {
        "result": result.model_dump(mode="json"), "provenance": provenance,
        "latency": latency, "answerability_groups": groups,
    }
    recoveries = [
        query.trace.recovery for query in result.queries
        if query.trace is not None and query.trace.recovery is not None
    ]
    if recoveries:
        payload["recovery_summary"] = {
            "traced_queries": len(recoveries),
            "attempted_queries": sum(bool(trace.attempts) for trace in recoveries),
            "unresolved_queries": sum(bool(trace.unresolved_reasons) for trace in recoveries),
            "attempts_by_outcome": {
                outcome: sum(attempt.outcome == outcome for trace in recoveries
                             for attempt in trace.attempts)
                for outcome in ("accepted", "rejected", "failed")
            },
        }
    reranking = [query.trace.selective_reranking for query in result.queries
                 if query.trace is not None and query.trace.selective_reranking is not None]
    if reranking:
        payload["reranking_usage"] = {
            "traced_queries": len(reranking),
            "attempted_queries": sum(item.attempted for item in reranking),
            "outcomes": {outcome: sum(item.outcome == outcome for item in reranking)
                         for outcome in ("bypass", "accepted", "fallback")},
        }
    (directory / "result.json").write_bytes(canonical_bytes(payload))
    metric_names = sorted(result.aggregate_metrics)
    with (directory / "queries.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["query_id", "category", "answerable", "failure", "total_ms", "cpu_ms",
                         *metric_names])
        for query in result.queries:
            label = categories[query.query_id]
            writer.writerow([
                query.query_id, label.category, label.answerable, query.failure,
                query.timings_ms["total"], query.cpu_time_ms,
                *(query.metrics.get(name) for name in metric_names),
            ])
    with (directory / "rankings.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["query_id", "rank", "chunk_id", "document_id", "score", "evidence_ids"])
        for query in result.queries:
            for hit in query.ranked_results:
                writer.writerow([query.query_id, hit.rank, hit.chunk_id, hit.document_id,
                                 hit.score, " ".join(hit.evidence_span_ids)])
    report = [
        "# Offline retrieval evaluation", "",
        f"Baseline `{result.config.retrieval.strategy}`, split `{provenance['split']}`.",
        f"Annotation status `{dataset.annotation_status}`.",
        f"Selected {len(result.queries)}, successful {len(successful)}, "
        f"failed {len(result.failures)}.", "",
        "| Metric | Mean | Eligible successful queries |", "| --- | ---: | ---: |",
    ]
    for name, metric in result.aggregate_metrics.items():
        report.append(f"| {name} | {metric.mean} | {metric.evaluated_queries} |")
    report += ["", "| Stage | p50 ms | p95 ms |", "| --- | ---: | ---: |"]
    for name, values in latency.items():
        report.append(f"| {name} | {values['p50_ms']} | {values['p95_ms']} |")
    report += [
        "", "Undefined metrics are excluded per metric. Failures are excluded and counted above.",
        "Unanswerable results are separated in result.json.",
        "Evidence matching requires every raw-source token in a span within one chunk.",
        "Headings omitted by the production parser and spans crossing chunks may be unmatched.",
        "CPU time measures this process. Peak memory is unavailable.",
    ]
    (directory / "report.md").write_text("\n".join(report) + "\n", encoding="utf-8")


def run(
    corpus_root: Path, benchmark: Path, strategy: str, split: str = "dev",
    authorize_test: bool = False, output_root: Path = Path("data/research/runs"),
    spec: CorpusSpec = FASTAPI_SPEC, config: ChunkingConfig = ChunkingConfig(),
    k_values: tuple[int, ...] = (1, 3, 5, 10), seed: int = 0, threads: int = 1,
    candidate_limit: int = 50, rerank_limit: int = 30, rrf_k: int = 60,
    batch_size: int = 32, embedding_revision: str | None = None,
    reranker_revision: str | None = None, backend_factory=RetrievalBaseline,
    trace: bool = False,
    context_config: ContextConfig | None = None,
    evidence_protocol: str = "strict-single-chunk-v1",
    adaptive_config: AdaptiveConfig | None = None,
    inference_config: InferenceConfig | None = None,
) -> Path:
    if inference_config is not None:
        threads = inference_config.cpu_threads or threads
    if evidence_protocol not in {"strict-single-chunk-v1", "source-token-union-v2"}:
        raise ValueError("unknown evidence matching protocol")
    if adaptive_config is not None and strategy != "adaptive":
        raise ValueError("adaptive policy requires the adaptive strategy")
    if strategy == "adaptive" and adaptive_config is None:
        adaptive_config = AdaptiveConfig(
            initial_limit=min(20, candidate_limit), candidate_limit=candidate_limit,
            rerank_limit=rerank_limit, rrf_k=rrf_k,
            max_total_candidates=max(2*candidate_limit, rerank_limit),
        )
    if split not in ("dev", "test") or (split == "test" and not authorize_test):
        raise ValueError("held-out test evaluation requires --authorize-held-out")
    if strategy not in EVALUATION_STRATEGIES or not k_values or len(set(k_values)) != len(k_values):
        raise ValueError("invalid baseline or duplicate/empty K values")
    if seed < 0 or seed >= 2**32:
        raise ValueError("seed must be between 0 and 2**32 - 1")
    if set(k_values) - {1, 3, 5, 10} or min(
        candidate_limit, rerank_limit, rrf_k, batch_size, threads
    ) <= 0:
        raise ValueError("K must be in 1,3,5,10 and settings must be positive")
    if min(candidate_limit, rerank_limit) < max(k_values):
        raise ValueError("candidate and rerank limits must cover the maximum K")
    manifest, dataset = load_inputs(corpus_root, spec, benchmark)
    if not any(query.split == split for query in dataset.queries):
        raise ValueError("selected split is empty")
    repository = Path(__file__).resolve().parents[2]
    # Research artifacts must stay inside the dedicated ignored research tree.
    allowed = (repository / "data/research").resolve()
    target = output_root.resolve()
    if target != allowed and allowed not in target.parents:
        raise ValueError("output must be under data/research")
    frozen = corpus_directory(corpus_root, spec).resolve()
    if target == frozen or frozen in target.parents:
        raise ValueError("output cannot be inside the frozen corpus")
    git = git_metadata(repository)
    random.seed(seed)
    build_started = perf_counter()
    chunks = research_chunks(corpus_root, spec, config)
    run_id = uuid4().hex
    directory = target / run_id
    directory.mkdir(parents=True, exist_ok=False)
    index_directory = directory / "index"
    index_directory.mkdir()
    try:
        backend = backend_factory(
            chunks, index_directory, strategy, candidate_limit=candidate_limit,
            rerank_limit=rerank_limit, rrf_k=rrf_k, batch_size=batch_size,
            embedding_revision=embedding_revision, reranker_revision=reranker_revision,
            seed=seed, threads=threads,
            **({"inference_config": inference_config} if inference_config is not None else {}),
        )
        if trace:
            backend.trace_enabled = True
        if adaptive_config is not None:
            if strategy != "adaptive":
                raise ValueError("adaptive policy requires the adaptive strategy")
            backend.adaptive_config = adaptive_config
            backend.adaptive_top_k = max(k_values)
    except Exception as exc:
        (directory / "build-failure.json").write_bytes(canonical_bytes({
            "failure": f"{type(exc).__name__}: {exc}", "git": git,
            "benchmark_sha256": digest(benchmark.read_bytes()), "strategy": strategy,
        }))
        raise
    build_ms = (perf_counter() - build_started) * 1000
    artifacts = {
        path.relative_to(index_directory).as_posix(): digest(path.read_bytes())
        for path in sorted(index_directory.rglob("*")) if path.is_file()
    }
    sources = {
        doc["document_id"]: (
            corpus_directory(corpus_root, spec) / "source" / doc["source_path"]
        ).read_bytes().decode("utf-8") for doc in manifest["documents"]
    }
    parents = []
    if context_config is not None and context_config.expand_parents:
        from dataclasses import asdict

        for doc_id, text in sources.items():
            source = next(entry["source_path"] for entry in manifest["documents"]
                          if entry["document_id"] == doc_id)
            structured = chunk_markdown(text, source, doc_id=doc_id)
            parents.extend(asdict(parent) for parent in structured.parents)
    observations = evaluate_queries(dataset, chunks, sources, backend, split, k_values,
                                    context_config, parents, evidence_protocol)
    models = backend.models
    experiment_config = ExperimentConfig(
        git_revision=git["revision"], dataset_id=dataset.dataset_id,
        dataset_version=dataset.dataset_version, corpus_sha256=digest(canonical_bytes(manifest)),
        index_sha256=digest(canonical_bytes(artifacts)),
        documentation_version=spec.version, source_revision=spec.revision,
        model_identities={key: value["identity"] for key, value in models.items()},
        model_configurations={
            key: {name: value for name, value in settings.items()
                  if name != "identity" and isinstance(value, (str, int, float, bool))}
            for key, settings in models.items()
        },
        chunking=ChunkingSettings(
            chunk_size=config.chunk_size, chunk_overlap=config.chunk_overlap,
            token_counter="whitespace",
            strategy="structure" if isinstance(config, StructureChunkingConfig) else "fixed",
        ),
        retrieval=RetrievalSettings(
            strategy=strategy, top_k=max(k_values), candidate_limit=candidate_limit,
            rerank_limit=rerank_limit, rrf_k=rrf_k,
            parameters={"tracing_enabled": trace, "context_enabled": context_config is not None,
                        "evidence_protocol": evidence_protocol},
        ),
    )
    result = ExperimentResult(
        run_id=run_id, created_at=datetime.now(UTC), config=experiment_config,
        queries=observations,
        aggregate_metrics=aggregate_query_metrics(
            query.metrics for query in observations if query.failure is None
        ),
        failures=[ExperimentFailure(query_id=q.query_id, reason=q.failure)
                  for q in observations if q.failure is not None],
    )
    export_run(directory, result, {
        "git": git, "benchmark_sha256": digest(benchmark.read_bytes()),
        "corpus_manifest_sha256": digest(canonical_bytes(manifest)),
        "index_artifact_hashes": artifacts, "models": models, "environment": environment(),
        "seed": seed, "threads": threads, "batch_size": batch_size, "k_values": k_values,
        "split": split, "held_out_authorized": authorize_test,
        "index_build_ms": build_ms, "memory_measurement": None,
        "adaptive_policy": adaptive_config.model_dump() if adaptive_config is not None else None,
        "inference_configuration": (inference_config.model_dump()
                                    if inference_config is not None else None),
        "evidence_policy": "complete raw-source token span inside one retrieved chunk",
        "latency_policy": "no warm-up; model loading and index building excluded from query times",
    }, dataset)
    return directory


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", choices=EVALUATION_STRATEGIES, default="bm25")
    parser.add_argument("--adaptive-policy", type=Path, help="Versioned AdaptiveConfig JSON")
    parser.add_argument("--inference-config", type=Path)
    parser.add_argument(
        "--benchmark", type=Path, default=Path("benchmarks/fastapi_pilot_v0.1.json")
    )
    parser.add_argument("--corpus-root", type=Path, default=Path("data/research"))
    parser.add_argument("--output-root", type=Path, default=Path("data/research/runs"))
    parser.add_argument("--split", choices=("dev", "test"), default="dev")
    parser.add_argument("--authorize-held-out", action="store_true")
    parser.add_argument("--k", nargs="+", type=int, default=[1, 3, 5, 10])
    for flag, default in (
        ("chunk-size", 400), ("chunk-overlap", 50), ("seed", 0), ("threads", 1),
        ("candidate-limit", 50), ("rerank-limit", 30), ("rrf-k", 60), ("batch-size", 32),
    ):
        parser.add_argument("--" + flag, type=int, default=default)
    parser.add_argument("--embedding-revision")
    parser.add_argument("--reranker-revision")
    parser.add_argument("--chunk-strategy", choices=("fixed", "structure"), default="fixed")
    parser.add_argument("--trace", action="store_true", help="Export structured retrieval traces")
    parser.add_argument("--context-token-budget", type=int, default=None)
    parser.add_argument("--evidence-protocol", default="strict-single-chunk-v1",
                        choices=("strict-single-chunk-v1", "source-token-union-v2"))
    args = parser.parse_args()
    output = run(
        args.corpus_root, args.benchmark, args.baseline, args.split, args.authorize_held_out,
        args.output_root, config=(
            StructureChunkingConfig if args.chunk_strategy == "structure" else ChunkingConfig
        )(args.chunk_size, args.chunk_overlap),
        k_values=tuple(args.k), seed=args.seed, threads=args.threads,
        candidate_limit=args.candidate_limit, rerank_limit=args.rerank_limit, rrf_k=args.rrf_k,
        batch_size=args.batch_size, embedding_revision=args.embedding_revision,
        reranker_revision=args.reranker_revision,
        trace=args.trace,
        context_config=(ContextConfig(token_budget=args.context_token_budget)
                        if args.context_token_budget is not None else None),
        evidence_protocol=args.evidence_protocol,
        adaptive_config=(AdaptiveConfig.model_validate_json(args.adaptive_policy.read_bytes())
                         if args.adaptive_policy is not None else None),
        inference_config=(InferenceConfig.model_validate_json(args.inference_config.read_bytes())
                          if args.inference_config is not None else None),
    )
    print(output)
    payload = json.loads((output / "result.json").read_bytes())
    if payload["result"]["failures"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
