# Phase 5A: opt-in static claim verification

Phase 4F was committed locally as `5807863`. This work is on
`feature/answer-verification` and is not committed. Search, Ask, generation retries,
answer validation, retrieval policies and API response contracts are unchanged.

## Scope and interpretation

`src/generation/verification.py:verify_answer` is an explicit opt-in callable. It
does not rewrite/refuse answers, call Ollama, retrieve documents, run code or download
models. Every report states `scope=static_evidence_correspondence`,
`semantic_support_verified=false` and `code_executed=false` for its claims.

`src/generation/claims.py:extract_claims` deterministically emits sentence, list-item
and fenced-code units. Each has original answer character offsets, original text,
cleaned content, locally attached citations and a SHA-256-derived stable ID. Wrapped
prose remains together. Dotted identifiers, decimals and inline code do not create
sentence boundaries. Compound sentences are not guaranteed to be atomic claims.
Headings, separator rows, questions, a few lead-ins and the exact existing refusal
are excluded. Other prose is conservatively treated as potentially factual.

Citation markers are resolved strictly against the supplied source **list order**.
Context-selected `[S1]` must still identify source position 1; conflicting explicit
markers are rejected. A citation at the end of a sentence belongs to that sentence,
not earlier uncited sentences. A standalone citation line attaches only to the
immediately preceding claim, allowing whitespace but no intervening text. Fenced,
inline-code and escaped marker literals do not count. Invalid, fabricated, mixed-case,
numeric-only and noncanonical markers are never promoted to valid evidence.

## What is checked

Deterministic observations:

- Citation syntax/existence and exact source-position mapping.
- Required source/chunk/document metadata; conflicting chunk identities.
- Original source SHA-256, exact character range/text and supplied line bounds,
  when a trusted original document is supplied. Context heading prefixes are
  validated and removed; metadata headings cannot fabricate body evidence.
- Optional trusted metadata binds document IDs to expected source name/URL, hash
  and revision. Without this registry, `identity_verified=false`: text/range
  verification does not authenticate a URL, upstream publisher or filename.
- Literal text correspondence, technical identifier presence, numerical/code literals,
  explicit Python keyword names, positional arity and required positional arguments.
  Calls with dynamic arguments and unresolved namespaces are not assumed equivalent.

Heuristic interpretation:

- Original-query term coverage, reused from context optimization.
- Potential polarity/value conflicts tied to the same subject; conflicting cited
  sources are not hidden by one matching passage.
- Apparent keyword/arity disagreements against explicit function declarations.
  Example calls do not define the full accepted parameter set. An argument value
  differing from a default is not itself a contradiction.
- Differing or missing units remain unverifiable; unit conversion is not implemented.
- Question-level missing identifiers, conflicting settings and incomplete clauses
  reuse `recovery.evidence_state`. These are sufficiency proxies, not factual confidence.

No lexical threshold proves semantic entailment. A source can itself be wrong,
outdated, conditional or quoted. No status is a calibrated factual-confidence score.
The implementation never opens supplied source paths or executes source instructions.

## Report statuses

| Status | Meaning in this implementation |
| --- | --- |
| `supported` | Literal correspondence with verified source text/range and no detected static conflict or missing technical anchors. This is not verified factual truth or executable correctness. |
| `partially_supported` | Static anchors pass and lexical overlap meets the configured threshold; includes copied text whose provenance cannot be independently verified. Semantic support remains unknown. |
| `unsupported` | Uncited potential claim, invalid citation, missing anchors or insufficient static support in the cited passages. This does not prove the claim false. |
| `potentially_contradicted` | Scoped value/polarity or declared-signature disagreement requiring review; heuristic rather than a contradiction proof. |
| `unverifiable` | Invalid provenance, incompletely parsed code/claim, or unit ambiguity prevents assessment. |

`verification_schemas.py` defines version 1.0 strict typed claims, source/citation
checks, per-source evidence decisions and answer reports. Reports contain reference
IDs, available source locations/hashes, missing anchors and decision reasons rather
than copying full evidence documents. Duplicate aliases do not provide independent
corroboration. All conflicting cited evidence is considered before literal support.

## Programmatic use and context integration

```python
from src.generation.verification import verify_answer

report = verify_answer(
    saved_answer,
    selected_sources,  # the exact list used to number the generated answer's citations
    source_texts=trusted_original_documents,  # {doc_id: original_text}
    source_metadata=trusted_document_metadata,  # optional, described below
    question=saved_question,
)
print(report.model_dump_json(indent=2))
```

Each metadata registry entry must supply `source` and `source_sha256`, with optional
`source_revision`. These values are checked against the supplied source record.
This registry must come from the caller's trusted corpus manifest, not the answer.
`source_texts` is also a trusted caller input; integrity checks are not signatures or
an independent authenticity investigation.

Pass an existing `ContextResult` instead of `selected_sources` to use the exact
post-selection/parent-expanded citation list and copy its budget/coverage signals.
Do not pass pre-selection candidates to verify citations numbered after selection.
Sources without original hashes/character ranges, including legacy token-only
locators, cannot receive verified text/range provenance in this version. They remain
explicitly limited rather than being silently trusted. Existing chunking is unchanged.

## Offline saved-answer evaluation

`src/evaluation/answer_verification.py` extends the existing evaluation package with
a separate saved-answer evaluator. The retrieval-only runner remains unchanged;
verification results can be joined to experiment results by `query_id`. This phase
does not generate answers or run generation benchmarks.

Input is JSONL, one `SavedAnswer` per line:

```json
{"schema_version":"1.0","query_id":"synthetic-1","split":"dev","answer":"An uncited claim.","sources":[]}
```

Optional fields: `question`, `source_texts`, `source_metadata`, `expected_statuses`
(claim ID to one of the five statuses), and `label_provenance`. Expected labels
require an explicit `synthetic`, `provisional` or `human_reviewed` provenance value;
the tool does not create labels or populate human review records. This is a caller
declaration, not an automatic certification of human review.

```powershell
py -3.11 -m src.evaluation.answer_verification --input saved-dev-answers.jsonl --output data/research/claim-check-001
py -3.11 -m pytest tests/test_claim_verification.py tests/test_answer_verification_evaluation.py tests/test_generation.py -q
py -3.11 -m ruff check .
```

The output directory must be new. JSON records input SHA-256, split, configuration,
reports, label provenance and per-answer metrics; CSV contains claim decisions.
Default split is development. Synthetic tests exercise the explicit
`--split test --authorize-held-out` guard, but no real held-out questions were run.

Metrics:

- Status counts and uncited rate use extracted claim units, not estimated true facts.
- Invalid citation rate uses unique marker strings; repeats do not inflate it.
- Verified source rate measures text/range provenance, not publisher authenticity.
- Optional label accuracy is exact status agreement over explicitly labeled claims.
  Macro-F1 averages over the union of observed gold/predicted classes for those labels.
  The confusion matrix has gold rows and predicted columns. Unknown IDs/statuses fail.
- Undefined denominators yield `null`. Unlabeled runs have no accuracy/F1; descriptive
  support rates must not be advertised as factual correctness or benchmark scores.

Limits fail explicitly rather than truncating: 20,000 answer characters, 200 claims,
50 sources, 200,000 evidence/selected metadata characters, and 2,000,000 raw-source
characters by default. Configuration has bounded overrides. CLI inputs are capped at
32 MiB and 1000 records. All inputs are validated before creating output; invalid
contracts fail rather than silently dropping records.

## Limitations and verification

Static extraction can miss implicit, compound, tabular, heading and coreferential
claims. Markdown sentence segmentation is deliberately lightweight. Paraphrases,
types, runtime behavior, non-Python code, import aliases, complete overload/method
resolution and general logical entailment remain outside its guarantees. Python
AST parsing is not compilation, execution, security vetting or type checking.
Literal correspondence can quote misleading evidence; human review remains necessary.

Tests use synthetic answers/passages and manually calculated metric values. They
cover all five statuses, fabricated references, source tampering, citation ownership,
parameters/arity, negation, numerical values, unit uncertainty, code literals,
non-execution, context integration, bounded inputs and saved-answer exports.
No production API/frontend changes, model calls, downloads or index rebuilding
are part of Phase 5A.

Executed verification: 70 focused verification/generation tests passed in 0.97 s;
the final complete isolated Linux backend suite passed **389 tests in 8.44 s** with
two third-party deprecation warnings (Starlette/AnyIO and FAISS/NumPy). Current source
and tests were mounted read-only, with disposable data storage, networking disabled
and existing test tooling; no dependencies were installed. Ruff reported
`All checks passed!`; `git diff --check` and new-file whitespace checks passed.
