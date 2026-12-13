"""Publish small read-only lab projections from existing local experiment outputs."""
import argparse
import hashlib
import json
import re
from pathlib import Path

from src.api.evaluation_lab import MAX_BYTES, LabReport

QUALITY = re.compile(r"^(recall|precision|mrr|map|ndcg)@(?:1|3|5|10)$")
PHASE4E = ("bm25", "dense", "hybrid", "reranked", "adaptive", "adaptive_recovery",
           "adaptive_recovery_selective")


def read(path: Path) -> dict:
    with path.open("rb") as stream:
        data = stream.read(160*1024**2+1)
    if len(data) > 160*1024**2:
        raise ValueError("input exceeds offline projection limit")
    return json.loads(data)


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def published_models(raw: dict) -> dict:
    models = {}
    for key in ("embedding", "reranker"):
        model = raw.get(key, {})
        if identity := model.get("identity"):
            models[key] = identity
        if revision := model.get("resolved_revision"):
            models[f"{key}_revision"] = revision
    return models


def trace_sample(strategy: str, query_id: str, trace: dict) -> dict:
    def token(value: str) -> str:
        return value if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.@+-]{0,127}", value) else "omitted"

    route = trace.get("routing", {})
    decisions = [(token(d["action"]), token(d["reason"])) for d in route.get("decisions", [])]
    for item in (trace.get("recovery") or {}).get("attempts", []):
        decisions.append(("recovery_"+token(item["outcome"]), token(item["reason"])))
    if selective := trace.get("selective_reranking"):
        decisions.append(("reranking_"+token(selective["outcome"]), token(selective["reason"])))
    return {
        "strategy": strategy, "query_id": query_id, "decisions": decisions[:48],
        "resources": route.get("resources", {}),
        "stages": [{
            "name": token(stage["name"]), "count": stage["candidate_count"],
            "latency_ms": stage["latency_ms"],
            "candidates": [{
                "id": digest(c["chunk_id"]), "rank": c["rank"], "score": c["score"],
                "rank_change": c.get("rank_change"),
                "contributions": {token(k): v for k, v in c.get("rrf_contributions", {}).items()},
            } for c in stage["candidates"][:10]],
        } for stage in trace["stages"][:12]],
    }


def strategy(name, raw, metrics, observations):
    def first(key, alt):
        return raw.get(key, raw.get(alt))
    costs = {"response_p50_ms": first("response_p50_ms", "p50_ms"),
             "response_p95_ms": first("response_p95_ms", "p95_ms"),
             "settled_p95_ms": raw.get("settled_p95_ms"),
             "cpu_total_s": (raw["cpu_ms"]/1000 if "cpu_ms" in raw else raw.get("cpu_seconds")),
             "sampled_peak_rss_mib": raw.get("observed_peak_rss_mib"),
             "lifetime_peak_rss_mib": raw.get("lifetime_peak_rss_mib")}
    quality = {k: v["mean"] for k, v in metrics.items() if QUALITY.fullmatch(k)}
    return {"name": name, "quality": quality,
            "costs": costs, "queries": {k: v.get("ndcg@10") for k, v in observations.items()},
            "outcomes": {key: raw[key] for key in ("fallback_queries", "recovery_accepted",
                                                  "recovery_attempts", "reranking_frequency")
                         if key in raw}}


def pilot(root: Path, cohort: str, names: tuple[str, ...]) -> LabReport:
    p = read(root/"provenance.json")
    selected = p["selected"] if "selected" in p else p["selection"]["query_ids"]
    reports, traces = [], []
    persisted = read(root/"summary.json") if cohort == "phase4f" else None
    for name in names:
        raw = persisted[name] if persisted else read(root/(name+".json"))
        queries = raw["queries"]
        reports.append(strategy(name, raw, raw["metrics"],
                                {row["query_id"]: row["metrics"] for row in queries}))
        for row in queries[:3]:
            traces.append(trace_sample(name, row["query_id"], row["trace"]))
    return LabReport(
        id=cohort, benchmark="FastAPI-pilot-0.2.1", split="dev", classification="preliminary",
        protocol="first-10-chunks-unique-document", queries=len(selected),
        cohort_sha256=digest(json.dumps(sorted(selected))),
        benchmark_sha256=p["benchmark_sha256"], corpus_sha256=p["corpus_manifest_sha256"],
        revision=(p.get("host_git") or p.get("host", {})).get("revision"),
        cpu_threads=p["inference"]["cpu_threads"], models=published_models(p["models"]),
        strategies=reports, traces=traces,
    )


def external(root: Path, name: str) -> LabReport:
    p = read(root/"result.json")
    if p["smoke"] or p["provenance"]["split"] != "train":
        raise ValueError("expected completed training-subset run")
    reports = []
    for method, run in p["runs"].items():
        m = run["metrics"]
        reports.append(strategy(method, run, m["aggregate"], m["per_query"]))
    return LabReport(
        id=name, benchmark=name, split="train", classification="preliminary",
        protocol="native-unit-trec-linear-v1", queries=len(p["selected_queries"]),
        cohort_sha256=digest(json.dumps(sorted(p["selected_queries"]))),
        corpus_sha256=p["row_hashes"]["corpus"], models=published_models(p["models"]),
        revision=p["host_git"]["revision"], cpu_threads=p["settings"]["threads"],
        strategies=reports,
    )


def smoke(raw: dict) -> LabReport:
    model = raw["metrics"]
    return LabReport(
        id="verified-qa-smoke", benchmark="synthetic-grounding", split="synthetic",
        classification="synthetic-smoke", protocol="static-claim-correspondence", queries=1,
        models={"generation": "qwen2.5:3b"},
        strategies=[{"name": "verified-qa", "quality": {},
                     "costs": {k: model.get(k) for k in (
                         "wall_ms", "process_cpu_ms", "ollama_cpu_ms")},
                     "outcomes": {**{k: model.get(k) for k in (
                         "supported_claim_rate", "citation_validity_rate", "answer_coverage_proxy",
                         "corrections_accepted", "model_calls")},
                         "abstentions": int(raw["decision"] == "abstain")}}],
    )


def execution(raw: dict) -> LabReport:
    return LabReport(
        id="offline-execution", benchmark="user-supplied-offline-check", split="synthetic",
        classification="synthetic-execution", protocol="offline-code-checks", queries=1,
        strategies=[{"name": "offline-execution", "quality": {}, "costs": {},
                     "outcomes": {key: raw["metrics"].get(key) for key in (
                         "execution_success", "functional_check_pass_rate",
                         "verification_coverage", "correction_success")}}],
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--research", type=Path, default=Path("data/research"))
    parser.add_argument("--output", type=Path, default=Path("data/research/lab"))
    parser.add_argument("--synthetic-execution-report", type=Path)
    parser.add_argument("--public-preview", action="store_true",
                        help="Publish only aggregate FastAPI development results")
    args = parser.parse_args()
    root = args.research
    plan = [
        (root/"phase4e/full/provenance.json",
         lambda: pilot(root/"phase4e/full", "phase4e", PHASE4E)),
        (root/"phase4f-verified/provenance.json",
         lambda: pilot(root/"phase4f-verified", "phase4f", ("hybrid", "refined"))),
        (root/"phase1f2/scifact-full/result.json",
         lambda: external(root/"phase1f2/scifact-full", "scifact")),
        (root/"phase1f2/stackoverflow-full/result.json",
         lambda: external(root/"phase1f2/stackoverflow-full", "stackoverflowqa")),
        (root/"phase5-smoke-64c9366a/result.json",
         lambda: smoke(read(root/"phase5-smoke-64c9366a/result.json"))),
    ]
    if supplied := args.synthetic_execution_report:
        plan.append((supplied, lambda: execution(read(supplied))))
    if args.public_preview:
        if args.synthetic_execution_report:
            parser.error("public preview excludes imported execution reports")
        plan = plan[:1]
    reports = [project() for path, project in plan if path.is_file()]
    if args.public_preview:
        if not reports:
            parser.error("saved Phase 4E run is required to regenerate the preview")
        for report in reports:
            report.traces = []
            for row in report.strategies:
                row.queries = {}
    args.output.mkdir(parents=True, exist_ok=False)
    for report in reports:
        data = report.model_dump_json(indent=2).encode()
        if len(data) > MAX_BYTES:
            raise ValueError("projection too large")
        (args.output/(report.id+".json")).write_bytes(data)
        print(report.id, report.queries, len(data))


if __name__ == "__main__":
    main()
