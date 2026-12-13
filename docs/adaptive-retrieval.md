# Experimental adaptive retrieval controller (Phase 4A)

Adaptive retrieval is opt-in and is not enabled by the production Search/Ask API.
The historical BM25, dense, hybrid and reranked baselines retain their names and
behavior. No training labels, held-out queries or model inference were used to
tune this policy. Rules are transparent engineering defaults, not learned or
validated optimal routing decisions.

## Query analysis and policy

`analyze_query` detects identifier syntax, error/exception text, code syntax,
conceptual phrasing and short/vague requests. Labels can overlap; precedence is
error, code, identifier, ambiguous, conceptual, generic. These regex rules can
misclassify natural language and code in many languages. They do not use an LLM.
The default policy starts errors/identifiers on BM25, concepts on dense retrieval,
and code/ambiguous/generic requests on hybrid. The version 1.0 AdaptiveConfig
can override every category with bm25, dense, hybrid or reranked.

Defaults: initial_limit 20, candidate_limit 50, rerank_limit 30,
max_total_candidates 100, max_stage_calls 3, min_candidates 3,
min_lexical_coverage 0.2, disagreement_threshold 0.25, rrf_k 60.
Escalation, selective reranking and failure fallback have separate Boolean flags.
Configuration is strictly validated; unknown fields/categories are rejected.

After the initial route, low candidate count, tied scores or low lexical
query-term coverage can trigger the unused retriever at candidate_limit.
Each retriever is attempted at most once. Hybrid fusion uses the existing RRF
implementation with dense-first tie ordering, independently of call order.
Selective reranking is considered for a forced reranked route, weak evidence,
code/ambiguous queries or low candidate overlap, if the call budget allows it.
Reranking submits at most rerank_limit fused candidates once. When the secondary
retriever improves the evidence proxy, unnecessary reranking can be avoided.

## Signals and fallback

Signals expose per-stage min/max/mean scores, whole-list ID Jaccard overlap,
shared-candidate rank agreement, candidate counts and lexical evidence coverage.
Coverage is query-word overlap in returned text, not semantic support or factual
confidence. Score distributions are never mixed or interpreted as probabilities.
Flat scores are a tie/ambiguity heuristic, not a calibrated relevance threshold.
Initial and final evidence flags are reported separately; the final flag uses
the returned top-k passages. Unsupported/contradictory answers can still receive
strong proxy signals. No factual sufficiency or abstention guarantee is added.

If a retrieval stage raises or returns malformed/duplicate/nonfinite records,
its results are rejected and an unused stage may be tried, within budget. No
failed stage is repeatedly retried. If every attempted retrieval stage fails,
AdaptiveRetrievalError is raised; successful empty retrieval remains empty.
Reranker failures or changes to candidate identity/text preserve the valid
pre-reranking list. A missing reranker falls back safely. Failure records expose
exception class names rather than private exception messages.

The caps limit requested candidates and model/search calls, not model wall time
or memory within an individual backend call. An external backend that violates
its requested return count is rejected and actual returned rows are counted.
Hard cancellation, memory quotas and distributed execution are outside this
controller. The offline baseline currently initializes cached models before
queries, so selective inference does not remove fixed model initialization cost.

## Tracing and evaluation

`AdaptiveSearcher(vector, bm25, reranker, config).search(query, top_k, trace=trace)`
returns the existing HybridSearchResponse shape. With no trace argument, routing
still works and no trace payload is allocated. `last_routing` provides the latest
request's explanation. Trace version 1.2 adds optional routing configuration,
labels, signals, decisions and measured wall/process CPU time, stage calls,
retrieved candidate counts and submitted reranking pairs. Candidate stages keep
raw scores/ranks, RRF contributions and cross-encoder rank changes. Durations
are measured and are not deterministic; route decisions and rankings are
repeatable for identical query, policy and backend outputs. Context optimization
can be combined without losing either trace section.

The offline runner adds --baseline adaptive and optional --adaptive-policy
path/to/policy.json. --trace records routing explanations in query outputs.
The effective policy is exported even when defaults are used. Existing corpus,
output-path and held-out authorization guards remain. Configuration examples
are specifications for future approved experiments; no new baseline experiment
or index build was performed in this phase. The fixed external experiment CLI
continues to run its original four configurations.

Tests use tiny deterministic retrievers/rerankers and temporary runner fixtures.
They cover labels, repeatability, escalation, call/candidate/rerank caps, invalid
policies, failure fallback, malformed identities, trace roundtrips, context
compatibility and offline export. These fixtures establish software behavior,
not retrieval-quality improvements or real-model latency estimates.
