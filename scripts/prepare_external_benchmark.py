"""Validate local BEIR files or local CoIR JSONL exports without network access."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from src.evaluation.external import ExternalProvenance, adapt_rows, load_beir
from src.evaluation.research_index import digest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--format", choices=("beir", "coir-jsonl", "rows-jsonl"), required=True)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--provenance", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    source = ExternalProvenance.model_validate_json(args.provenance.read_bytes())
    allowed = (Path(__file__).resolve().parents[1] / "data/research/external").resolve()
    output = args.output.resolve()
    if allowed not in output.parents:
        raise ValueError("output must be a new directory under data/research/external")
    if args.format == "beir":
        if source.framework != "beir":
            raise ValueError("provenance framework differs from input format")
        benchmark = load_beir(args.input, source)
    else:
        if args.format == "coir-jsonl" and source.framework != "coir":
            raise ValueError("provenance framework differs from input format")
        rows = []
        qrels_name = (
            "qrels.jsonl" if "qrels.jsonl" in source.file_sha256 else f"qrels/{source.split}.jsonl"
        )
        base = args.input.resolve()
        for name in ("corpus.jsonl", "queries.jsonl", qrels_name):
            path = (base / name).resolve()
            if base not in path.parents:
                raise ValueError("input path escapes dataset directory")
            if (
                name not in source.file_sha256
                or digest(path.read_bytes()) != source.file_sha256[name]
            ):
                raise ValueError(f"missing or mismatched checksum: {name}")
            with path.open(encoding="utf-8") as stream:
                rows.append([json.loads(line) for line in stream if line.strip()])
        benchmark = adapt_rows(*rows, source)
    benchmark.export(output)
    print(
        f"Validated {len(benchmark.corpus)} native units, "
        f"{len(benchmark.evaluation_query_ids)} judged queries; split={source.split}"
    )


if __name__ == "__main__":
    main()
