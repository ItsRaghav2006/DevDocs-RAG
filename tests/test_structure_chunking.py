"""Deterministic structure preservation and exact source mapping, with no models."""
import json
import re

import pytest

from src.ingestion.build_index import ingest_directory
from src.ingestion.chunker import ChunkingConfig, chunk_document
from src.ingestion.parser import parse_markdown
from src.ingestion.structured import StructureChunkingConfig, chunk_markdown, chunking_contract


@pytest.mark.parametrize("text", ["", "   ", "# Title\n", "Title\n=====\nText\n",
    "# One\n\n## Two\nparagraph words\n\n- a\n- b\n\n| x | y |\n| - | - |\n| 1 | 2 |\n",
    "# Repeated\r\n\r\n? unicode words\r\n\r\n# Repeated\r\ntext\r\n",
    "# Title\n\n```python\nx = 1\n# not a heading\n```\n",
    "~~~js\nconst x = 1;\n", "    indented code\n    second line\n",
    "# Main\n"+"long words "*100])
def test_determinism_budget_and_source_mapping(text):
    config = StructureChunkingConfig(12, 3)
    first = chunk_markdown(text, "doc.md", config)
    assert first == chunk_markdown(text, "doc.md", config)
    parents = {p.parent_id: p for p in first.parents}
    assert len({c.chunk_id for c in first.chunks}) == len(first.chunks)
    observed = set()
    for chunk in first.chunks:
        assert 0 < chunk.token_count <= config.chunk_size
        assert chunk.text == text[chunk.source_start_char:chunk.source_end_char]
        assert chunk.chunk_id in parents[chunk.parent_id].child_chunk_ids
        assert chunk.source_start_line == text[:chunk.source_start_char].count("\n")+1
        assert chunk.source_end_line == text[:chunk.source_end_char-1].count("\n")+1
        for start, end in chunk.source_token_offsets:
            assert text[start:end].strip()
            observed.add((start, end))
    assert {(m.start(), m.end()) for m in re.finditer(r"\S+", text)} <= observed
    for parent in first.parents:
        assert parent.text == text[parent.source_start_char:parent.source_end_char]
        assert parent.parent_section_id is None or parent.parent_section_id in parents


def test_nested_paths_and_atomic_blocks():
    text = "# API\n\n## Usage\n\nparagraph\n\n```py\nprint('x')\n```\n\n- one\n- two\n"
    result = chunk_markdown(text, "api.md", StructureChunkingConfig(8, 1))
    assert any(c.heading_path == ["API", "Usage"] for c in result.chunks)
    assert any("```py\nprint('x')\n```" in c.text for c in result.chunks)
    assert any("- one\n- two" in c.text for c in result.chunks)
    assert not any(c.split_reason for c in result.chunks)


def test_whole_table_preserved_and_oversized_code_marked():
    table = "| a | b |\n| - | - |\n| 1 | 2 |\n"
    result = chunk_markdown(table, "t.md", StructureChunkingConfig(30, 0))
    assert result.chunks[0].text == table
    code = "```py\n"+"    x = 1\n"*30+"```\n"
    chunks = chunk_markdown(code, "c.md", StructureChunkingConfig(8, 0)).chunks
    assert len(chunks) > 1
    assert all(c.split_reason == "oversized_code" for c in chunks)
    assert all("\n" in c.text for c in chunks)
    assert "".join(c.text for c in chunks) == code


def test_overlap_budget_and_configuration_ids():
    text = "alpha beta\n\ngamma delta\n\nepsilon zeta\n"
    overlap = chunk_markdown(text, "a.md", StructureChunkingConfig(4, 2)).chunks
    assert overlap[0].text.endswith("gamma delta\n")
    assert overlap[1].text.startswith("gamma delta")
    other = chunk_markdown(text, "a.md", StructureChunkingConfig(4, 0)).chunks
    assert overlap[0].chunk_id != other[0].chunk_id
    with pytest.raises(ValueError):
        StructureChunkingConfig(4, 4)


def test_legacy_ingestion_is_unchanged_and_parents_are_separate(tmp_path):
    raw = tmp_path / "raw"
    raw.mkdir()
    text = "# Heading\n\nplain body text\n"
    (raw / "a.md").write_text(text)
    fixed = tmp_path / "fixed.jsonl"
    ingest_directory(raw, fixed)
    expected = [c.to_dict() for c in chunk_document(parse_markdown(text, "a.md"), ChunkingConfig())]
    assert [json.loads(line) for line in fixed.read_text().splitlines()] == expected
    structured = tmp_path / "structure.jsonl"
    ingest_directory(raw, structured, StructureChunkingConfig())
    records = [json.loads(line) for line in structured.read_text().splitlines()]
    assert chunking_contract(records) == StructureChunkingConfig().to_dict()
    assert structured.with_suffix(".parents.jsonl").is_file()
    with pytest.raises(ValueError, match="mixed"):
        chunking_contract(records + expected)


def test_crlf_file_ingestion_maps_original_source(tmp_path):
    import hashlib

    raw = tmp_path / "raw"
    raw.mkdir()
    source = b"# H\r\n\r\nbody text\r\n"
    (raw / "a.md").write_bytes(source)
    output = tmp_path / "chunks.jsonl"
    ingest_directory(raw, output, StructureChunkingConfig())
    records = [json.loads(line) for line in output.read_text().splitlines()]
    assert records[0]["source_sha256"] == hashlib.sha256(source).hexdigest()
    text = source.decode()
    for record in records:
        assert record["text"] == text[record["source_start_char"]:record["source_end_char"]]


def test_front_matter_and_bom_do_not_create_false_sections():
    text = "---\ntitle: example\n---\n# Real\nbody\n"
    result = chunk_markdown(text, "f.md")
    assert any(c.block_kinds == ["front_matter"] for c in result.chunks)
    assert result.parents[-1].heading_path == ["Real"]
    assert chunk_markdown("\ufeff# Real\nbody\n", "bom.md").parents[-1].heading_path == ["Real"]


@pytest.mark.parametrize("size", [1, 2, 3, 7, 16])
def test_tiny_budgets_preserve_all_source_tokens(size):
    text = "# Root\n\n```py\n    value = one + two\n"+"word "*30+"\n```\n\n| a | b |\n"
    result = chunk_markdown(text, "tiny.md", StructureChunkingConfig(size, size-1))
    required = {(m.start(), m.end()) for m in re.finditer(r"\S+", text)}
    actual = {tuple(pair) for chunk in result.chunks for pair in chunk.source_token_offsets}
    assert required <= actual
    assert all(0 < chunk.token_count <= size for chunk in result.chunks)


def test_heading_hash_in_language_name_is_not_a_closing_marker():
    result = chunk_markdown("# C#\n\n## Usage ###\nbody\n", "csharp.md")
    assert result.parents[-1].heading_path == ["C#", "Usage"]
