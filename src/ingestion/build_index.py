"""Offline Markdown ingestion command that writes chunk metadata as JSONL."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from src.ingestion.chunker import ChunkingConfig, chunk_document
from src.ingestion.parser import parse_markdown


def iter_markdown_files(raw_directory: Path) -> list[Path]:
    """Return corpus Markdown files in a deterministic order."""
    return sorted(
        path
        for path in raw_directory.rglob("*")
        if path.is_file() and path.suffix.lower() in {".md", ".mdx"}
    )


def ingest_directory(
    raw_directory: Path, output_path: Path, config: ChunkingConfig | None = None
) -> int:
    """Parse a raw Markdown directory and write one chunk record per JSONL line."""
    active_config = config or ChunkingConfig()
    if not raw_directory.is_dir():
        raise ValueError(f"Raw documentation directory does not exist: {raw_directory}")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    chunk_count = 0
    with output_path.open("w", encoding="utf-8") as output_file:
        for markdown_path in iter_markdown_files(raw_directory):
            source = markdown_path.relative_to(raw_directory).as_posix()
            content = markdown_path.read_text(encoding="utf-8", errors="replace")
            document = parse_markdown(content, source=source)
            for chunk in chunk_document(document, active_config):
                output_file.write(json.dumps(chunk.to_dict(), ensure_ascii=False) + "\n")
                chunk_count += 1
    return chunk_count


def main() -> None:
    """Run ingestion from the command line."""
    parser = argparse.ArgumentParser(
    description="Convert Markdown documentation into JSONL chunks."
    )
    parser.add_argument("--input-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--chunk-size", type=int, default=400)
    parser.add_argument("--chunk-overlap", type=int, default=50)
    arguments = parser.parse_args()

    config = ChunkingConfig(arguments.chunk_size, arguments.chunk_overlap)
    count = ingest_directory(arguments.input_dir, arguments.output, config)
    print(f"Wrote {count} chunks to {arguments.output}")


if __name__ == "__main__":
    main()
