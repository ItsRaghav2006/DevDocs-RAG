"""Fetch only the official FastAPI Markdown documentation with Git sparse checkout."""

from __future__ import annotations

import argparse
import subprocess
from pathlib import Path

FASTAPI_REPOSITORY = "https://github.com/fastapi/fastapi.git"
FASTAPI_DOCS_PATH = "docs/en/docs"


def acquire_fastapi_docs(destination: Path) -> None:
    """Download FastAPI's English documentation without cloning unrelated repository files."""
    if destination.exists():
        raise ValueError(f"Destination already exists: {destination}")

    destination.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "git",
            "clone",
            "--depth",
            "1",
            "--filter=blob:none",
            "--sparse",
            FASTAPI_REPOSITORY,
            str(destination),
        ],
        check=True,
    )
    subprocess.run(
        ["git", "-C", str(destination), "sparse-checkout", "set", FASTAPI_DOCS_PATH],
        check=True,
    )


def main() -> None:
    """Acquire the source corpus from the command line."""
    parser = argparse.ArgumentParser(description="Acquire the official FastAPI documentation.")
    parser.add_argument(
        "--destination",
        type=Path,
        default=Path("data/raw/fastapi"),
        help="Directory for the sparse FastAPI checkout.",
    )
    arguments = parser.parse_args()
    acquire_fastapi_docs(arguments.destination)
    print(f"Downloaded {FASTAPI_REPOSITORY} ({FASTAPI_DOCS_PATH}) to {arguments.destination}")


if __name__ == "__main__":
    main()
