"""Raw-token union v2 must not infer missing heading or wrong-revision evidence."""
import hashlib
from types import SimpleNamespace

import pytest

from src.evaluation.evidence import match_evidence_union
from src.evaluation.research_index import evidence_for_chunk
from src.ingestion.structured import StructureChunkingConfig, chunk_markdown
from src.retrieval.context import assemble_context


def fixture():
    text = "# H\r\nalpha beta\r\n"
    chunks = chunk_markdown(text, "a.md", StructureChunkingConfig(2, 0)).chunks
    rows = [{**c.to_dict(), "score": 1} for c in chunks]
    span = SimpleNamespace(span_id="e", document_id=rows[0]["doc_id"], start_line=1, end_line=2,
                           required=True, source_sha256=hashlib.sha256(text.encode()).hexdigest())
    query = SimpleNamespace(evidence_spans=[span], source_revision="r1")
    return rows, query, {rows[0]["doc_id"]: text}


def test_heading_and_multi_chunk_union_without_changing_v1():
    rows, query, sources = fixture()
    raw = next(iter(sources.values()))
    assert all(evidence_for_chunk(row, query, raw) == [] for row in rows)
    assert match_evidence_union(rows[:1], query, sources).spans[0].token_coverage == .5
    assert match_evidence_union(rows, query, sources).all_required_covered is True
    assert match_evidence_union(rows+rows, query, sources).all_required_covered is True


def test_wrong_revision_and_fabricated_offsets_rejected():
    rows, query, sources = fixture()
    wrong = [{**row, "source_revision": "r2"} for row in rows]
    assert match_evidence_union(wrong, query, sources).rejected_records == len(rows)
    bad = [{**rows[0], "source_sha256": "0"*64}]
    assert match_evidence_union(bad, query, sources).all_required_covered is False
    bad = [{**rows[0], "text": "fabricated"}]
    assert match_evidence_union(bad, query, sources).rejected_records == 1
    query.evidence_spans[0].source_sha256 = "0"*64
    with pytest.raises(ValueError, match="span source hash"):
        match_evidence_union(rows, query, sources)


def test_context_heading_prefix_is_not_fabricated_source_evidence():
    rows, query, sources = fixture()
    context = assemble_context("alpha", rows, source_texts=sources)
    assert match_evidence_union(context.sources, query, sources).all_required_covered is True
    assert match_evidence_union([], SimpleNamespace(evidence_spans=[]), sources
                                ).all_required_covered is None


def test_repeated_text_at_wrong_location_cannot_cover_evidence():
    text = "repeat words\n\nrepeat words\n"
    rows = [c.to_dict() for c in chunk_markdown(
        text, "r.md", StructureChunkingConfig(2, 0)).chunks]
    span = SimpleNamespace(span_id="last", document_id=rows[0]["doc_id"], start_line=3,
                           end_line=3, required=True,
                           source_sha256=hashlib.sha256(b"repeat words\n").hexdigest())
    query = SimpleNamespace(evidence_spans=[span], source_revision="r1")
    assert match_evidence_union(rows[:1], query, {rows[0]["doc_id"]: text}
                                ).all_required_covered is False
    assert match_evidence_union(rows, query, {rows[0]["doc_id"]: text}
                                ).all_required_covered is True
    forged = {**rows[0], "source_token_offsets": rows[-1]["source_token_offsets"]}
    assert match_evidence_union([forged], query, {rows[0]["doc_id"]: text}
                                ).rejected_records == 1
