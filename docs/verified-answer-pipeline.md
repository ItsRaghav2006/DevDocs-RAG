# Phase 5: bounded correction and abstention

Phase 5A commit: `4cba46c`. The additional pipeline is explicitly experimental and
opt-in. Existing `/ask`, KB-scoped `/ask`, `/search`, prompts and their defaults are
unchanged. No semantic entailment model, executable code verifier or new dependency
was introduced. Static correspondence remains distinct from factual correctness.

## Architecture

`src/generation/verified_qa.py:run_verified_qa` accepts a retrieval callback and an
existing Ollama-compatible generation callback. It assembles bounded context using
`assemble_context`, checks evidence sufficiency, generates, invokes Phase 5A claim
verification, optionally corrects and reverifies, then chooses full/partial/abstain.
The exact selected source ordering is retained throughout correction and filtering.

Correction prompts identify failed claims and checks, include available source
markers/evidence, and require preservation of already supported statements. All
drafts and passages are explicitly treated as untrusted data. No document text is
executed or promoted to system instructions. Model compliance is not assumed:
every candidate is independently checked. In v1.1.0 the prompt asks for the cited
source's exact wording when a question contains a false premise. A refusal can be
reconsidered within the configured correction and time budgets when independently
verified passages are available. Repeated refusals, unsupported revisions and
unverified sources still lead to abstention. Correction does not establish
semantic relevance or factual truth. A candidate with any remaining unverified
claim, invalid citation, or lost supported statement is rejected. Duplicate answer
hashes prevent loops. Failure/non-improvement stops correction immediately; the
configured attempt limit is an upper bound, not a promise to consume that many calls.

Supported units can be retained as a partial answer only after the filtered answer
passes verification again. Original unsupported units remain in `unresolved_claims`.
Full answers require all extracted claims to pass static support checks, including
verified source text/range. Missing/conflicting evidence, failure or unmet support
requirements produce explicit abstention. Question relevance and completeness are
not proved by these checks. A full decision is not a semantic correctness certificate.

Stage failures are distinguished by `retrieval_failure`, `verification_failure`,
`generation_failure` or per-attempt `correction_failure` reason prefixes. Operational
errors expose exception classes rather than private exception messages. Context
sufficiency flags remain heuristic. Missing provenance is never synthesized merely
to make a claim pass. Model refusal and unsupported answers do not become evidence.

## Policy and API

`DecisionPolicy`: `max_corrections=1` (0â€“2), `timeout_seconds=120` (up to 300),
`context_tokens=1200` (64â€“8000), `allow_partial=true`. Provider calls share one absolute
request deadline, rather than granting each retry a new timeout. Callbacks must
accept `deadline=`; the existing `OllamaProvider.generate` does. Synchronous callbacks
that ignore deadlines cannot be forcibly interrupted; over-budget responses are
discarded. No background inference threads or parallel model calls are launched here.

```powershell
curl.exe -X POST http://127.0.0.1:8000/ask/verified -H "Content-Type: application/json" -d '{"question":"How are request bodies validated?","kb_id":"fastapi","top_k":5,"policy":{"max_corrections":1,"timeout_seconds":120,"allow_partial":true}}'
```

This new endpoint uses existing KB registry locks and the existing hybrid searcher.
Its typed response includes `decision`, `answer`, `reasons`, `unresolved_claims`,
initial/final verification, per-attempt correction reports, effective policy,
selected sources and resource metrics. Operational pipeline failures are represented
as structured abstention responses (HTTP 200); request validation and unknown KB
errors retain appropriate HTTP errors. Existing endpoints are unaffected.

**Legacy source handling (updated for Phase 6):** the API now calls
`resolve_legacy` using the selected KB's original uploads. It resolves only intact,
unambiguous originals whose stored upload hash and retrieved text correspondence
can be checked. It never uses a retrieved passage as its own authenticated original.
Sources that cannot be independently resolved remain metadata-only and cause
conservative abstention under strict checks. In particular, the built-in corpus
need not have uploaded-original records and is not silently migrated or rebuilt.
The programmatic pipeline still accepts independently supplied `source_texts`.
Versioned snapshots and explicit intact-upload migration provide a separate,
opt-in source path; see [version-aware RAG](version-aware-rag.md).

## Evaluation and resources

`src/evaluation/verified_answers.py` exports typed answers/reports as JSON and
decision/support/citation/coverage/resource columns as CSV to a new directory.
`decision_metrics` computes false acceptance among explicitly labeled unanswerable
examples and false abstention among labeled answerable examples. Undefined
denominators are null. These are fixture decision statistics, not factual accuracy.

Reports track retrieval/context/generation/verification wall time, per-correction
wall/process CPU time, total process CPU, model-call counts and prompt/output
characters. Character counts are not token counts. Ollama server CPU is unavailable
and explicitly null. `answer_coverage_proxy` measures retained supported claim units
relative to extracted units; it is not recall of all facts needed to answer a query.
Partial results preserve the original denominator and initial verification report.

## Executed verification

- Full backend regression in isolated offline Linux: **401 passed, 2 third-party
  deprecation warnings in 9.19 seconds**. Existing API compatibility tests passed.
  No production KB/index/cache storage was mounted and no dependencies installed.
- New deterministic tests cover correction success/failure, duplicate loops,
  fabricated citations, wrong signatures, counterfactual/prompt-injection evidence,
  missing evidence, operational failures, supported-claim preservation, partial
  answers, API validation, exports and labeled decision metrics.
- Two explicitly labeled fixtures (one answerable, one unanswerable) produced false
  acceptance 0/1 and false abstention 0/1. Reversed predictions produce 1/1 for both
  in the metric sanity test. This tiny synthetic result establishes implementation
  behavior only; it is not an estimate of real-world semantic verification accuracy.
- Live smoke: existing cached `qwen2.5:3b`, synthetic retrieval fixture and trusted
  original snapshot; question asks for a release token. Answer:
  `[S1] The release token is copper-compass.` Static decision `full`, one model call,
  zero corrections, 13,745.23 ms total / 13,738.37 ms generation, 46.875 ms client
  process CPU. Server CPU was not measured. Raw result:
  `data/research/phase5-smoke-64c9366a/result.json` (Git-ignored).
  The real-model experiment stayed below ten minutes. Live correction and live
  document-injection resistance were not measured; those tests use deterministic
  provider fixtures, not an adversarial robustness guarantee.
- Ruff and Git whitespace checks passed. Windows API test execution encountered
  the known FAISS Application Control block; the same test passed under Linux.

## Remaining limits

Literal source correspondence may repeat a wrong or malicious source statement.
Extraction can miss implicit/compound claims, and lexical/technical heuristics can
misclassify paraphrases or complex signatures. Supported-claim preservation is exact
content preservation, not semantic equivalence. Conflicts may be heuristic false
positives; strict checks may abstain on correct paraphrases. No held-out evaluation,
large benchmark, models, index builds, data migration or frontend integration was
performed. This completes the experimental correction/abstention components, with
legacy-source availability limits preserved and later snapshot integration documented above.
