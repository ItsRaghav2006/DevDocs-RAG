"""Synthetic external-format fixtures, native identifiers and hand-checked TREC metrics."""

import json
import sys
from math import log2

import pytest

from src.evaluation.external import (
    ExternalProvenance,
    adapt_rows,
    evaluate_external,
    load_beir,
)
from src.evaluation.research_index import digest


def provenance(**changes):
    return ExternalProvenance(
        dataset_id="synthetic-external", framework="beir", split="test",
        official_splits=["train", "valid", "test"], retrieval_unit="document",
        source_urls=["https://example.com/dataset"], source_revisions={"source": "a" * 40},
        **changes,
    )


def fixture():
    corpus = [
        {"_id": doc, "title": "", "text": f"Native text for {doc}"} for doc in ("01", "b", "c")
    ]
    queries = [{"_id": query, "text": f"Question {query}"} for query in ("q", "zero", "unused")]
    qrels = [
        {"query-id": "q", "corpus-id": "01", "score": 4},
        {"query-id": "q", "corpus-id": "b", "score": 1},
        {"query-id": "zero", "corpus-id": "c", "score": 0},
    ]
    return corpus, queries, qrels


def test_native_ids_full_grades_no_inferred_evidence_or_answerability(tmp_path):
    benchmark = adapt_rows(*fixture(), provenance())
    assert benchmark.qrels["q"]["01"] == 4
    assert benchmark.evaluation_query_ids == ["q", "zero"]
    assert set(benchmark.queries) == {"q", "zero", "unused"}
    assert {record["doc_id"] for record in benchmark.retrieval_records()} == {"01", "b", "c"}
    benchmark.export(tmp_path / "external")
    data = json.loads((tmp_path / "external/external.json").read_bytes())
    assert data["answerability"] is None
    assert data["evidence_spans"] is None
    with pytest.raises(FileExistsError):
        benchmark.export(tmp_path / "external")


def test_coir_underscore_qrels_and_code_text_preserved():
    corpus, queries, qrels = fixture()
    corpus[0]["text"] = "def f():\n    return '<b>unsafe HTML</b>'"
    rows = [{key.replace("-", "_"): value for key, value in row.items()} for row in qrels]
    source = provenance().model_copy(update={"framework": "coir", "retrieval_unit": "passage"})
    benchmark = adapt_rows(corpus, queries, rows, source)
    assert benchmark.corpus["01"]["text"] == corpus[0]["text"]
    assert benchmark.provenance.split == "test"
    assert benchmark.provenance.retrieval_unit == "passage"


def test_hand_calculated_linear_ndcg_and_official_unit_metrics():
    benchmark = adapt_rows(*fixture(), provenance())
    result = evaluate_external(benchmark, {"q": {"b": 3., "c": 2., "01": 1.}, "zero": {}}, (1, 3))
    metrics = result["per_query"]["q"]
    assert metrics["precision@3"] == pytest.approx(2 / 3)
    assert metrics["recall@3"] == 1
    assert metrics["mrr@3"] == 1
    assert metrics["map@1"] == .5  # TREC divides by all relevant units, even above K.
    assert metrics["map@3"] == pytest.approx((1 + 2 / 3) / 2)
    assert metrics["ndcg@3"] == pytest.approx((1 + 4 / 2) / (4 + 1 / log2(3)))
    assert result["aggregate"]["ndcg@3"]["evaluated_queries"] == 2
    assert result["per_query"]["zero"]["ndcg@3"] == 0
    assert result["aggregate"]["all_required_evidence@3"]["mean"] is None
    assert result["zero_positive_qrel_queries"] == ["zero"]


def test_missing_results_flag_incomplete_official_coverage_and_tie_policy():
    benchmark = adapt_rows(*fixture(), provenance())
    result = evaluate_external(benchmark, {"q": {"01": 1., "b": 1.}}, (1,))
    assert result["per_query"]["q"]["ndcg@1"] == .25  # descending native ID puts b first
    assert result["missing_result_queries"] == ["zero"]
    assert result["official_query_coverage_complete"] is False


def test_self_id_exclusion_is_explicit():
    corpus = [{"_id": "q", "text": "same ID"}]
    queries = [{"_id": "q", "text": "query"}]
    qrels = [{"query-id": "q", "corpus-id": "q", "score": 1}]
    benchmark = adapt_rows(corpus, queries, qrels, provenance())
    assert evaluate_external(benchmark, {"q": {"q": 1.}}, (1,))["per_query"]["q"]["recall@1"] == 0
    assert evaluate_external(benchmark, {"q": {"q": 1.}}, (1,), False)[
        "per_query"
    ]["q"]["recall@1"] == 1


@pytest.mark.parametrize("mutation", ["duplicate", "unknown", "fractional", "alias"])
def test_invalid_qrels_rejected(mutation):
    corpus, queries, qrels = fixture()
    if mutation == "duplicate":
        qrels.append(qrels[0])
    elif mutation == "unknown":
        qrels[0]["corpus-id"] = "missing"
    elif mutation == "fractional":
        qrels[0]["score"] = 1.5
    else:
        qrels[0]["query_id"] = "conflicting"
    with pytest.raises(ValueError):
        adapt_rows(corpus, queries, qrels, provenance())


def test_beir_file_integrity_and_official_split(tmp_path):
    corpus, queries, _ = fixture()
    (tmp_path / "corpus.jsonl").write_text("\n".join(json.dumps(row) for row in corpus))
    (tmp_path / "queries.jsonl").write_text("\n".join(json.dumps(row) for row in queries))
    (tmp_path / "qrels").mkdir()
    (tmp_path / "qrels/test.tsv").write_text("query-id\tcorpus-id\tscore\nq\t01\t4\n")
    hashes = {name: digest((tmp_path / name).read_bytes())
              for name in ("corpus.jsonl", "queries.jsonl", "qrels/test.tsv")}
    source = provenance(file_sha256=hashes)
    assert load_beir(tmp_path, source).qrels == {"q": {"01": 4}}
    (tmp_path / "corpus.jsonl").write_text("tampered")
    with pytest.raises(ValueError, match="checksum"):
        load_beir(tmp_path, source)
    with pytest.raises(ValueError, match="official"):
        ExternalProvenance.model_validate({**source.model_dump(), "split": "dev"})


def test_adapter_records_work_with_existing_bm25():
    from src.retrieval.bm25_search import BM25Searcher

    benchmark = adapt_rows(*fixture(), provenance())
    ranked = BM25Searcher(benchmark.retrieval_records()).search("Native", top_k=3)
    scores = {record["doc_id"]: record["score"] for record in ranked}
    result = evaluate_external(benchmark, {"q": scores, "zero": {}}, (1, 3))
    assert result["official_query_coverage_complete"] is True


@pytest.mark.parametrize("layout", ["coir-flat", "beir-rows"])
def test_coir_local_preparation_cli(tmp_path, monkeypatch, layout):
    from scripts import prepare_external_benchmark as cli

    corpus, queries, qrels = fixture()
    raw = tmp_path / "input"
    raw.mkdir()
    hashes = {}
    qrels_name = "qrels.jsonl" if layout == "coir-flat" else "qrels/test.jsonl"
    for name, rows in (
        ("corpus.jsonl", corpus), ("queries.jsonl", queries), (qrels_name, qrels)
    ):
        path = raw / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(json.dumps(row) for row in rows), encoding="utf-8")
        hashes[name] = digest(path.read_bytes())
    metadata = provenance(file_sha256=hashes).model_dump()
    metadata["framework"] = "coir" if layout == "coir-flat" else "beir"
    source = tmp_path / "provenance.json"
    source.write_text(json.dumps(metadata), encoding="utf-8")
    output = tmp_path / "data/research/external/prepared"
    monkeypatch.setattr(cli, "__file__", str(tmp_path / "scripts/prepare_external_benchmark.py"))
    monkeypatch.setattr(sys, "argv", [
        "prepare", "--format", "coir-jsonl" if layout == "coir-flat" else "rows-jsonl",
        "--input", str(raw),
        "--provenance", str(source), "--output", str(output),
    ])
    cli.main()
    normalized = json.loads((output / "external.json").read_bytes())
    assert normalized["provenance"]["split"] == "test"
    assert normalized["qrels"]["q"]["01"] == 4
