"""Acquire or validate the pinned FastAPI research corpus."""

from __future__ import annotations

import argparse
from pathlib import Path

from src.evaluation.corpus import FASTAPI_SPEC, acquire_corpus, corpus_directory


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("data/research"))
    args = parser.parse_args()
    manifest = acquire_corpus(args.root, FASTAPI_SPEC)
    print(corpus_directory(args.root, FASTAPI_SPEC))
    print(f"documents: {len(manifest['documents'])}")
    print(f"source bytes: {sum(doc['size_bytes'] for doc in manifest['documents'])}")


if __name__ == "__main__":
    main()
