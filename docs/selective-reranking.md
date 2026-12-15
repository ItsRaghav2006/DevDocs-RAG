# Experimental intelligent selective reranking

Phase 4D extends AdaptiveSearcher through its optional reranking_policy.
The production APIs and the four baseline strategies keep their existing
behavior. The policy uses query categories, lexical evidence, ranking agreement,
candidate overlap and relative leading-score gaps. These are observable
heuristics. They cannot verify relevance or factual support.

An explicit reranking_policy takes precedence over the older selective_reranking
eligibility flag. Adaptive call limits and the recovery reservation still apply.

## Policy and safeguards

A strong initial retrieval can bypass scoring when it meets configured query
coverage, agreement and margin thresholds and has no detected evidence failure.
Code, ambiguous and error queries remain eligible for extra review. Other
requests use a smaller confirmation pool. Uncertain signals choose a larger
pool within the policy and adaptive-controller caps.

Candidate lengths come from the cross-encoder tokenizer over complete query
and passage pairs, including special tokens and with truncation disabled.
The diagnostics report the effective tokenizer limit and whether scoring
would potentially truncate each pair. Unknown or inconsistent diagnostics
cause bypass. The controller retains a ranked prefix that fits the pair and
aggregate token budgets. If the prefix cannot cover the requested output or
minimum pool, it keeps the original retrieval. It never slices passages or
code to fit the budget. A configured truncation-risk threshold defaults to zero.

After scoring, safeguards reject loss of original query-term, identifier or
clause coverage, newly detected conflicting values, and excessive demotion
of the original first candidate. These checks can miss semantic damage and
can retain an initially poor ranking. The leader-demotion limit is a
conservative engineering rule. Its values have not been tuned against a
benchmark. Successful proposals preserve the original candidate metadata
and use only the cross-encoder's replacement scores.

The existing recovery policy still reserves its last call when evidence
failure requires recovery. The existing inference runtime provides
backpressure and bounded model concurrency. Diagnostic tokenization and
scoring share a reranking deadline, capped by any recovery deadline.
A timed-out synchronous call can finish in the existing bounded worker pool.
No additional scoring call is scheduled for a failed proposal.

## Configuration

Use an AdaptiveConfig JSON with a reranking_policy object. Example:

~~~json
{
  "reranking_policy": {
    "schema_version": "1.0",
    "min_candidates": 5,
    "max_candidates": 20,
    "strong_coverage": 1.0,
    "strong_agreement": 0.8,
    "strong_margin": 0.15,
    "max_pair_tokens": 1024,
    "total_pair_tokens": 8192,
    "max_truncated_fraction": 0,
    "max_leader_demotion": 3,
    "latency_budget_ms": 500
  }
}
~~~

These are policy defaults. Configure latency for the deployment hardware
before an approved real-model experiment. Score margins are measured
within each ranker as the leading gap divided by the sum of absolute leading
scores. They are not probabilities and are never compared across models
as calibrated confidence.

Diagnostics cap input at 250,000 characters. Candidate caps are at most 100.
An occupied inference runtime causes bypass. Tokenizer work is measured
separately; the rerank stage also includes that planning overhead. Logical
stage-call counts charge scoring attempts. Runtime counters additionally
include tokenization and model-loading work where applicable.

## Evaluation and trace export

The offline runner uses --baseline adaptive --adaptive-policy path/to/policy.json
and --trace. With this policy enabled, the adapter requests the maximum
evaluation K instead of forcing the full historical rerank_limit output size.
Existing held-out authorization checks still apply.

Trace version 1.5 adds selective_reranking with outcome, reason, attempted
status, chosen budget, score margins, pair lengths, truncation risk and
elapsed time. Cross-encoder stages retain proposals even when a safeguard
rejects them. result.json exports reranking_usage counts for attempted,
accepted, bypassed and fallback requests. Effective policy settings remain
in provenance. These exports support future quality/cost comparisons.

Tests use synthetic candidates, tokenizer fixtures and temporary runner data.
They cover bypass, dynamic pools, token budgets, safe fallback, repeated
decisions, resource occupancy, failed scoring, deadlines and export.
No retrieval-quality gain or production speedup was measured in this phase.
