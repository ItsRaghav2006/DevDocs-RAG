# Phase 4F: conservative adaptive policy refinement

Phase 4E was committed as `253414b` (`test(evaluation): compare adaptive retrieval
configurations`). This phase is uncommitted. All experimental behavior below is
opt-in; production Search/Ask defaults and baseline rankers are unchanged.

## Findings from saved Phase 4E traces

These findings were established before new model inference:

- Selective reranking did not successfully score and then reject 30 proposals.
  There were ten attempted scoring deadline fallbacks; 17 truncation-risk and one
  candidate/token-budget planning rejections; one reserved recovery call; and one
  strong-retrieval bypass. No scored proposal was accepted. The 500 ms selective
  budget was shorter than observed scoring completion times. Safeguards must not
  be relaxed merely to make this acceptance statistic nonzero.
- Recovery had one attempt on `fp030`, rejected for no original-query evidence
  improvement. That question asks about CORS configuration, which the frozen
  seven-document corpus does not answer according to its provisional annotations.
  Recovery cannot manufacture that evidence. This is not proof that recovery is
  generally ineffective; the experiment provided essentially no positive recovery
  opportunities.
- Adaptive nDCG regressions versus hybrid occurred on `fp002` (dense-only route),
  `fp029` and `fp015` (BM25-only routes). All stopped without adding the complementary
  retriever. Adequate lexical coverage did not establish adequate relevance.
- Initial adaptive retrieval used depth 20 instead of baseline depth 50. The
  evaluation adapter also requested 30 output results for plain/recovery adaptive
  policies but 10 for selective, changing coverage and safeguard decisions.
- Outer threaded deadline wrappers returned before native scoring completed.
  Recovery/selective response p95 was 1005/540 ms, but settled p95 was 3571/1830 ms.
  Lower response latency therefore concealed ongoing computation, not cancellation.

Hypotheses remain separate: stricter truncation policies and small CPU deadlines
may be unsuitable for particular workloads. No budgets, token safeguards or models
were tuned to improve scores in this phase.

## Opt-in changes

`AdaptiveConfig.refinement` enables `PolicyRefinement`:

1. Retrieve both BM25 and dense candidates at the same configured full depth and
   retain their RRF ranking as the baseline. Query labels remain diagnostic and no
   longer suppress the complementary retriever. Require enough calls/candidates
   for both initial stages; keep a surviving retriever when its peer fails.
2. Assess original-query evidence in the requested output window. Escalate only
   for concrete weak/missing-identifier/incomplete-clause proxies, not disagreement
   alone. Conflicts are not resolved by merely reranking them away.
3. Before tokenizer/scoring work, reject optional pools whose estimated cost exceeds
   their available budget. `estimated_pair_ms` defaults to 200 ms/pair. This is an
   explainable admission estimate, not a calibrated prediction or deadline guarantee.
4. Keep existing token, identity, term coverage, conflict and leader-demotion guards.
   Recovery still requires strict proxy improvement without losing existing evidence.
   Failed or unaffordable proposals retain the baseline; no forced acceptance.
5. Run owned inference synchronously in this mode, retaining aggregate semaphore
   backpressure. Do not launch an outer deadline thread or a nested inference thread.
   Check cooperative deadlines before/after operations and account for completed work.
   Reserve the recovery optional-work clock after initial hybrid retrieval, so the
   baseline is not discarded because an optional-work deadline expires.

The evaluation adapter now honors an explicit `adaptive_top_k` for **every**
adaptive variant. Without that attribute it retains its old rerank-limit default.
Historical results and indexes are unchanged; future runs record effective settings.

Example offline policy (the exact settings used in the comparison):

```json
{
  "initial_limit": 50,
  "candidate_limit": 50,
  "rerank_limit": 30,
  "max_total_candidates": 120,
  "max_stage_calls": 4,
  "recovery": {},
  "reranking_policy": {},
  "refinement": {"schema_version": "1.0", "estimated_pair_ms": 200}
}
```

Trace version 1.6 includes effective output depth, execution mode, admission reasons,
per-request inference wall/CPU deltas, active inference at return and maximum actual
call deadline overrun. Shared runtimes are deduplicated for those deltas. Process
CPU and shared-runtime snapshots can include other concurrent requests; they are
not hardware-independent model costs. Wall/CPU costs include completed rejected work.

Cooperative deadlines cannot interrupt a hung native call. They may overshoot rather
than abandon computation after responding. Strict wall-time cancellation would need
an isolated killable process, which this implementation deliberately does not add.
The old asynchronous timeout semantics remain available when refinement is disabled.

## Controlled development comparison

Frozen selection: the first ten Phase 4E seed-0 query IDs plus `fp015` (remaining
route regression) and `fp030` (unresolved evidence). This trace-informed regression
subset is not representative random sampling. Eleven questions have defined document
metrics; the unanswerable question is excluded from quality means, included in costs.

Both arms used candidate depth 50 per retriever, output depth 10 chunks, RRF 60,
two inference threads, batch sizes 32, query cache disabled, one inference slot,
the same pinned cached models and unchanged 109-chunk saved index. Metrics deduplicate
documents within the common first-ten-chunk window, as in Phase 4E.

Final-code verification, one warm measured pass:

| Configuration | Recall@10 | MRR@10 | nDCG@10 | Response p50/p95 ms | Settled p95 ms | Total process CPU s | Model CPU ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Hybrid RRF | 1.000 | .818 | .856 | 31.9 / 49.1 | 49.2 | .694 | 650.0 |
| Refined adaptive | 1.000 | .818 | .856 | 34.8 / 66.9 | 67.0 | .871 | 605.4 |

Model inference wall totals were 367.9 and 334.3 ms. Lifetime peak process RSS was
585.7 and 605.4 MiB in the shared process; allocator retention prevents interpreting
these as independent policy memory requirements. Docker had a 4 CPU quota / 4 GiB
limit; other host services remained running, and their contention was not controlled.

All 12 top-ten chunk lists were identical: zero per-query quality improvements or
regressions relative to hybrid. Ten queries bypassed optional reranking because the
baseline evidence proxy was met; two were skipped by cost admission. No scoring
proposals were launched or accepted. Four recovery calls across `fp025` and `fp030`
were rejected for no proxy improvement; both retained explicit unresolved signals.
No deadline fallbacks occurred and inference active at response completion was zero
for every measured query. No quality or speed benefit over hybrid is demonstrated:
diagnostics/recovery added CPU and latency while preserving its rankings.

Three small runs consumed **26.31 seconds** including model initialization, below
the 10-minute cap. Preliminary artifacts are retained in `data/research/phase4f/`
and `data/research/phase4f-final/`. After accounting and returned-window edge-case
corrections, the identical frozen selection/policy was verified against the final
source in `data/research/phase4f-verified/`; that run took 9.66 seconds.
The table uses only the last run, not pooled/cherry-picked measurements.

All three directories are Git-ignored and contain raw incremental JSONL, traces, per-query
CSV, index/model identities, exact execution script, source patch/hashes, selection,
environment, checksums and timings. `scripts/compare_refined_policy.py` runs only
development IDs and refuses an existing measured output. No model downloads or
external index builds were performed; containers had networking disabled and mounted
the research inputs/cache read-only. Production KB storage was never mounted.

## Validation and limitations

- 73 focused tests passed, including completed-overrun accounting, same-thread
  inference, capacity release, matched depths, meaningful recovery, preserved
  truncation/identity/demotion guards and component failure fallback.
- Full isolated Linux backend regression: **342 passed, 2 third-party deprecation
  warnings in 7.04 s**. No host security policies were bypassed. Existing installed
  pure-Python test tooling was mounted read-only and Linux image dependencies took
  precedence; no dependencies were installed. No production KB/index storage or model
  cache was mounted for tests.
- Ruff and `git diff --check` passed. A Windows focused run that included FAISS adapter
  tests encountered the existing Application Control DLL block; Linux regression
  covered those tests successfully.
- Historical Phase 4E and Phase 1E artifacts, benchmark and reused index hashes were
  reverified unchanged. No held-out retrieval was executed or annotations changed.

The benchmark remains provisional and AI-assisted, with a tiny corpus and one-pass
measurements. No accepted reranking or recovery benefit was measured on this subset.
Use hybrid as the current quality/cost reference. Further acceptance or performance
claims require separately approved positive-opportunity tests and broader experiments;
they must not be obtained by loosening evidence safeguards.
