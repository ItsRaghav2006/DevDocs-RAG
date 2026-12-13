# Phase 4E: controlled development-set comparison

Preliminary measurements on the provisional, AI-assisted FastAPI pilot v0.2.1.
These are development-set observations, not held-out or official benchmark scores.

## Protocol and provenance

- Phase 4D commit: `3f755fe76de4161e7deb5f0589d7af9210d153c3`.
- Frozen corpus: seven FastAPI documents; reused 109-chunk Phase 1E FAISS index.
  No document embeddings or external indexes were rebuilt. A small in-memory BM25
  index was constructed once per process from the same saved chunk metadata.
- All 30 development questions, seed 0 ordering; two-question smoke test first.
  Selection was frozen before full measurement. No held-out requests were executed.
- All seven configurations used two inference threads, batch sizes 32, query
  embedding cache disabled, one inference slot and the same pinned cached models.
- Models: `BAAI/bge-small-en-v1.5` revision
  `5c38ec7c405ec4b44b94cc5a9bb96e735b38267a`; cross-encoder
  `cross-encoder/ms-marco-MiniLM-L-6-v2` revision
  `233902d25c440f23af6f7d6e94d2946bac0bee0a`.
- Disposable Linux CPU containers, network disabled, 4 CPU quota / 4 GiB memory
  limit. Saved research indexes and shared model cache were mounted read-only.
  Other host containers remained running; host contention was not controlled.
- Baselines: candidate limit 50, rerank pool 30, RRF constant 60. Adaptive,
  recovery and selective policies used their committed defaults without tuning.
  Exact configurations are saved in each run's `provenance.json`.
- Configurations ran sequentially in the table order, sharing warm models. One
  unmeasured warmup per configuration; one measured pass, not repeated trials.
  Smoke plus full execution took **256.84 seconds**, within the 20-minute cap.
  Smoke took 20.51 s; full execution 236.33 s, including 4.70 s initialization.

Quality is computed from the first ten returned **chunks**, then deduplicated to
documents using the existing document metrics at K=10. There are 29 eligible
answerable questions; the one unanswerable question has undefined quality metrics
and is excluded from means, while all 30 contribute to latency and usage.
This output window is intentionally common across configurations. It differs from
historical runs that could supply more chunks before document deduplication, so
these scores must not be compared directly with historical scores.
Only the three requested document-quality metrics are analyzed. Required-evidence
coverage was not matched in this harness; incidental `all_required_evidence@10`
fields emitted by the generic metric helper are not valid evidence measurements.

The existing adapter requests 30 results for adaptive and recovery, but 10 for the
new selective policy. Although all quality windows contain at most ten chunks,
internal top-K-dependent coverage/safeguards therefore differ. Cost differences
cannot be attributed exclusively to the selective mechanism.

## Measured quality and resource use

| Configuration | Recall@10 | MRR@10 | nDCG@10 | p50 ms | p95 ms | Process CPU s | Observed peak RSS MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| BM25 | .993 | .862 | .894 | .8 | 1.1 | .03 | 484.5 |
| Dense | .946 | .937 | .936 | 19.0 | 29.2 | 1.01 | 617.7 |
| Hybrid RRF | .993 | .931 | .944 | 21.4 | 27.8 | 1.06 | 652.3 |
| Standard reranked hybrid | .969 | .948 | .951 | 3763.2 | 5448.4 | 231.57 | 1325.1 |
| Adaptive | .970 | .914 | .924 | 43.9 | 4157.0 | 81.64 | 1365.3 |
| Adaptive + recovery | .970 | .914 | .924 | 34.8 | 1005.4 | 63.66 | 1522.6 |
| Adaptive + recovery + selective | .970 | .914 | .924 | 38.3 | 540.4 | 29.32 | 1312.7 |

CPU time covers all measured queries, including model work finishing after a
response deadline. One-core CPU utilization was approximately 100%, 168%, 165%,
202%, 202%, 202% and 200%, respectively; 200% means approximately two busy cores.
RSS was sampled every 10 ms in a shared process and includes retained allocations
from earlier configurations. These are observed peaks, not isolated per-policy
memory requirements, and short allocation spikes can be missed.

Synchronous inference cannot be cancelled on response timeout. The harness waited
for active inference to settle before the next query and included this work in
CPU/resource measurements. Settled p95 was **3571.4 ms** for recovery and
**1830.2 ms** for selective, versus their 1005.4/540.4 ms response p95. Reporting
response deadlines alone would overstate actual resource savings.

## Measured policy usage

| Configuration | Rerank attempts / 30 | Mean submitted pairs | Pair reduction versus standard | Accepted recovery / attempts | Queries with fallback decisions |
| --- | ---: | ---: | ---: | ---: | ---: |
| Standard reranked hybrid | 30 | 30.0 | 0% | 0 / 0 | 0 |
| Adaptive | 11 | 10.1 | 66.2% | 0 / 0 | 0 |
| Adaptive + recovery | 10 | 9.1 | 69.6% | 0 / 1 | 10 (33.3%) |
| Adaptive + recovery + selective | 10 | 5.7 | 81.1% | 0 / 1 | 28 (93.3%) |

BM25, dense and hybrid do not invoke the cross-encoder. Pair reduction measures
submitted scoring pairs, including timed-out attempts; it is not a candidate
recall metric. Recovery acceptance is a heuristic outcome, not ground-truth success.

Verified trace findings:

- Both recovery variants tried one identifier-focused BM25 recovery on `fp030`;
  it was rejected for no evidence improvement. The technical-identifier signal
  remained unresolved. Recovery success was 0/1 for each variant.
- Recovery-only had ten deadline fallbacks. Selective had ten deadline fallbacks,
  17 truncation-risk fallbacks and one candidate/token-budget fallback. The
  selective outcome field labels the latter planning rejections as bypasses:
  20 bypasses, ten attempted fallbacks, **zero accepted rerankings**. The broader
  routing fallback count includes those planning safeguards.
- A tokenizer warning reported a 528-token pair against a 512-token limit during
  selective diagnostics. No request crashed; the configured truncation safeguard
  rejected risky pools. This is a diagnostic warning, not evidence of model failure.

## Per-query changes

The raw per-query CSV includes Recall, MRR and nDCG before/after/delta. nDCG changes:

- Dense versus BM25: five improvements, five regressions, 19 unchanged.
- Hybrid versus dense: five improvements, three regressions, 21 unchanged.
- Standard reranking versus hybrid: `fp014` improved +.369; `fp002`, `fp029`,
  `fp026` regressed -.063, -.066, -.034; 25 unchanged.
- Adaptive versus hybrid: zero improvements; `fp002`, `fp029`, `fp015` regressed
  -.326, -.019, -.226; 26 unchanged.
- Recovery versus adaptive, and selective versus recovery: all 29 eligible
  document-level quality scores unchanged. This does not imply identical chunks.

Measured conclusion: hybrid gave the strongest recall/latency balance here.
Standard reranking gained .007 mean nDCG but reduced recall by .024 and cost much
more CPU. Adaptive variants did not improve quality over hybrid. Selective reduced
submitted pairs and CPU versus standard reranking, but accepted no reranked output;
its lower response latency is substantially associated with safeguard/deadline
fallbacks. These measurements do not establish a retrieval-quality benefit.

Hypotheses for future approved work: the committed 500 ms selective and 1000 ms
recovery budgets may be too small for this CPU/model/pool combination; large
chunks may make zero-truncation safeguards overly conservative. This experiment
did not adjust budgets, chunking or policies to test those hypotheses.

## Artifacts and reproduction

Local, Git-ignored root: `data/research/phase4e/`:

- `selection.json`, `budget.json`, `host-git.json`: selection and preflight provenance.
- `smoke/`, `full/`: incremental JSONL results, completed JSON reports, stage traces,
  latency/CPU/RSS observations, model/index identities and original checksums.
- `comparison.md`, `comparison.json`, `per-query-changes.csv`: derived comparisons.
- `execution-source.py`: exact measured runner; its hash must match run provenance.
- `verification.json`, `final-artifacts.sha256.json`: final integrity verification.

The preflight Git snapshot predates the runner's last preparation edits. Each run's
separate `script_sha256` identifies the actual executed runner; the archived source
is authoritative for reproduction. The working script subsequently had only a
redundant final blank line removed, recorded separately in `verification.json`.
Historical artifacts were not overwritten.

To regenerate comparisons without inference:

```powershell
py -3.11 -m scripts.summarize_development_retrieval
```

`scripts/compare_development_retrieval.py --help` describes the measured runner.
New runs require fresh output directories, a budget file and a frozen selection;
the existing directories deliberately cannot be overwritten. Repetition on larger
development corpora and matched internal result depths would be needed before any
general recommendation or production-default change.

Verification: 31 focused metric/selective-policy tests passed in 0.93 s; Ruff
reported `All checks passed!`; `git diff --check` passed. All 127 historical
artifact checksums, reused index hashes and benchmark hash were verified unchanged.
All 46 final local artifact checksums passed. No Phase 4E commit was created.
