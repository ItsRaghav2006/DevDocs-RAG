# Failure-aware retrieval and recovery

Recovery extends the experimental adaptive controller. Set the optional
`recovery` object in an adaptive policy JSON to enable it. The production
Search and Ask API and the four baseline strategies keep their existing
behavior. Recovery invokes only the configured retrievers.

## Detection and acceptance

The controller reuses lexical coverage and the adaptive controller’s weak
evidence rules. It also checks for missing technical identifiers, duplicate
passages, gaps across explicit question clauses, and conflicting values for
an identifier. Conflict detection looks for literal value pairs such as
`api.cache = true` and `api.cache = false`. It can flag a version comparison
and will miss contradictions expressed in other forms. Redundancy compares
whitespace-normalized text. Lexical coverage and all failure signals are
heuristics for retrieval. They do not estimate factual confidence.

Recovery may try the original query on an unused retriever, look up missing
identifiers with BM25, search an uncovered clause, or strip common question
words for a keyword query. It preserves identifiers and uses only terms
from the request. Questions with inline or fenced code are not split into
clauses. A failed backend is skipped for the rest of the request. The
controller remembers each retriever and normalized query pair to prevent
repeated calls.

Each attempt tests a reciprocal rank fusion of the current and alternative
lists, then the alternative list on its own. Acceptance requires a strict
gain under the original query with no loss of previously matched query
terms, identifier coverage, clause coverage, or passage diversity. Known
conflicts remain unresolved even if a narrower result list hides a
contradictory passage. If an attempt fails those checks, the controller
preserves the previous results and scores. The unresolved signal is
available for future abstention policies.

## Budgets and trace

The same call and candidate caps apply across the adaptive request.
Candidate requests are charged even on empty or failed calls. Reranker
pairs are capped separately by `rerank_limit`. With recovery enabled,
`max_stage_calls` can be set up to seven. The recovery policy defaults to
two attempts and ten requested candidates per attempt, within the shared
limits. The controller reserves the final call for recovery if the
pre-reranking evidence already triggers failure detection.

The latency budget starts at the adaptive request and bounds waiting for
retrieval and reranking. The controller schedules no further calls or
accepts late recovery results after the deadline. Synchronous model calls
cannot be forcibly interrupted. At most four worker threads across the
process can continue until their backend returns. Calls are rejected if
all four slots are occupied. Query analysis and trace serialization add
local work outside backend waits, so this is not a hard end-to-end SLA.

Trace schema 1.3 records the original failure flags, coverage before and
after recovery, each attempt’s strategy and reformulation fingerprint,
candidate counts, elapsed time, decision reason, and stop condition.
Public API tracing keeps its previous contract. Traces for adaptive
requests with recovery disabled retain schema 1.2.

## Offline evaluation

Use the existing runner with `--baseline adaptive --adaptive-policy`
and pass `--trace` to export per-query recovery details and aggregate
attempt and unresolved counts in `result.json`. For example, a policy
file may contain:

```json
{
  "max_stage_calls": 5,
  "recovery": {
    "schema_version": "1.0",
    "max_attempts": 2,
    "per_attempt_candidates": 10,
    "latency_budget_ms": 1000
  }
}
```

The optional settings `min_clause_coverage` and `redundancy_threshold`
both default to 0.5. These are engineering defaults for future
experiments. Gold evidence and held-out queries played no role in the
policy. Existing evidence metrics still evaluate the final returned list.
