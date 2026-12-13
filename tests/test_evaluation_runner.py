"""Synthetic runner checks with manually specified rankings and no model downloads."""

from __future__ import annotations

import hashlib
import json
import sys
from types import SimpleNamespace

import pytest

from src.evaluation import runner
from src.evaluation.baselines import BASELINES, RetrievalBaseline
from src.evaluation.corpus import CorpusSpec, acquire_corpus, document_id, source_span
from src.evaluation.research_index import (
    canonical_bytes,
    evidence_for_chunk,
    research_chunks,
)
from src.evaluation.schemas import BenchmarkDataset
from src.ingestion.chunker import ChunkingConfig


@pytest.fixture
def synthetic(tmp_path, monkeypatch):
    contents = {
        "a.md": b"# Alpha\n\nThe lantern is cerulean.\n\nA compass points north.\n",
        "b.md": b"# Beta\n\nCopper conducts electricity.\n",
    }
    spec = CorpusSpec(
        "synthetic", "1", "a" * 40, "https://github.com/example/docs",
        "MIT", "https://example.com/LICENSE", "Synthetic fixture",
        {name: hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
         for name, data in contents.items()},
    )
    root = tmp_path / "corpus"
    acquire_corpus(root, spec, lambda url: contents[url.rsplit("/", 1)[1]])
    ids = {name: document_id(spec, name) for name in contents}
    span = source_span(contents["a.md"], ids["a.md"], 3, 3)
    queries = []
    for query_id, question, answerable, split in (
        ("answer", "What color is the lantern?", True, "dev"),
        ("missing", "How is OAuth configured?", False, "dev"),
        ("failure", "fail", True, "dev"),
        ("held", "Which color?", True, "test"),
    ):
        queries.append({
            "query_id": query_id, "question": question, "category": "synthetic",
            "answerable": answerable, "split": split,
            "documentation_version": spec.version, "source_revision": spec.revision,
            "reference_answers": ["cerulean"] if answerable else [],
            "relevant_document_ids": [ids["a.md"]] if answerable else [],
            "relevance_judgments": [
                {"document_id": doc_id, "grade": 3 if name == "a.md" and answerable else 0}
                for name, doc_id in ids.items()
            ],
            "evidence_spans": [{
                "span_id": span["span_id"], "document_id": span["document_id"],
                "start_line": 3, "end_line": 3, "source_sha256": span["sha256"],
            }] if answerable else [],
        })
    dataset = BenchmarkDataset(
        dataset_id="synthetic", dataset_version="1", documentation_version=spec.version,
        source_revision=spec.revision, annotation_status="provisional", queries=queries,
    )
    benchmark = tmp_path / "benchmark.json"
    benchmark.write_bytes(canonical_bytes(dataset.model_dump()))
    monkeypatch.setattr(runner, "__file__", str(tmp_path / "src/evaluation/runner.py"))
    return root, spec, benchmark, dataset, tmp_path / "data/research/runs", contents


class FixtureBaseline:
    def __init__(self, chunks, directory, strategy, **kwargs):
        self.chunks = chunks
        self.models = {}
        (directory / "synthetic.json").write_bytes(canonical_bytes(chunks))

    def search(self, question):
        if question == "fail":
            raise RuntimeError("synthetic failure")
        return [{**chunk, "score": 1.0} for chunk in self.chunks], {"fixture": 0.5}


def test_run_metrics_failures_provenance_and_exports(synthetic):
    root, spec, benchmark, _, output, _ = synthetic
    directory = runner.run(
        root, benchmark, "bm25", spec=spec, output_root=output,
        backend_factory=FixtureBaseline,
    )
    payload = json.loads((directory / "result.json").read_bytes())
    result = payload["result"]
    assert len(result["queries"]) == 3
    assert result["failures"] == [
        {"query_id": "failure", "reason": "RuntimeError: synthetic failure"}
    ]
    assert result["aggregate_metrics"]["precision@1"] == {"mean": 1.0, "evaluated_queries": 1}
    assert result["aggregate_metrics"]["all_required_evidence@1"]["mean"] == 1.0
    assert result["aggregate_metrics"]["precision@3"]["mean"] == pytest.approx(1 / 3)
    assert payload["answerability_groups"]["unanswerable"]["selected"] == 1
    assert payload["answerability_groups"]["unanswerable"]["aggregate_metrics"]["mrr@1"][
        "mean"
    ] is None
    assert payload["provenance"]["benchmark_sha256"] == hashlib.sha256(
        benchmark.read_bytes()
    ).hexdigest()
    assert payload["provenance"]["index_artifact_hashes"]
    assert payload["latency"]["total"]["observations"] == 2
    assert payload["provenance"]["memory_measurement"] is None
    assert (directory / "queries.csv").read_text().count("\n") == 4
    assert "evidence_ids" in (directory / "rankings.csv").read_text()
    assert "provisional" in (directory / "report.md").read_text()


def test_held_out_requires_explicit_authorization_before_build(synthetic):
    root, spec, benchmark, _, output, _ = synthetic
    with pytest.raises(ValueError, match="authorize-held-out"):
        runner.run(root, benchmark, "bm25", split="test", spec=spec, output_root=output)
    assert not output.exists()
    directory = runner.run(
        root, benchmark, "bm25", split="test", authorize_test=True,
        spec=spec, output_root=output, backend_factory=FixtureBaseline,
    )
    result = json.loads((directory / "result.json").read_bytes())
    assert [q["query_id"] for q in result["result"]["queries"]] == ["held"]


def test_tampered_span_rejected_and_production_output_disallowed(synthetic):
    root, spec, benchmark, _, output, _ = synthetic
    with pytest.raises(ValueError, match="under data/research"):
        runner.run(root, benchmark, "bm25", spec=spec, output_root=output.parent.parent / "kbs")
    data = json.loads(benchmark.read_bytes())
    data["queries"][0]["evidence_spans"][0]["source_sha256"] = "0" * 64
    benchmark.write_bytes(canonical_bytes(data))
    with pytest.raises(ValueError, match="invalid evidence"):
        runner.run(root, benchmark, "bm25", spec=spec, output_root=output)


def test_source_mapping_preserves_production_chunks_and_conservative_evidence(synthetic):
    root, spec, _, dataset, _, contents = synthetic
    config = ChunkingConfig(5, 1)
    chunks = research_chunks(root, spec, config)
    assert chunks == research_chunks(root, spec, config)
    matching = [chunk for chunk in chunks if "cerulean" in chunk["text"]]
    assert len(matching) == 2  # The second chunk includes the final token as overlap.
    assert evidence_for_chunk(matching[0], dataset.queries[0], contents["a.md"].decode()) == [
        dataset.queries[0].evidence_spans[0].span_id
    ]
    assert evidence_for_chunk(matching[1], dataset.queries[0], contents["a.md"].decode()) == []
    dataset.queries[0].evidence_spans[0].start_line = 1
    assert evidence_for_chunk(matching[0], dataset.queries[0], contents["a.md"].decode()) == []


def test_build_failures_are_preserved(synthetic):
    root, spec, benchmark, _, output, _ = synthetic

    def fail(*args, **kwargs):
        raise RuntimeError("build failed")

    with pytest.raises(RuntimeError, match="build failed"):
        runner.run(root, benchmark, "bm25", spec=spec, output_root=output, backend_factory=fail)
    failures = list(output.rglob("build-failure.json"))
    assert len(failures) == 1
    assert json.loads(failures[0].read_bytes())["failure"] == "RuntimeError: build failed"


def test_percentiles_and_git_metadata(tmp_path, monkeypatch):
    assert runner.percentile([], .95) is None
    assert runner.percentile([2], .95) == 2
    assert runner.percentile([0, 10], .95) == 9.5
    (tmp_path / "new.py").write_text("print(1)")

    def git_output(arguments, **kwargs):
        command = arguments[3]
        return {
            "status": b"?? new.py", "diff": b"tracked diff",
            "ls-files": b"new.py", "rev-parse": b"a" * 40,
        }[command]

    monkeypatch.setattr(runner.subprocess, "check_output", git_output)
    metadata = runner.git_metadata(tmp_path)
    assert metadata["revision"] == "a" * 40
    assert metadata["dirty"] is True
    assert metadata["untracked_file_hashes"] == {
        "new.py": hashlib.sha256((tmp_path / "new.py").read_bytes()).hexdigest()
    }

    def unavailable(*args, **kwargs):
        raise FileNotFoundError("git unavailable")

    monkeypatch.setattr(runner.subprocess, "check_output", unavailable)
    assert runner.git_metadata(tmp_path) == {"revision": "unavailable", "dirty": None}


def test_cli_uses_the_normal_export_path_and_signals_query_failure(synthetic, monkeypatch):
    root, spec, benchmark, _, output, _ = synthetic
    execute = runner.run

    def synthetic_run(*args, **kwargs):
        return execute(*args, **kwargs, spec=spec, backend_factory=FixtureBaseline)

    monkeypatch.setattr(runner, "run", synthetic_run)
    monkeypatch.setattr(sys, "argv", [
        "evaluation", "--baseline", "bm25", "--benchmark", str(benchmark),
        "--corpus-root", str(root), "--output-root", str(output),
    ])
    with pytest.raises(SystemExit) as error:
        runner.main()
    assert error.value.code == 1
    assert len(list(output.rglob("result.json"))) == 1


@pytest.mark.parametrize("strategy", BASELINES)
def test_real_retrieval_adapters_with_synthetic_models(synthetic, monkeypatch, strategy):
    import numpy as np

    class Encoder:
        def __init__(self, *args, **kwargs):
            assert kwargs["device"] == "cpu"
            assert kwargs["local_files_only"] is True

        def __getitem__(self, key):
            return SimpleNamespace(auto_model=SimpleNamespace(
                config=SimpleNamespace(_commit_hash="synthetic")
            ))

        def encode(self, texts, **kwargs):
            return np.array([[1., float("Copper" in text)] for text in texts], dtype=np.float32)

    class Cross:
        def __init__(self, *args, **kwargs):
            assert kwargs["device"] == "cpu"
            assert kwargs["local_files_only"] is True
            self.model = SimpleNamespace(config=SimpleNamespace(_commit_hash="synthetic"))

        def predict(self, pairs):
            return np.arange(len(pairs), dtype=float)

    monkeypatch.setitem(sys.modules, "sentence_transformers", SimpleNamespace(
        SentenceTransformer=Encoder, CrossEncoder=Cross
    ))
    root, spec, _, _, output, _ = synthetic
    chunks = research_chunks(root, spec, ChunkingConfig())
    output.mkdir(parents=True)
    baseline = RetrievalBaseline(chunks, output, strategy)
    results, timings = baseline.search("lantern")
    assert {item["chunk_id"] for item in results} == {item["chunk_id"] for item in chunks}
    assert all(value >= 0 for value in timings.values())
    assert all(value >= 0 for value in baseline.build_timings_ms.values())
    assert "bm25_index" in baseline.build_timings_ms
    if strategy != "bm25":
        assert (output / "research.faiss").is_file()
        assert baseline.models["embedding"]["resolved_revision"] == "synthetic"
        assert {"embedding_model_load", "document_embedding", "faiss_index"} <= (
            baseline.build_timings_ms.keys()
        )


def test_trace_is_exported_with_configuration_using_fixture_backend(synthetic):
    from src.retrieval.tracing import RetrievalTrace

    class TracedFixture(FixtureBaseline):
        def search(self, question):
            self.last_trace = RetrievalTrace(configuration={"strategy": "fixture"})
            rows, timing = super().search(question)
            self.last_trace.record("bm25", rows, timing["fixture"])
            return rows, timing

    root, spec, benchmark, _, output, _ = synthetic
    directory = runner.run(
        root, benchmark, "bm25", spec=spec, output_root=output,
        backend_factory=TracedFixture, trace=True,
    )
    result = json.loads((directory / "result.json").read_bytes())["result"]
    assert result["config"]["retrieval"]["parameters"]["tracing_enabled"] is True
    assert result["queries"][0]["trace"]["schema_version"] == "1.0"
    assert result["queries"][0]["trace"]["stages"][0]["candidate_count"] > 0


def test_opt_in_structure_strategy_uses_exact_offsets_and_exports_config(synthetic):
    from src.ingestion.structured import StructureChunkingConfig

    root, spec, benchmark, _, output, _ = synthetic
    config = StructureChunkingConfig(30, 3)
    records = research_chunks(root, spec, config)
    assert all(record["source_token_offsets"] and record["parent_id"] for record in records)
    directory = runner.run(root, benchmark, "bm25", spec=spec, config=config,
                           output_root=output, backend_factory=FixtureBaseline)
    payload = json.loads((directory / "result.json").read_bytes())
    assert payload["result"]["config"]["chunking"]["strategy"] == "structure"
    assert payload["result"]["config"]["chunking"]["schema_version"] == "1.0"


def test_opt_in_context_and_union_evidence_exports_without_replacing_v1(synthetic):
    from src.ingestion.structured import StructureChunkingConfig
    from src.retrieval.context import ContextConfig

    root, spec, benchmark, _, output, _ = synthetic
    directory = runner.run(
        root, benchmark, "bm25", spec=spec, config=StructureChunkingConfig(30, 3),
        output_root=output, backend_factory=FixtureBaseline,
        context_config=ContextConfig(100), evidence_protocol="source-token-union-v2",
    )
    result = json.loads((directory / "result.json").read_bytes())["result"]
    query = result["queries"][0]
    assert query["failure"] is None
    assert query["context"]["sources"]
    assert query["context_token_count"] <= 100
    assert query["trace"]["schema_version"] == "1.1"
    assert query["trace"]["context_selection"]["signals"]["heuristic_only"] is True
    assert "all_required_evidence@1" in query["metrics"]
    assert "union_all_required_evidence@1" in query["metrics"]
    assert "context_union_all_required_evidence" in query["metrics"]
    assert result["config"]["retrieval"]["parameters"]["context_enabled"] is True


@pytest.mark.parametrize("feature", ["plain", "recovery", "selective"])
def test_adaptive_strategy_exports_routing_and_policy_with_fixture_retrievers(synthetic, feature):
    from src.retrieval.adaptive import AdaptiveConfig, AdaptiveSearcher
    from src.retrieval.tracing import RetrievalTrace

    class AdaptiveFixture(FixtureBaseline):
        def search(self, question):
            self.last_trace = RetrievalTrace() if self.trace_enabled else None
            def retrieve(query, top_k):
                return [{**chunk, "score": float(len(self.chunks)-i)}
                        for i, chunk in enumerate(self.chunks[:top_k])]
            searcher = SimpleNamespace(search=retrieve)
            result = AdaptiveSearcher(searcher, searcher, config=self.adaptive_config).search(
                question, trace=self.last_trace)
            return result.results, result.timings_ms

    root, spec, benchmark, _, output, _ = synthetic
    recovery = feature == "recovery"
    policy = (AdaptiveConfig.model_validate({"recovery": {}}) if recovery else
              AdaptiveConfig.model_validate({"reranking_policy": {}})
              if feature == "selective" else None)
    directory = runner.run(root, benchmark, "adaptive", spec=spec, output_root=output,
                           backend_factory=AdaptiveFixture, trace=True, adaptive_config=policy)
    payload = json.loads((directory / "result.json").read_bytes())
    assert payload["provenance"]["adaptive_policy"]["schema_version"] == "1.0"
    assert payload["result"]["config"]["retrieval"]["strategy"] == "adaptive"
    assert payload["result"]["queries"][0]["trace"]["routing"]["resources"]["stage_calls"] <= 3
    assert ("recovery_summary" in payload) is recovery
    trace = payload["result"]["queries"][0]["trace"]
    if recovery:
        assert trace["schema_version"] == "1.3"
        assert trace["recovery"]["schema_version"] == "1.0"
        assert payload["provenance"]["adaptive_policy"]["recovery"]["max_attempts"] == 2
        assert payload["recovery_summary"]["traced_queries"] == 3
    elif feature == "selective":
        assert trace["schema_version"] == "1.5"
        assert payload["reranking_usage"]["traced_queries"] == 3
        assert payload["reranking_usage"]["outcomes"]["bypass"] == 3
    else:
        assert trace["schema_version"] == "1.2" and "recovery" not in trace


def test_inference_policy_export_uses_effective_threads(synthetic):
    from src.retrieval.resources import InferenceConfig

    root, spec, benchmark, _, output, _ = synthetic
    directory = runner.run(root, benchmark, "bm25", spec=spec, output_root=output,
                           backend_factory=FixtureBaseline,
                           inference_config=InferenceConfig(cpu_threads=2))
    payload = json.loads((directory / "result.json").read_bytes())
    assert payload["provenance"]["threads"] == 2
    assert payload["provenance"]["inference_configuration"]["cpu_threads"] == 2
