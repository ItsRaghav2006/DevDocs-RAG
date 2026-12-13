"""Offline Markdown ingestion command that writes chunk metadata as JSONL."""

from __future__ import annotations

import argparse
import json
from contextlib import ExitStack
from dataclasses import asdict
from pathlib import Path

from src.ingestion.chunker import ChunkingConfig, chunk_document
from src.ingestion.parser import parse_markdown
from src.ingestion.structured import StructureChunkingConfig, chunk_markdown


def iter_markdown_files(raw_directory: Path) -> list[Path]:
    """Return corpus Markdown files in a deterministic order."""
    return sorted(
        path
        for path in raw_directory.rglob("*")
        if path.is_file() and path.suffix.lower() in {".md", ".mdx"}
    )


def ingest_directory(
    raw_directory: Path, output_path: Path, config: ChunkingConfig | None = None,
    parents_output: Path | None = None,
) -> int:
    """Parse a raw Markdown directory and write one chunk record per JSONL line."""
    active_config = config or ChunkingConfig()
    if not raw_directory.is_dir():
        raise ValueError(f"Raw documentation directory does not exist: {raw_directory}")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(active_config, StructureChunkingConfig):
        parents_output = parents_output or output_path.with_suffix(".parents.jsonl")
        if parents_output.resolve() == output_path.resolve():
            raise ValueError("parent output must differ from chunk output")
        parents_output.parent.mkdir(parents=True, exist_ok=True)
    chunk_count = 0
    with ExitStack() as stack:
        output_file = stack.enter_context(output_path.open("w", encoding="utf-8"))
        parent_file = (stack.enter_context(parents_output.open("w", encoding="utf-8"))
                       if isinstance(active_config, StructureChunkingConfig) else None)
        for markdown_path in iter_markdown_files(raw_directory):
            source = markdown_path.relative_to(raw_directory).as_posix()
            if isinstance(active_config, StructureChunkingConfig):
                with markdown_path.open(encoding="utf-8", newline="") as stream:
                    content = stream.read()
            else:
                content = markdown_path.read_text(encoding="utf-8", errors="replace")
            if isinstance(active_config, StructureChunkingConfig):
                structured = chunk_markdown(content, source, active_config)
                chunks = structured.chunks
                for parent in structured.parents:
                    parent_file.write(json.dumps({**asdict(parent), "source": source},
                                                 ensure_ascii=False) + "\n")
            else:
                chunks = chunk_document(parse_markdown(content, source=source), active_config)
            for chunk in chunks:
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
    parser.add_argument("--strategy", choices=("fixed", "structure"), default="fixed")
    parser.add_argument("--parents-output", type=Path)
    arguments = parser.parse_args()

    config_type = StructureChunkingConfig if arguments.strategy == "structure" else ChunkingConfig
    config = config_type(arguments.chunk_size, arguments.chunk_overlap)
    count = ingest_directory(
        arguments.input_dir, arguments.output, config, arguments.parents_output
    )
    print(f"Wrote {count} chunks to {arguments.output}")


if __name__ == "__main__":
    main()
