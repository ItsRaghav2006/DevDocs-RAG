"""Production-compatible chunks with exact source-token provenance for offline research."""

from __future__ import annotations

import hashlib
import json
import re
from collections import defaultdict
from dataclasses import replace
from pathlib import Path

from src.evaluation.corpus import CorpusSpec, corpus_directory, source_span, validate_corpus
from src.evaluation.schemas import BenchmarkDataset
from src.ingestion.chunker import ChunkingConfig, chunk_document
from src.ingestion.parser import parse_markdown
from src.ingestion.structured import StructureChunkingConfig, chunk_markdown


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical_bytes(value: object) -> bytes:
    return (json.dumps(value, sort_keys=True, ensure_ascii=False, indent=2) + "\n").encode()


def load_inputs(
    root: Path, spec: CorpusSpec, benchmark: Path
) -> tuple[dict, BenchmarkDataset]:
    manifest = validate_corpus(root, spec)
    dataset = BenchmarkDataset.model_validate_json(benchmark.read_bytes())
    if dataset.source_revision != spec.revision or dataset.documentation_version != spec.version:
        raise ValueError("benchmark and corpus versions differ")
    documents = {item["document_id"]: item for item in manifest["documents"]}
    source_root = corpus_directory(root, spec) / "source"
    for query in dataset.queries:
        if query.source_revision != spec.revision or query.documentation_version != spec.version:
            raise ValueError(f"query version differs: {query.query_id}")
        if {item.document_id for item in query.relevance_judgments} != set(documents):
            raise ValueError(f"incomplete corpus judgments: {query.query_id}")
        for span in query.evidence_spans:
            if span.start_line is None or span.end_line is None:
                raise ValueError("runner requires source-line evidence")
            source = (source_root / documents[span.document_id]["source_path"]).read_bytes()
            locator = source_span(source, span.document_id, span.start_line, span.end_line)
            if locator["span_id"] != span.span_id or locator["sha256"] != span.source_sha256:
                raise ValueError(f"invalid evidence: {span.span_id}")
    return manifest, dataset


def research_chunks(root: Path, spec: CorpusSpec, config: ChunkingConfig) -> list[dict]:
    """Map unchanged production chunks back to token offsets in original UTF-8 text."""
    manifest = validate_corpus(root, spec)
    base = corpus_directory(root, spec) / "source"
    records = []
    for entry in manifest["documents"]:
        raw = (base / entry["source_path"]).read_bytes()
        text = raw.decode("utf-8")
        if isinstance(config, StructureChunkingConfig):
            records.extend(chunk.to_dict() for chunk in chunk_markdown(
                text, entry["source_path"], config, doc_id=entry["document_id"]
            ).chunks)
            continue
        document = replace(
            parse_markdown(text, entry["source_path"]), doc_id=entry["document_id"]
        )
        sections: dict[tuple[str, ...], list[tuple[str, int, int]]] = defaultdict(list)
        cursor = 0
        for block in document.blocks:
            start = text.find(block.text, cursor)
            if start < 0:
                raise ValueError("parser block cannot be located in source")
            sections[block.heading_path].extend(
                (match.group(), start + match.start(), start + match.end())
                for match in re.finditer(r"\S+", block.text)
            )
            cursor = start + len(block.text)
        positions: dict[tuple[str, ...], int] = defaultdict(int)
        for chunk in chunk_document(document, config):
            heading = tuple(chunk.heading_path)
            tokens = sections[heading]
            wanted = chunk.text.split()
            found = next(
                (
                    offset for offset in range(positions[heading], len(tokens) - len(wanted) + 1)
                    if [item[0] for item in tokens[offset:offset + len(wanted)]] == wanted
                ),
                None,
            )
            if found is None:
                raise ValueError("chunk tokens cannot be aligned to parsed source")
            positions[heading] = found + 1
            offsets = [[a, b] for _, a, b in tokens[found:found + len(wanted)]]
            records.append({
                **chunk.to_dict(), "source_token_offsets": offsets,
                "source_sha256": entry["sha256"],
            })
    if not records:
        raise ValueError("corpus produced no chunks")
    return records


def evidence_for_chunk(record: dict, query, source: str) -> list[str]:
    """Conservatively match complete raw-source spans inside an individual chunk."""
    offsets = {tuple(pair) for pair in record["source_token_offsets"]}
    lines = source.splitlines(keepends=True)
    matches = []
    for span in query.evidence_spans:
        if span.document_id != record["doc_id"]:
            continue
        start = sum(len(line) for line in lines[:span.start_line - 1])
        selected = "".join(lines[span.start_line - 1:span.end_line])
        required = {
            (start + item.start(), start + item.end()) for item in re.finditer(r"\S+", selected)
        }
        if required and required <= offsets:
            matches.append(span.span_id)
    return matches
