"""Synthetic claim/evidence fixtures; no models, HTTP calls, files or code execution."""
import hashlib

import pytest

from src.generation.claims import extract_claims
from src.generation.grounded import REFUSAL, validate_answer
from src.generation.verification import verify_answer
from src.generation.verification_schemas import VerificationConfig, VerificationReport
from src.retrieval.context import ContextConfig, assemble_context


def source(text, doc="doc", **updates):
    return {"chunk_id": doc+"-chunk", "doc_id": doc, "source": doc+".md", "text": text,
            "source_sha256": hashlib.sha256(text.encode()).hexdigest(),
            "source_start_char": 0, "source_end_char": len(text), **updates}


def check(answer, text, **kwargs):
    return verify_answer(answer, [source(text)], source_texts={"doc": text}, **kwargs)


def test_verified_literal_with_exact_answer_offsets_and_stable_ids():
    answer, body = "FastAPI validates request bodies. [S1]", "FastAPI validates request bodies."
    report = check(answer, body)
    item = report.claims[0]
    assert item.status == "supported" and not item.semantic_support_verified
    assert report.sources[0].provenance == "verified"
    assert not report.sources[0].identity_verified
    assert answer[item.claim.start_char:item.claim.end_char] == item.claim.text
    assert extract_claims(answer) == extract_claims(answer)
    assert VerificationReport.model_validate_json(report.model_dump_json()) == report


def test_citations_are_local_not_inherited_from_another_sentence():
    answer = "FastAPI validates bodies. It returns JSON. [S1]"
    report = check(answer, "FastAPI validates bodies. It returns JSON.")
    assert [c.status for c in report.claims] == ["unsupported", "supported"]
    assert report.claims[0].reasons == ["uncited_potential_factual_or_technical_claim"]
    # Existing behavior is intentionally unchanged; verification adds optional diagnostics.
    assert validate_answer(answer, 1) == (answer, True)


def test_multisource_mapping_preserves_positions_and_each_evidence_reference():
    first, second = "FastAPI validates bodies.", "Requests use JSON."
    report = verify_answer(second+" [S2] [S1]", [source(first, "a"), source(second, "b")],
                           source_texts={"a": first, "b": second})
    assert report.claims[0].status == "supported"
    assert [r.source.document_id for r in report.citations] == ["b", "a"]
    assert [e.marker for e in report.claims[0].evidence] == ["[S2]", "[S1]"]


@pytest.mark.parametrize("marker", ["[S0]", "[S99]", "[s1]", "[S01]", "[1]", "[S-1]",
                                    "[S"+"9"*5000+"]"])
def test_fabricated_or_malformed_citations_never_validate(marker):
    report = check("FastAPI validates bodies. "+marker, "FastAPI validates bodies.")
    assert report.claims[0].status == "unsupported"
    assert not report.citations[0].valid and not report.citations[0].exists


def test_mixed_invalid_and_valid_citations_cannot_hide_invalid_reference():
    report = check("FastAPI validates bodies. [S1] [S7]", "FastAPI validates bodies.")
    assert report.claims[0].status == "unsupported"
    assert [c.valid for c in report.citations] == [True, False]


@pytest.mark.parametrize("updates", [
    {"source_sha256": "0"*64}, {"source_start_char": 1},
    {"source_end_line": 999}, {"citation_marker": "[S2]"}, {"doc_id": []},
])
def test_invalid_provenance_is_explicit(updates):
    text = "FastAPI validates bodies."
    report = verify_answer(text+" [S1]", [source(text, **updates)], source_texts={"doc": text})
    assert report.sources[0].provenance == "invalid"
    assert report.claims[0].status == "unverifiable"


def test_source_identity_can_be_bound_to_a_trusted_manifest_without_reading_paths():
    text = "FastAPI validates bodies."
    row = source(text)
    manifest = {"doc": {"source": "doc.md", "source_sha256": row["source_sha256"]}}
    report = verify_answer(text+" [S1]", [row], source_texts={"doc": text},
                           source_metadata=manifest)
    assert report.sources[0].identity_verified
    row["source"] = "../../invented-secret.md"
    report = verify_answer(text+" [S1]", [row], source_texts={"doc": text},
                           source_metadata=manifest)
    assert report.claims[0].status == "unverifiable"


def test_metadata_alone_never_gets_verified_provenance_or_supported_status():
    text = "FastAPI validates bodies."
    report = verify_answer(text+" [S1]", [source(text)])
    assert report.sources[0].provenance == "metadata_only"
    assert report.claims[0].status == "partially_supported"


def test_conflicting_chunk_identity_and_position_are_rejected():
    a, b = source("First fact.", "a"), source("Second fact.", "b", chunk_id="a-chunk")
    report = verify_answer("First fact. [S1]", [a, b])
    assert all(s.provenance == "invalid" for s in report.sources)
    assert report.claims[0].status == "unverifiable"


def test_paraphrase_overlap_is_only_heuristic_support():
    report = check("Validation checks the request body input. [S1]",
                   "Request body validation checks input.")
    assert report.claims[0].status == "partially_supported"
    assert not report.claims[0].semantic_support_verified
    assert report.claims[0].evidence[0].lexical_coverage == 1


def test_unsupported_identifier_and_number_are_not_approved_by_overlap():
    report = check("Use `InventedAPI` with a limit of 999. [S1]", "Use Query with a limit of 10.")
    item = report.claims[0]
    assert item.status == "unsupported"
    assert item.evidence[0].missing_identifiers == ["InventedAPI"]
    assert item.evidence[0].missing_numbers == ["999"]


@pytest.mark.parametrize("answer,evidence,reason", [
    ("timeout is 30. [S1]", "timeout is 10.", "scoped_value_disagreement:timeout"),
    ("api.cache is enabled. [S1]", "api.cache is disabled.",
     "scoped_value_disagreement:api.cache"),
    ("FastAPI supports asynchronous handlers. [S1]",
     "FastAPI does not support asynchronous handlers.", "scoped_polarity_disagreement:fastapi"),
])
def test_scoped_potential_contradictions(answer, evidence, reason):
    item = check(answer, evidence).claims[0]
    assert item.status == "potentially_contradicted"
    assert reason in item.evidence[0].reasons


def test_different_or_missing_units_do_not_create_false_numeric_contradictions():
    item = check("timeout is 1 seconds. [S1]", "timeout is 1000 ms.").claims[0]
    assert item.status == "unverifiable" and not item.evidence[0].potentially_contradicted
    item = check("timeout is 30 seconds. [S1]", "timeout is 10 seconds.").claims[0]
    assert item.status == "potentially_contradicted"


def test_conflicting_cited_sources_cannot_be_hidden_by_exact_support_elsewhere():
    good, bad = "timeout is 10.", "timeout is 30."
    report = verify_answer("timeout is 10. [S1] [S2]", [source(good, "a"), source(bad, "b")],
                           source_texts={"a": good, "b": bad})
    assert report.claims[0].status == "potentially_contradicted"


def test_incorrect_parameters_and_positional_arity_against_explicit_signature():
    evidence = "```python\ndef Query(limit=10):\n    pass\n```"
    for code, reason in [("Query(bogus=True)", "declared_signature_rejects_keyword:Query.bogus"),
                         ("Query(1, 2)", "declared_signature_positional_arity:Query")]:
        item = check(f"```python\n{code}\n```\n[S1]", evidence).claims[0]
        assert item.status == "potentially_contradicted"
        assert reason in item.evidence[0].reasons
    item = check("Query accepts bogus parameter. [S1]", evidence).claims[0]
    assert item.status == "potentially_contradicted"


def test_examples_do_not_define_complete_signatures_or_forbid_different_argument_values():
    item = check("```python\nQuery(other=True)\n```\n[S1]", "`Query(limit=10)`").claims[0]
    assert item.status == "unsupported"
    assert not item.evidence[0].potentially_contradicted
    item = check("```python\nQuery(limit=20)\n```\n[S1]",
                 "```python\ndef Query(limit=10): pass\n```").claims[0]
    assert not item.evidence[0].potentially_contradicted


def test_quoted_literal_whitespace_cannot_be_normalized_into_exact_support():
    item = check('Use `Query(alias="two spaces")`. [S1]',
                 'Use `Query(alias="two  spaces")`.').claims[0]
    assert not item.evidence[0].exact_text_match
    assert item.status == "unsupported"
    assert item.evidence[0].missing_literals == ["two spaces"]


def test_code_markers_are_literals_and_code_is_never_executed(monkeypatch):
    import os
    monkeypatch.setattr(os, "system", lambda *_: pytest.fail("code executed"))
    body = 'import os\nos.system("not executed [S999]")'
    answer = "```python\n"+body+"\n```\n[S1]"
    report = check(answer, "```python\n"+body+"\n```")
    assert report.claims[0].status == "supported"
    assert not report.claims[0].code_executed
    assert [c.marker for c in report.citations] == ["[S1]"]
    report = check('The string `[S1]` is a literal.', body)
    assert not report.citations and not report.claims[0].cited
    report = check(r"An escaped reference \[S1] is a literal.", body)
    assert not report.citations and not report.claims[0].cited


def test_malformed_code_cannot_be_approved_from_a_valid_subexpression():
    item = check("```python\nQuery()\n???\n```\n[S1]", "Query()\n???").claims[0]
    assert item.status == "unverifiable"


def test_lists_decimal_values_and_dotted_identifiers_have_stable_sentence_boundaries():
    answer = "# Guide\n- Set `api.timeout` to 1.5. [S1]\n- Call `Query()`. [S2]\n"
    claims = extract_claims(answer)
    assert len(claims) == 2
    assert [c.citation_markers for c in claims] == [["[S1]"], ["[S2]"]]
    assert all(answer[c.start_char:c.end_char] == c.text for c in claims)


def test_wrapped_prose_and_standalone_citation_ownership():
    answer = "FastAPI validates\nrequest bodies. [S1]"
    report = check(answer, "FastAPI validates request bodies.")
    assert len(report.claims) == 1 and report.claims[0].status == "supported"
    answer = "FastAPI validates bodies.\nWhat else?\n[S1]"
    report = check(answer, "FastAPI validates bodies.")
    assert report.claims[0].status == "unsupported" and not report.claims[0].cited
    claims = extract_claims("First fact.[S1] Second fact.[S2]")
    assert [c.citation_markers for c in claims] == [["[S1]"], ["[S2]"]]


def test_identifier_prefix_and_ambiguous_namespaces_are_not_assumed_equivalent():
    item = check("Use `Query` for filtering. [S1]", "Use Queryx for filtering.").claims[0]
    assert item.status == "unsupported"
    item = check("```python\nother.Query(bogus=True)\n```\n[S1]",
                 "```python\ndef Query(limit=10): pass\n```").claims[0]
    assert item.status == "unsupported" and not item.evidence[0].potentially_contradicted


def test_required_arguments_and_positional_only_parameters():
    evidence = "```python\ndef Query(value, /): pass\n```"
    item = check("```python\nQuery()\n```\n[S1]", evidence).claims[0]
    assert item.status == "potentially_contradicted"
    assert "declared_signature_missing_argument:Query" in item.evidence[0].reasons
    item = check("Query accepts value parameter. [S1]", evidence).claims[0]
    assert not item.evidence[0].potentially_contradicted


def test_context_heading_and_sufficiency_integration_preserves_citation_mapping():
    raw = "FastAPI validates bodies."
    row = source(raw, heading_path=["Requests"], score=1)
    context = assemble_context("Explain FastAPI", [row], source_texts={"doc": raw},
                               config=ContextConfig(expand_parents=False))
    report = verify_answer(raw+" [S1]", context, source_texts={"doc": raw},
                           question="Explain api.missing")
    assert report.claims[0].status == "supported"
    assert report.context_signals == context.selection.signals
    assert report.evidence_sufficiency["heuristic_only"]
    assert "api.missing" in report.evidence_sufficiency["missing"]
    assert context.sources[0]["citation_marker"] == "[S1]"
    tampered = {**context.sources[0], "context_heading_prefix": "Fabricated fact.\n"}
    assert verify_answer(raw+" [S1]", [tampered]).sources[0].provenance == "invalid"


@pytest.mark.parametrize("answer", ["", REFUSAL, "# Summary\nHow does this work?"])
def test_empty_refusal_and_questions_have_no_invented_claims(answer):
    assert verify_answer(answer, []).claims == []


def test_resource_budgets_fail_explicitly_instead_of_silently_truncating():
    with pytest.raises(ValueError, match="character budget"):
        verify_answer("long answer", [], config=VerificationConfig(max_answer_chars=2))
    with pytest.raises(ValueError, match="claim count"):
        extract_claims("First fact. Second fact.", VerificationConfig(max_claims=1))
    with pytest.raises(ValueError, match="evidence exceeds"):
        verify_answer("fact", [source("large body")],
                      config=VerificationConfig(max_evidence_chars=2))
    with pytest.raises(ValueError, match="source count"):
        verify_answer("fact", [source("a"), source("b")],
                      config=VerificationConfig(max_sources=1))
