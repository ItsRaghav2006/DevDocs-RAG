"""Deterministically convert approved downloads and verify adapter/evaluator parity."""

from __future__ import annotations
import __future__

import argparse
import ast
import copy
import csv
import importlib.metadata
import json
import logging
from collections import Counter
from pathlib import Path

from scripts.acquire_external_datasets import EVALUATORS, REPOSITORIES, store_file
from src.evaluation.external import ExternalProvenance, adapt_rows, evaluate_external
from src.evaluation.research_index import canonical_bytes, digest


def jsonl_bytes(rows: list[dict]) -> bytes:
    return b"".join(
        (json.dumps(row, sort_keys=True, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
        for row in rows
    )


def validate_membership(query_rows: list[dict], split_ids: dict[str, list[str]]) -> dict:
    partitions = {row["_id"]: row.get("partition") for row in query_rows}
    selected = set()
    for split, identifiers in split_ids.items():
        if selected & set(identifiers):
            raise ValueError("official query splits overlap")
        selected.update(identifiers)
        for identifier in identifiers:
            if identifier not in partitions:
                raise ValueError("split references an unknown query")
            if partitions[identifier] is not None and partitions[identifier] != split:
                raise ValueError("qrels disagree with native query partition")
    return {
        "native_partition_counts": dict(Counter(
            row.get("partition", "absent") for row in query_rows
        )),
        "selected_split_counts": {split: len(ids) for split, ids in split_ids.items()},
        "unjudged_query_count": len(partitions.keys() - selected),
        "membership_validated": True,
    }


def official_evaluator(path: Path):
    """Execute the unchanged official static evaluate method in its required namespace."""
    import pytrec_eval

    tree = ast.parse(path.read_text(encoding="utf-8"))
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef)
               and node.name == "EvaluateRetrieval")
    method = copy.deepcopy(next(node for node in cls.body if isinstance(node, ast.FunctionDef)
                                and node.name == "evaluate"))
    method.decorator_list = []
    namespace = {
        "pytrec_eval": pytrec_eval, "logging": logging, "logger": logging.getLogger("parity")
    }
    module = ast.fix_missing_locations(ast.Module(body=[method], type_ignores=[]))
    exec(compile(module, str(path), "exec", flags=__future__.annotations.compiler_flag), namespace)
    return namespace["evaluate"]


def parity(benchmark, evaluators: dict, k_values=(1, 3, 5, 10)) -> dict:
    # Deterministic controlled rankings of real TRAIN judgments. No retrieval model is called.
    selected = benchmark.evaluation_query_ids[:8]
    reduced = copy.deepcopy(benchmark)
    reduced.qrels = {query: benchmark.qrels[query] for query in selected}
    results = {}
    corpus_ids = sorted(benchmark.corpus)
    for number, query in enumerate(selected):
        positive = [doc for doc, grade in benchmark.qrels[query].items() if grade > 0]
        distractors = [doc for doc in corpus_ids if doc not in benchmark.qrels[query]
                       and doc != query][:12]
        ordering = distractors[:number % 4] + positive + distractors[number % 4:]
        results[query] = {doc: float(len(ordering) - rank) for rank, doc in enumerate(ordering)}
    custom = evaluate_external(reduced, results, k_values)
    deltas = {}
    for name, evaluate in evaluators.items():
        ndcg, average_precision, recall, precision = evaluate(
            copy.deepcopy(reduced.qrels), copy.deepcopy(results), list(k_values)
        )
        error = {}
        for external_name, official in (
            ("ndcg", ndcg), ("map", average_precision), ("recall", recall), ("precision", precision)
        ):
            for k in k_values:
                key = f"{external_name}@{k}"
                actual = custom["aggregate"][key]["mean"]
                official_key = {
                    "ndcg": f"NDCG@{k}", "map": f"MAP@{k}",
                    "recall": f"Recall@{k}", "precision": f"P@{k}",
                }[external_name]
                error[key] = abs(actual - official[official_key])
        if max(error.values()) > .0000051:
            raise ValueError(f"metric parity failed for {name}: {error}")
        deltas[name] = {"max_absolute_difference": max(error.values()), "by_metric": error}
    return {
        "protocol": "controlled-rankings-of-train-records", "query_ids": selected,
        "rankings": results, "k_values": k_values, "official_evaluators": deltas,
        "tolerance": .0000051,
        "reason": "Official wrappers round aggregate values to five decimals",
    }


def verify(root: Path) -> dict:
    import pyarrow.parquet as pq

    acquisition = json.loads((root / "acquisition.json").read_bytes())
    for file in acquisition["files"]:
        data = (root / file["path"]).read_bytes()
        if len(data) != file["size_bytes"] or digest(data) != file["sha256"]:
            raise ValueError("downloaded source checksum mismatch")
    official = {
        name: official_evaluator(root / "raw/evaluators" / name / "evaluation.py")
        for name in EVALUATORS
    }
    datasets = {}
    memberships = {}
    for name, corpus_repo, qrels_repo, expected_corpus, expected_queries in (
        ("scifact", "BeIR/scifact", "BeIR/scifact-qrels", 5183, 1109),
        ("stackoverflow", "CoIR-Retrieval/stackoverflow-qa-queries-corpus",
         "CoIR-Retrieval/stackoverflow-qa-qrels", 19931, 19931),
    ):
        corpus_root = root / "raw" / corpus_repo.replace("/", "--")
        qrels_root = root / "raw" / qrels_repo.replace("/", "--")
        corpus_path = next(corpus_root.rglob("corpus-*.parquet"))
        query_path = next(corpus_root.rglob("queries-*.parquet"))
        corpus_rows = pq.read_table(corpus_path).to_pylist()
        query_rows = pq.read_table(query_path).to_pylist()
        corpus_rows.sort(key=lambda row: row["_id"])
        query_rows.sort(key=lambda row: row["_id"])
        if len(corpus_rows) != expected_corpus or len(query_rows) != expected_queries:
            raise ValueError("corpus or query count differs from upstream metadata")
        destination = root / "converted" / name
        converted = {}
        for filename, rows in (("corpus.jsonl", corpus_rows), ("queries.jsonl", query_rows)):
            content = jsonl_bytes(rows)
            store_file(destination / filename, content)
            if [json.loads(line) for line in content.splitlines()] != rows:
                raise ValueError("conversion lost source fields")
            converted[filename] = {"sha256": digest(content), "bytes": len(content)}
        splits = {}
        parity_report = None
        for split in ("train", "test"):
            if name == "scifact":
                with (qrels_root / f"{split}.tsv").open(encoding="utf-8", newline="") as stream:
                    rows = list(csv.DictReader(stream, delimiter="\t"))
                rows.sort(key=lambda row: (row["query-id"], row["corpus-id"]))
            else:
                rows = pq.read_table(next(qrels_root.rglob(f"{split}-*.parquet"))).to_pylist()
                rows.sort(key=lambda row: (row["query_id"], row["corpus_id"]))
            content = jsonl_bytes(rows)
            store_file(destination / f"qrels/{split}.jsonl", content)
            source = ExternalProvenance(
                dataset_id=name, framework="beir" if name == "scifact" else "coir",
                split=split, official_splits=["train", "test"], retrieval_unit="document",
                source_urls=[f"https://huggingface.co/datasets/{corpus_repo}",
                             f"https://huggingface.co/datasets/{qrels_repo}"],
                source_revisions={repo: REPOSITORIES[repo] for repo in (corpus_repo, qrels_repo)},
                license_id="CC-BY-SA-4.0" if name == "scifact" else "CC-BY-SA-3.0",
                license_sources=[acquisition["licenses"][name]["source"]],
                file_sha256={
                    "corpus.jsonl": converted["corpus.jsonl"]["sha256"],
                    "queries.jsonl": converted["queries.jsonl"]["sha256"],
                    f"qrels/{split}.jsonl": digest(content),
                },
                conversion_notes="Sorted native IDs, UTF-8 LF JSONL, all Parquet columns retained.",
            )
            benchmark = adapt_rows(corpus_rows, query_rows, rows, source)
            store_file(
                destination / f"provenance-{split}.json", canonical_bytes(source.model_dump())
            )
            splits[split] = {
                "qrel_rows": len(rows), "judged_queries": len(benchmark.qrels),
                "positive_pairs": sum(grade > 0 for grades in benchmark.qrels.values()
                                      for grade in grades.values()),
                "grade_distribution": {
                    str(grade): sum(value == grade for values in benchmark.qrels.values()
                                   for value in values.values())
                    for grade in sorted({
                        v for values in benchmark.qrels.values() for v in values.values()
                    })
                },
                "duplicate_ids": 0, "duplicate_qrel_pairs": 0, "missing_references": 0,
                "converted_sha256": digest(content), "converted_bytes": len(content),
                "query_ids": benchmark.evaluation_query_ids,
            }
            if split == "train":
                parity_report = parity(benchmark, official)
            if split == "test":
                if set(splits["train"]["query_ids"]) & set(benchmark.evaluation_query_ids):
                    raise ValueError("official query splits overlap")
        datasets[name] = {
            "corpus_count": len(corpus_rows), "query_count": len(query_rows),
            "corpus_columns": list(corpus_rows[0]), "query_columns": list(query_rows[0]),
            "converted": converted, "splits": splits, "train_metric_parity": parity_report,
            "license": acquisition["licenses"][name],
        }
        memberships[name] = validate_membership(
            query_rows, {split: data["query_ids"] for split, data in splits.items()}
        )
    report = {
        "datasets": datasets,
        "conversion_environment": {
            package: importlib.metadata.version(package)
            for package in ("pyarrow", "pytrec-eval-terrier")
        },
        "source_manifest_sha256": digest((root / "acquisition.json").read_bytes()),
        "original_download_bytes": sum(file["size_bytes"] for file in acquisition["files"]),
        "notes": (
            "Dataset validation and controlled train-ranking parity only. No retrieval experiment."
        ),
    }
    store_file(root / "verification.json", canonical_bytes(report))
    store_file(root / "split-membership.json", canonical_bytes(memberships))
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("data/research/external/frozen-v1"))
    args = parser.parse_args()
    report = verify(args.root)
    for name, data in report["datasets"].items():
        print(name, data["corpus_count"], data["query_count"],
              {split: (info["qrel_rows"], info["judged_queries"])
               for split, info in data["splits"].items()})
        print("Train ranking metric parity", data["train_metric_parity"]["official_evaluators"])


if __name__ == "__main__":
    main()
