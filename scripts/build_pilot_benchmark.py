"""Build or check the provisional pilot benchmark from source-line annotations."""

from __future__ import annotations

import argparse
from pathlib import Path

from src.evaluation.pilot import build_pilot_dataset, dataset_bytes

ANNOTATIONS = Path("benchmarks/fastapi_pilot_v0.1.annotations.jsonl")
OUTPUT = Path("benchmarks/fastapi_pilot_v0.1.json")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="verify the committed snapshot")
    parser.add_argument("--corpus-root", type=Path, default=Path("data/research"))
    args = parser.parse_args()
    dataset = build_pilot_dataset(ANNOTATIONS, args.corpus_root)
    generated = dataset_bytes(dataset)
    if args.check:
        if OUTPUT.read_bytes() != generated:
            raise SystemExit("pilot benchmark snapshot differs from source annotations")
    else:
        OUTPUT.write_bytes(generated)
    print(f"{len(dataset.queries)} provisional questions validated")


if __name__ == "__main__":
    main()
