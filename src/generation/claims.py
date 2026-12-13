"""Deterministic Markdown claim units with exact answer offsets and local citations."""
from __future__ import annotations

import hashlib
import re

from src.generation.grounded import REFUSAL
from src.generation.verification_schemas import Claim, VerificationConfig

_MARKER = re.compile(r"(?<!\\)\[(?:[Ss][^\]\[\n]*|\d+)\]")
_INLINE = re.compile(r"(`+)([^`\n]+)\1")


def citation_markers(text: str) -> list[str]:
    """Inline-code literals, like fenced-code literals, are not source references."""
    visible = _INLINE.sub(lambda m: " "*len(m.group()), text)
    return list(dict.fromkeys(_MARKER.findall(visible)))


def strip_markers(text: str) -> str:
    # Preserve marker-looking code literals.
    spans = [(m.start(), m.end()) for m in _INLINE.finditer(text)]
    return _MARKER.sub(lambda m: m.group() if any(a <= m.start() < b for a, b in spans)
                       else "", text).strip()


def extract_claims(answer: str, config: VerificationConfig | None = None) -> list[Claim]:
    """Sentence/list/code units, not a claim of exhaustive semantic atomization."""
    config = config or VerificationConfig()
    if not isinstance(answer, str) or len(answer) > config.max_answer_chars:
        raise ValueError("answer must be text within the verification character budget")
    if answer.strip() == REFUSAL:
        return []
    claims: list[Claim] = []

    def add(start: int, end: int, kind="prose", content=None, markers=None, notes=None):
        while start < end and answer[start].isspace():
            start += 1
        while end > start and answer[end-1].isspace():
            end -= 1
        raw = answer[start:end]
        cleaned = strip_markers(raw) if content is None else content.strip()
        cleaned = re.sub(r"^(?:[-*+] |\d+[.)] )", "", cleaned).strip()
        if not cleaned or (kind == "prose" and (
            cleaned.endswith("?") or cleaned.lower() in {
                "thanks.", "here is an example:", "example:", "here is the answer:",
            }
        )):
            return
        claims.append(Claim(
            claim_id="cl-"+hashlib.sha256(f"{start}:{end}:{raw}".encode()).hexdigest()[:20],
            kind=kind, text=raw, content=cleaned, start_char=start, end_char=end,
            citation_markers=citation_markers(raw) if markers is None else markers,
            parse_notes=notes or [],
        ))
        if len(claims) > config.max_claims:
            raise ValueError("claim count exceeds verification budget")

    lines = answer.splitlines(keepends=True)
    offsets, position = [], 0
    for line in lines:
        offsets.append(position)
        position += len(line)
    i = 0
    while i < len(lines):
        line, start = lines[i], offsets[i]
        opening = re.match(r"^[ \t]{0,3}(`{3,}|~{3,})", line)
        if opening:
            fence = opening.group(1)
            j = i+1
            closing = None
            while j < len(lines):
                closing = re.match(rf"^[ \t]{{0,3}}{re.escape(fence[0])}{{{len(fence)},}}"
                                   r"[ \t]*(.*?)[\r\n]*$", lines[j])
                if closing:
                    break
                j += 1
            end = offsets[j]+len(lines[j]) if closing else len(answer)
            markers = citation_markers(closing.group(1)) if closing else []
            add(start, end, "code", "".join(lines[i+1:j]), markers,
                [] if closing else ["unclosed_code_fence"])
            i = j+1
            continue
        if not line.strip() or re.match(r"^\s*#{1,6}\s|^\s*\|?\s*:?-{3,}", line):
            i += 1
            continue
        if citation_markers(line) and not strip_markers(line):
            if claims and not answer[claims[-1].end_char:start].strip():
                previous = claims[-1]
                previous.citation_markers = list(dict.fromkeys(
                    previous.citation_markers+citation_markers(line)))
                previous.end_char = start+len(line.rstrip())
                previous.text = answer[previous.start_char:previous.end_char]
                previous.claim_id = "cl-"+hashlib.sha256(
                    f"{previous.start_char}:{previous.end_char}:{previous.text}".encode()
                ).hexdigest()[:20]
            i += 1
            continue
        j = i+1
        is_list = bool(re.match(r"^\s*(?:[-*+] |\d+[.)] )", line))
        while j < len(lines) and lines[j].strip():
            following = lines[j]
            if (re.match(r"^\s*(?:#{1,6}\s|`{3,}|~{3,}|[-*+] |\d+[.)] |\|)", following)
                    or (citation_markers(following) and not strip_markers(following))
                    or (is_list and not following.startswith(("  ", "\t")))
                    or line.lstrip().startswith("|")):
                break
            j += 1
        line = answer[start:offsets[j] if j < len(lines) else len(answer)]
        # Sentence boundaries are masked inside inline code, URLs and dotted tokens.
        masked = _INLINE.sub(lambda m: " "*len(m.group()), line)
        masked = re.sub(r"https?://\S+|\b\w+(?:\.\w+)+", lambda m: " "*len(m.group()), masked)
        cursor = 0
        for match in re.finditer(r"[.!?;](?=\s|\[|$)", masked):
            if match.start() < cursor:
                continue
            end = match.end()
            tail = re.match(r"(?:[ \t]*\[(?:[Ss][^\]\[\n]*|\d+)\])+", line[end:])
            if tail:
                end += tail.end()
            add(start+cursor, start+end)
            cursor = end
        add(start+cursor, start+len(line))
        i = j
    return claims
