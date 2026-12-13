"""Opt-in static answer verification. No execution, generation or semantic entailment model."""
from __future__ import annotations

import ast
import hashlib
import re
from collections import defaultdict

from src.generation.claims import citation_markers, extract_claims
from src.generation.grounded import REFUSAL, _without_fenced_code_blocks
from src.generation.verification_schemas import (
    CitationCheck,
    Claim,
    ClaimVerification,
    EvidenceCheck,
    SourceReference,
    VerificationConfig,
    VerificationReport,
)
from src.retrieval.context import ContextResult, lexical_coverage
from src.retrieval.recovery import RecoveryConfig, evidence_state, technical_identifiers


def _valid_python(text: str) -> bool:
    try:
        ast.parse(text)
    except (SyntaxError, ValueError, RecursionError):
        return False
    return True


def _name(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        prefix = _name(node.value)
        return prefix+"."+node.attr if prefix else node.attr
    return ""


def _trees(text: str) -> list[ast.Module]:
    fragments = re.findall(r"(?:`{3,}|~{3,})[^\n]*\n(.*?)(?:`{3,}|~{3,})", text, re.S)
    fragments += re.findall(r"(?<!`)`([^`\n]+)`(?!`)", text)
    fragments += re.findall(r"\b[A-Za-z_]\w*(?:\.\w+)*\([^()\n]{0,1500}\)", text)
    fragments.append(text)
    trees = []
    for fragment in dict.fromkeys(fragments):
        try:
            trees.append(ast.parse(fragment.strip()))
        except (SyntaxError, ValueError, RecursionError):
            pass
    return trees


def _facts(text: str) -> dict:
    plain = text.replace("`", "")
    parameters = re.findall(
        r"\b([A-Za-z_]\w*(?:\.\w+)*)\s+(?:accepts?|takes?|supports?|has|uses?)\s+"
        r"(?:the\s+|an?\s+)?([A-Za-z_]\w*)\s+(?:keyword\s+)?parameter\b", plain)
    calls, definitions, literals = [], defaultdict(list), set()
    for tree in _trees(text):
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                literals.add(node.value)
            if isinstance(node, ast.Call) and _name(node.func):
                count = (None if any(isinstance(a, ast.Starred) for a in node.args)
                         or any(k.arg is None for k in node.keywords)
                         else len(node.args))
                calls.append((_name(node.func),
                              tuple(k.arg for k in node.keywords if k.arg), count))
            elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                names = [a.arg for a in node.args.args+node.args.kwonlyargs]
                definitions[node.name].append({
                    "keywords": set(names), "kwargs": node.args.kwarg is not None,
                    "parameters": set(names+[a.arg for a in node.args.posonlyargs]),
                    "positional": len(node.args.posonlyargs+node.args.args),
                    "required": [a.arg for a in (node.args.posonlyargs+node.args.args)
                                 [:len(node.args.posonlyargs+node.args.args)-len(node.args.defaults)]],
                    "varargs": node.args.vararg is not None,
                })
    bindings = defaultdict(set)
    # A keyword argument value need not equal a function's default value.
    assignments = re.sub(r"\b[A-Za-z_]\w*(?:\.\w+)*\([^()\n]*\)", "", plain)
    for subject, value, unit in re.findall(
        r"\b([A-Za-z_]\w*(?:\.\w+)*)\s*(?:=|:|\bis\b|\bdefaults? to\b)\s*"
        r"(true|false|enabled|disabled|supported|unsupported|[-+]?\d+(?:\.\d+)?)\b"
        r"(?:[ \t]*(milliseconds?|ms|seconds?|s|minutes?|percent|%|kb|mb|gb)(?!\w))?",
        assignments, re.I,
    ):
        unit = {"milliseconds": "ms", "millisecond": "ms", "seconds": "s", "second": "s",
                "minutes": "minute", "percent": "%"}.get(unit.lower(), unit.lower())
        bindings[subject].add((value.lower(), unit))
    polarities = defaultdict(set)
    for subject, negation, verb, obj in re.findall(
        r"\b([A-Za-z_]\w*(?:\.\w+)*)\s+(?:does\s+)?(not\s+|never\s+)?"
        r"(supports?|accepts?|requires?|allows?|returns?)\s+([^.!?\n]+)", plain, re.I,
    ):
        key = (subject.lower(), verb.lower().removesuffix("s"),
               " ".join(re.findall(r"\w+", obj.lower())))
        polarities[key].add(bool(negation))
    return {"identifiers": technical_identifiers(text),
            "numbers": sorted(set(re.findall(r"(?<![\w])[-+]?\d+(?:\.\d+)*(?!\d)", plain))),
            "calls": list(dict.fromkeys(calls)), "definitions": definitions,
            "parameters": parameters, "bindings": bindings, "polarities": polarities,
            "string_literals": literals}


def _reference(row: dict, index: int, raw_sources: dict[str, str],
               metadata: dict[str, dict] | None) -> tuple[SourceReference, str]:
    reasons = []
    marker = f"[S{index}]"
    for field in ("chunk_id", "doc_id", "source", "text"):
        if not isinstance(row.get(field), str) or not row[field].strip():
            reasons.append("missing_or_invalid_"+field)
    if row.get("citation_marker", marker) != marker:
        reasons.append("source_marker_position_mismatch")
    text = row.get("text", "")
    prefix = row.get("context_heading_prefix", "")
    if prefix:
        heading = row.get("heading_path", [])
        if (not isinstance(prefix, str) or not isinstance(heading, list)
                or not all(isinstance(h, str) for h in heading)
                or prefix != "Section: "+" > ".join(heading)+"\n"
                or not text.startswith(prefix)):
            reasons.append("invalid_context_heading_prefix")
        else:
            text = text[len(prefix):]
    sha = row.get("source_sha256")
    if sha is not None and (not isinstance(sha, str) or not re.fullmatch(r"[0-9a-f]{64}", sha)):
        reasons.append("malformed_source_hash")
    identity_verified = False
    if metadata is not None:
        expected = metadata.get(row.get("doc_id")) if isinstance(row.get("doc_id"), str) else None
        if (not isinstance(expected, dict) or not {"source", "source_sha256"} <= expected.keys()
                or any(row.get(key) != expected[key] for key in
                       ("source", "source_sha256", "source_revision") if key in expected)):
            reasons.append("trusted_source_identity_mismatch_or_missing")
        else:
            identity_verified = True
    provenance = "invalid" if reasons else "metadata_only"
    raw = raw_sources.get(row.get("doc_id")) if isinstance(row.get("doc_id"), str) else None
    start, end = row.get("source_start_char"), row.get("source_end_char")
    if raw is not None and not reasons:
        if sha != hashlib.sha256(raw.encode()).hexdigest():
            reasons.append("source_hash_mismatch_or_missing")
        elif not (type(start) is int and type(end) is int and 0 <= start < end <= len(raw)
                  and raw[start:end] == text):
            reasons.append("source_range_or_text_mismatch")
        else:
            actual_start = raw.count("\n", 0, start)+1
            actual_end = raw.count("\n", 0, max(start, end-1))+1
            if (row.get("source_start_line", actual_start) != actual_start
                    or row.get("source_end_line", actual_end) != actual_end):
                reasons.append("source_line_mismatch")
            else:
                provenance = "verified"
    if reasons:
        provenance = "invalid"
    if provenance == "metadata_only":
        reasons.append("provenance_not_independently_verified")
    def optional(key: str) -> str | None:
        return row.get(key) if isinstance(row.get(key), str) else None
    ref = SourceReference(
        marker=marker, chunk_id=optional("chunk_id"), document_id=optional("doc_id"),
        source=optional("source"), knowledge_base_id=optional("knowledge_base_id"),
        source_revision=optional("source_revision"), source_sha256=optional("source_sha256"),
        library=optional("library"), version=optional("version"), release_id=optional("release_id"),
        start_char=start if type(start) is int else None,
        end_char=end if type(end) is int else None,
        start_line=(row.get("source_start_line")
                    if type(row.get("source_start_line")) is int else None),
        end_line=row.get("source_end_line") if type(row.get("source_end_line")) is int else None,
        provenance=provenance, identity_verified=identity_verified, reasons=reasons,
    )
    return ref, text


def _check(claim: Claim, ref: SourceReference, text: str, facts: dict) -> EvidenceCheck:
    own = _facts(claim.content)
    missing_ids = [key for key in own["identifiers"] if not re.search(
        rf"(?<![\w.]){re.escape(key)}(?!\w|\.\w)", text)]
    missing_numbers = sorted(set(own["numbers"])-set(facts["numbers"]))
    missing_literals = sorted(own["string_literals"]-facts["string_literals"])
    reasons = []
    contradicted = False
    for key, values in own["bindings"].items():
        observed = facts["bindings"].get(key, set())
        if observed and {u for _, u in observed} != {u for _, u in values}:
            reasons.append("unit_comparison_unverifiable:"+key)
        elif observed and observed != values:
            contradicted = True
            reasons.append("scoped_value_disagreement:"+key)
    for key, values in own["polarities"].items():
        observed = facts["polarities"].get(key, set())
        if observed and observed != values:
            contradicted = True
            reasons.append("scoped_polarity_disagreement:"+key[0])
    parameters = [(name, key, False) for name, key in own["parameters"]]
    parameters += [(name, key, True) for name, keys, _ in own["calls"] for key in keys]
    for name, key, keyword in parameters:
        definitions = facts["definitions"].get(name, [])
        field = "keywords" if keyword else "parameters"
        if definitions and all(key not in d[field] and not d["kwargs"] for d in definitions):
            contradicted = True
            reasons.append(f"declared_signature_rejects_keyword:{name}.{key}")
        elif not (any(key in d[field] for d in definitions)
                  or (name, key) in facts["parameters"]
                  or any(api == name and key in keys for api, keys, _ in facts["calls"])):
            reasons.append(f"parameter_not_in_cited_evidence:{name}.{key}")
    for name, keywords, count in own["calls"]:
        definitions = facts["definitions"].get(name, [])
        if (count is not None and definitions
                and all(not d["varargs"] and count > d["positional"] for d in definitions)):
            contradicted = True
            reasons.append("declared_signature_positional_arity:"+name)
        if (count is not None and definitions and all(
            any(i >= count and key not in keywords for i, key in enumerate(d["required"]))
            for d in definitions
        )):
            contradicted = True
            reasons.append("declared_signature_missing_argument:"+name)
        if not re.search(rf"(?<![\w.]){re.escape(name)}\s*\(", text):
            reasons.append("api_signature_not_in_cited_evidence:"+name)
    reasons.extend("identifier_not_in_cited_evidence:"+key for key in missing_ids)
    reasons.extend("number_not_in_cited_evidence:"+key for key in missing_numbers)
    reasons.extend("code_literal_not_in_cited_evidence:"+key for key in missing_literals)
    def normalized(value: str) -> str:
        # Preserve meaningful whitespace in quoted literals and inline examples.
        parts = re.split(r"(`+[^`\n]+`+|\"[^\"\n]*\"|'[^'\n]*')", value)
        return "".join(part.replace("`", "") if i % 2 else
                       re.sub(r"\s+", " ", part.replace("`", ""))
                       for i, part in enumerate(parts)).strip()
    exact = (claim.content.strip() in text if claim.kind == "code" else
             normalized(claim.content) in normalized(text))
    return EvidenceCheck(marker=ref.marker, exact_text_match=exact,
                         lexical_coverage=lexical_coverage(claim.content, [{"text": text}]),
                         missing_identifiers=missing_ids, missing_numbers=missing_numbers,
                         missing_literals=missing_literals,
                         reasons=reasons, potentially_contradicted=contradicted)


def verify_answer(
    answer: str, sources: list[dict] | ContextResult, *,
    source_texts: dict[str, str] | None = None, question: str | None = None,
    source_metadata: dict[str, dict] | None = None,
    config: VerificationConfig | None = None,
) -> VerificationReport:
    """Explicit invocation opts in; never edits answers or calls retrieval/generation."""
    config = config or VerificationConfig()
    claims = extract_claims(answer, config)
    context = sources if isinstance(sources, ContextResult) else None
    records = context.sources if context is not None else sources
    raw_sources = source_texts or {}
    if not isinstance(raw_sources, dict) or (source_metadata is not None
                                            and not isinstance(source_metadata, dict)):
        raise ValueError("source text and metadata registries must be dictionaries")
    if (not isinstance(records, list) or len(records) > config.max_sources
            or any(not isinstance(row, dict) or not isinstance(row.get("text"), str)
                   for row in records)):
        raise ValueError("invalid sources or source count exceeds verification budget")
    metadata_chars = sum(len(value) for row in records for key in (
        "chunk_id", "doc_id", "source", "source_revision", "knowledge_base_id",
        "source_sha256", "citation_marker", "context_heading_prefix",
    ) if isinstance(value := row.get(key), str))
    if sum(len(row["text"]) for row in records)+metadata_chars > config.max_evidence_chars:
        raise ValueError("evidence exceeds verification character budget")
    if (any(not isinstance(raw, str) for raw in raw_sources.values())
            or sum(len(raw) for raw in raw_sources.values()) > config.max_raw_source_chars):
        raise ValueError("raw sources exceed verification character budget")
    references, bodies, facts = [], [], []
    identities = defaultdict(list)
    for index, row in enumerate(records, 1):
        ref, body = _reference(row, index, raw_sources, source_metadata)
        references.append(ref)
        bodies.append(body)
        facts.append(_facts(body))
        identities[(ref.knowledge_base_id, ref.chunk_id)].append(index-1)
    for positions in identities.values():
        if len({(references[i].document_id, bodies[i]) for i in positions}) > 1:
            for i in positions:
                references[i].provenance = "invalid"
                references[i].reasons.append("conflicting_chunk_identity")
    markers = list(dict.fromkeys(citation_markers(_without_fenced_code_blocks(answer)) +
                                [m for claim in claims for m in claim.citation_markers]))
    citations = {}
    for marker in markers:
        canonical = re.fullmatch(r"\[S([1-9]\d*)\]", marker)
        index = int(canonical[1]) if canonical and len(canonical[1]) <= 6 else 0
        exists = bool(canonical and 1 <= index <= len(references))
        ref = references[index-1] if exists else None
        reasons = ([] if exists else ["citation_out_of_range" if canonical else
                                      "malformed_citation_marker"])
        citations[marker] = CitationCheck(
            marker=marker, exists=exists, valid=exists and ref.provenance != "invalid",
            reasons=reasons+(ref.reasons if ref else []), source=ref)
    results = []
    for claim in claims:
        checks = []
        for marker in claim.citation_markers:
            citation = citations[marker]
            if citation.valid:
                index = int(marker[2:-1])-1
                checks.append(_check(claim, references[index], bodies[index], facts[index]))
        reasons = []
        if not claim.citation_markers:
            status, reasons = "unsupported", ["uncited_potential_factual_or_technical_claim"]
        elif any(not citations[m].exists for m in claim.citation_markers):
            status, reasons = "unsupported", ["nonexistent_or_malformed_citation"]
        elif any(not citations[m].valid for m in claim.citation_markers):
            status, reasons = "unverifiable", ["invalid_source_provenance"]
        elif claim.parse_notes or (claim.kind == "code" and not _valid_python(claim.content)):
            status, reasons = "unverifiable", ["code_or_claim_could_not_be_fully_parsed"]
        elif any(c.potentially_contradicted for c in checks):
            status, reasons = "potentially_contradicted", ["scoped_static_evidence_disagreement"]
        elif any(reason.startswith("unit_comparison_unverifiable:")
                 for check in checks for reason in check.reasons):
            status, reasons = "unverifiable", ["unit_conversion_or_missing_unit_requires_review"]
        elif any(c.exact_text_match and not c.reasons and
                 citations[c.marker].source.provenance == "verified" for c in checks):
            status, reasons = "supported", ["literal_correspondence_with_verified_source"]
        elif any(not c.reasons and (c.lexical_coverage or 0) >= config.lexical_threshold
                 for c in checks):
            status, reasons = "partially_supported", ["heuristic_overlap_only_not_entailment"]
        else:
            status, reasons = "unsupported", ["insufficient_static_support_in_cited_evidence"]
        results.append(ClaimVerification(claim=claim, status=status,
                                        cited=bool(claim.citation_markers), reasons=reasons,
                                        evidence=checks))
    sufficiency = {}
    if question is not None:
        if not isinstance(question, str) or len(question) > config.max_answer_chars:
            raise ValueError("question exceeds verification character budget")
        safe = [{**row, "text": body} for row, body, ref in
                zip(records, bodies, references, strict=True)
                if ref.provenance != "invalid"]
        state = evidence_state(question, safe, RecoveryConfig(), weak=not safe)
        sufficiency = {key: state[key] for key in ("reasons", "lexical_coverage", "missing",
                                                  "conflicts", "incomplete")}
        sufficiency["heuristic_only"] = True
    return VerificationReport(
        answer_sha256=hashlib.sha256(answer.encode()).hexdigest(), configuration=config,
        refusal=answer.strip() == REFUSAL, claims=results, citations=list(citations.values()),
        sources=references, context_signals=dict(context.selection.signals) if context else {},
        evidence_sufficiency=sufficiency,
    )
