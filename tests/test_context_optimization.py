"""Context budgets, citation mapping and conservative source coverage with fixtures."""
import copy
from dataclasses import asdict

import pytest

from src.generation.grounded import build_prompt, validate_answer
from src.ingestion.chunker import count_tokens
from src.ingestion.structured import StructureChunkingConfig, chunk_markdown
from src.retrieval.context import ContextConfig, assemble_context
from src.retrieval.tracing import RetrievalTrace


def records(text="# H\n\nalpha beta\n\ngamma delta\n", size=4):
    doc = chunk_markdown(text, "a.md", StructureChunkingConfig(size, 0))
    return ([{**c.to_dict(), "score": float(10-i)} for i, c in enumerate(doc.chunks)],
            [asdict(parent) for parent in doc.parents], {doc.chunks[0].doc_id: text})


def test_parent_expansion_and_citation_provenance():
    rows, parents, sources = records()
    snapshot = copy.deepcopy(rows)
    trace = RetrievalTrace()
    result = assemble_context("alpha", rows, config=ContextConfig(100), parents=parents,
                              source_texts=sources, trace=trace)
    assert len(result.sources) == 1
    assert result.sources[0]["chunk_id"] == rows[0]["parent_id"]
    assert result.sources[0]["doc_id"] == rows[0]["doc_id"]
    assert trace.schema_version == "1.1" and trace.context_selection is result.selection
    assert rows == snapshot
    prompt = build_prompt("alpha?", result.sources)
    assert "[S1]" in prompt and result.sources[0]["citation_marker"] == "[S1]"
    assert validate_answer("alpha [S1]", len(result.sources))[1]
    assert not validate_answer("alpha [S2]", len(result.sources))[1]
    rendered = "\n\n".join(f"[S{i}] {r['text']}" for i, r in enumerate(result.sources, 1))
    assert count_tokens(rendered) == result.selection.token_count <= 100


def test_budget_falls_back_to_child_and_preserves_whole_code():
    text = "# H\n\n```py\nprint('alpha')\n```\n\n"+"long text "*30
    rows, parents, sources = records(text, 6)
    result = assemble_context("alpha", rows, config=ContextConfig(8), parents=parents,
                              source_texts=sources)
    assert result.selection.token_count <= 8
    assert any("```py\nprint('alpha')\n```" in r["text"] for r in result.sources)
    assert result.selection.signals["potentially_insufficient"] is True


def test_duplicate_and_partial_overlap_removal():
    rows, _, sources = records("alpha beta gamma delta epsilon zeta\n", 4)
    # Build a real overlapping pair using the source-aware chunker.
    raw = next(iter(sources.values()))
    chunks = chunk_markdown(raw, "a.md", StructureChunkingConfig(4, 2)).chunks
    rows = [{**c.to_dict(), "score": 1} for c in chunks]
    result = assemble_context("alpha", rows+[rows[0]], config=ContextConfig(100, False),
                              source_texts=sources)
    reasons = {d.reason for d in result.selection.decisions}
    assert "duplicate_text" in reasons
    assert "partial_overlap_whole_passage_policy" in reasons
    assert result.selection.signals["overlap_excluded_passages"] > 0


def test_relevance_sort_is_stable_and_missing_evidence_is_heuristic():
    rows = [{"chunk_id": "low", "doc_id": "d", "text": "first", "score": 0},
            {"chunk_id": "high", "doc_id": "d", "text": "second", "score": 2}]
    result = assemble_context("unknown", rows, config=ContextConfig(4, False))
    assert result.sources[0]["chunk_id"] == "high"
    assert result.selection.signals["lexical_query_coverage"] == 0
    assert result.selection.signals["heuristic_only"] is True
    assert result.selection.signals["potentially_insufficient"] is True
    assert assemble_context("q", []).selection.signals["no_evidence"] is True


def test_unverified_parent_cannot_expand_and_synthetic_heading_not_source_tokens():
    rows, parents, sources = records()
    parents[-1]["source_sha256"] = "0"*64
    result = assemble_context("alpha", rows, parents=parents, source_texts=sources)
    assert result.selection.signals["invalid_parent_records"] > 0
    assert all(r["chunk_id"] != parents[-1]["parent_id"] for r in result.sources)
    assert all(r["context_heading_prefix"].startswith("Section:") for r in result.sources)


def test_default_trace_shape_and_context_roundtrip():
    trace = RetrievalTrace()
    assert "context_selection" not in trace.model_dump()
    rows, parents, sources = records()
    assemble_context("alpha", rows, parents=parents, source_texts=sources, trace=trace)
    assert RetrievalTrace.model_validate_json(trace.model_dump_json()) == trace


@pytest.mark.parametrize("budget,threshold", [(0, .2), (5, -1), (5, 2)])
def test_invalid_configuration(budget, threshold):
    with pytest.raises(ValueError):
        ContextConfig(token_budget=budget, min_lexical_coverage=threshold)
