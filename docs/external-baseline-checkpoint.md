# Phase 1F.2: preliminary training experiment checkpoint

The subsequent approved full runs are complete; see
[the measured results](external-baseline-results.md). The text below preserves
the earlier smoke estimate and approval decision as a historical checkpoint.

Full experiments are paused at the user-defined two-hour approval gate.
No official test query or pilot held-out query was executed. No quality scores
are claimed from the smoke diagnostics.

## Protocol and implementation

`python -m src.evaluation.external_runner` loads hash-verified converted training
files through the existing external adapters. Seed 0 selects 200 SciFact and
300 StackOverflowQA training queries from sorted native IDs, without replacement.
Selections are stored in selection.json and reused for every configuration.
The complete official candidate corpora will be retained for full experiments.

One reranked baseline instance builds BM25 and FAISS once, then shares these
objects, the query embedder and cross-encoder across sequential strategies.
No production module is modified. Settings match Phase 1E: 50 retrieval candidates,
30 fused/reranked candidates, RRF k=60, batch size 32, one inference thread.
Native text and title are retained without additional chunking. Model revisions:

- BGE small en v1.5: 5c38ec7c405ec4b44b94cc5a9bb96e735b38267a
- ms-marco MiniLM L6 v2: 233902d25c440f23af6f7d6e94d2946bac0bee0a

The external scorer reports linear-gain nDCG, full-denominator MAP, Recall and
Precision at 1,3,5,10. Supplementary MRR is reciprocal rank of the first
positively judged native document at each cutoff. Production rank order is
encoded in strictly decreasing rank scores for scoring. No artificial evidence
spans or answerability labels are created. Query failures are exported separately;
metrics, when available, are explicitly conditional on successful queries.

## Smoke measurements

Each dataset used 128 seeded candidate records, one unmeasured query warmup per
strategy, and three measured training queries. The small candidate pool changes
retrieval difficulty: these are cost diagnostics, not baseline-quality results.
A warmup query also appears among measured queries; model and OS caches are
therefore not controlled cold-cache measurements.

| Dataset | Build including imports/models | Embedding stage | Estimated full run | Process peak RSS |
| --- | ---: | ---: | ---: | ---: |
| SciFact | 35.094 s | 29.863 s | 44.62 min | 1128.0 MiB |
| StackOverflowQA | 32.351 s | 27.233 s | 114.91 min | 1179.1 MiB |

| Dataset | Strategy | Warm p50 ms | Warm p95 ms |
| --- | --- | ---: | ---: |
| SciFact | BM25 | 0.34 | 0.52 |
| SciFact | Dense | 25.05 | 26.71 |
| SciFact | Hybrid | 26.46 | 32.42 |
| SciFact | Reranked | 6036.59 | 6220.45 |
| StackOverflowQA | BM25 | 2.57 | 3.07 |
| StackOverflowQA | Dense | 111.03 | 232.09 |
| StackOverflowQA | Hybrid | 101.11 | 188.79 |
| StackOverflowQA | Reranked | 5624.89 | 5767.26 |

There were zero smoke query failures. The isolated existing CPU-only image used
four allocated CPUs, 6 GiB memory limit, network disabled and a read-only shared
HF cache. The two datasets ran sequentially. Peak RSS is Linux process-lifetime
high water, not separate per-strategy peaks. Per-query CPU and stage timings,
initialization times, index sizes and hashes are in the raw reports.

Combined projection: 9571.874 seconds (159.53 minutes). The conservative formula
scales total smoke construction by corpus size and adds p95 query cost across
all four strategies. This over-scales fixed imports/model initialization and
under-models corpus-wide sparse retrieval cost. Tiny query samples, sequence
lengths and host contention introduce substantial uncertainty. Even separating
fixed initialization gives an estimate above two hours. Approval is required
before full indexing/execution; the CLI checks the combined smoke budget.

## Integrity and outputs

Original 16 downloads and all 127 historical baseline artifacts passed SHA-256
verification. Converted train files are checked against pinned provenance on
load. Both model snapshots, weight files and links were verified against
cached blob SHA-256/Git hashes. No model was downloaded or cache modified.

Ignored local output: `data/research/phase1f2/`. Each dataset smoke directory
contains selection.json, shared index artifacts, four per-strategy JSON files,
result.json, summary.csv, report.md and checksums.json. The parent records host
Git provenance, model-integrity.json and the exact smoke-execution-source.py.
Raw results are preserved. No generated payload is staged or committed.

## Checks and remaining work

Focused tests: 22 passed. Full isolated Linux regression: 204 passed, two existing
Starlette/AnyIO and FAISS/NumPy deprecation warnings. Ruff and diff checks pass.
No production KB data or application service was mounted or modified.

Pending approval: full native-corpus index construction, 500-query evaluation
across four baselines, quality/cost comparison, help/harm query analysis and
consolidated final metrics. Current diagnostics cannot establish whether hybrid
retrieval or reranking improves quality. Do not use these smoke timings as
representative full-corpus search latency.
