# Experimental context optimization and evidence coverage (Phase 3B)

All enhancements are opt-in. Production Search/Ask, grounding prompts, citation
validation and retrieval ranking are unchanged. No scores, gold labels or old
experiment files have been revised. This phase supplies no factual confidence,
entailment guarantee, executable verification, or automatic abstention policy.

## Context construction

`assemble_context(question, candidates, config=ContextConfig(...), parents=...,
source_texts=..., trace=...)` returns ContextResult with selected sources and a
versioned ContextSelection. Pass those selected sources to the existing
`generate_grounded_answer` and retain that exact list for response citations.
The helper assigns [S1], [S2], ... in selection order. Never map these citations
back to the original unfiltered candidate list.

Selection uses descending input relevance score with stable ties. Supply one
comparable scorer's ranking; raw sparse/dense scores are not calibrated or mixed.
Heading paths become synthetic `Section:` prefixes, tracked separately from
original source text/offsets. Parent records from Phase 3A can replace children
only when source hashes, ranges, text containment and the token budget verify.
Parent token offsets are reconstructed from the verified parent text. When a
parent is missing, invalid or too large, a child can still be selected. Selected
sources retain document/source metadata and expose any incomplete block marker.

Exact repeated text is retained once. Verified source ranges already covered by
an earlier passage are removed. Partially overlapping passages are conservatively
excluded whole, avoiding code slicing. This may lose unique evidence, so overlap
exclusions are explicitly signalled; no claim of optimal coverage is made.
Code blocks are never truncated to fit a context budget. A complete passage that
does not fit is excluded instead. Parent expansion can consume budget before
lower-ranked evidence and must be evaluated as a trade-off, not presumed better.

The configurable budget counts whitespace tokens in source text, heading prefixes
and citation markers. It excludes question/instructions and is not a model's
subword context limit. Config version 1.0 currently exposes token_budget,
expand_parents and min_lexical_coverage. Inputs are not mutated.

## Heuristic sufficiency

Signals include empty evidence, lexical query-term coverage, excluded passages,
missing/invalid parents, unverified provenance and fragmented blocks. These
are diagnostics, not probability estimates or proof that the answer is supported.
Synonyms, stopwords, misleading headings, score calibration and contradictory
passages can defeat them. `potentially_insufficient` is advisory only; it cannot
replace grounded generation or claim validation. No contradiction detector is
implemented. Gold evidence annotations are never consulted during selection.

## Traces and evaluation

Providing a trace adds context decisions and configuration under
context_selection and sets trace schema version 1.1. Decisions record expansion,
selection, rejection/fallback reasons and final selected IDs without passage
content. Default traces retain version 1.0 and omit the new field. The bounded
public diagnostics API does not enable context optimization.

The pilot evaluation runner accepts --context-token-budget N. To enable the
new evidence matcher separately, use --evidence-protocol source-token-union-v2.
Existing development/test authorization rules remain. These flags should only
be used in newly approved experiments and new output directories.
QueryResult exports selected context, token count and decisions; retrieval ranks
and old metrics are unaffected by context filtering. Parent records are derived
from the validated source corpus for evaluation, without model inference.

The v2 protocol unions actual source-token offsets across same-document,
same-hash chunks. It supports raw heading tokens emitted by the structure-aware
chunker and spans crossing multiple chunks, without projecting headings away.
Synthetic heading prefixes never count as source evidence. Whole-source hashes,
available revision fields, source ranges, token positions and excerpt hashes
are checked. Repeated wording at another location cannot satisfy an annotated
span. Unknown hashes or invalid records are excluded and counted. Unsupported
span locators or absent required annotations produce unavailable coverage.

Historical `all_required_evidence@K` remains the strict single-chunk measure.
New scores use `union_all_required_evidence@K` and, with optimized context,
`context_union_all_required_evidence`. The standalone matcher also returns
per-span token fractions and record rejection counts. These are annotation
coverage measures, not generated-answer factuality metrics. No external dataset
evidence labels are fabricated. Comparisons must name both protocol and chunking
version; the denominators can differ when source evidence is unavailable.

## Validation and limits

Tests use short source fixtures, mocked retrieval and the existing prompt/citation
functions. They cover budgets, parent corruption, code preservation, duplicate
and partial overlaps, stable relevance selection, CRLF source spans, heading
and cross-chunk evidence, wrong revisions, repeated text positions, trace round
trips, default trace compatibility and evaluation export. No new models or
production dependencies are required.
