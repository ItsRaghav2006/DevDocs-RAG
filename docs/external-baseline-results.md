# Phase 1F.2 preliminary external retrieval baselines

The tables below are **training-subset measurements**, not official benchmark
scores. SciFact uses 200 of 809 judged training queries; StackOverflowQA uses
300 of 13,951. Both retain their full candidate corpora. Query IDs are selected
once with seed 0 and preserved in the ignored raw output. No official test
split or custom pilot held-out split was executed.

The pinned offline CPU models were BAAI/bge-small-en-v1.5 at
`5c38ec7c405ec4b44b94cc5a9bb96e735b38267a` and
cross-encoder/ms-marco-MiniLM-L-6-v2 at
`233902d25c440f23af6f7d6e94d2946bac0bee0a`. BM25, dense, hybrid RRF,
and reranked hybrid use the existing retrieval components. They share one BM25
index, one FAISS index, model instances, 50 retrieval candidates, 30 fused or
reranked candidates, RRF k=60, batch size 32 and one inference thread. The
four configurations ran sequentially within each dataset, then the datasets
ran sequentially. No parameter was tuned after viewing results.

# Preliminary external training-subset retrieval results

These are fixed training subsets, not official benchmark scores.
SciFact uses 200 queries; StackOverflowQA uses 300. No test split was run.

## scifact

Index build: 1411.0 s; CPU: 1411.9 s; artifacts: 25.3 MiB; peak process RSS: 1219.3 MiB.

| Strategy | P@1/3/5/10 | Recall@1/3/5/10 | MAP@1/3/5/10 | nDCG@1/3/5/10 | MRR@1/3/5/10 | p50/p95 ms | CPU s | Failures |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: |
| bm25 | 0.520/0.248/0.172/0.094 | 0.492/0.662/0.757/0.813 | 0.492/0.580/0.605/0.616 | 0.520/0.608/0.649/0.669 | 0.520/0.601/0.624/0.630 | 26.5/54.6 | 5.8 | 0 |
| dense | 0.625/0.292/0.190/0.104 | 0.583/0.771/0.813/0.877 | 0.583/0.678/0.694/0.705 | 0.625/0.712/0.730/0.753 | 0.625/0.709/0.715/0.721 | 42.1/63.1 | 8.9 | 0 |
| hybrid | 0.605/0.283/0.183/0.102 | 0.562/0.745/0.797/0.878 | 0.562/0.657/0.671/0.684 | 0.605/0.690/0.710/0.738 | 0.605/0.687/0.697/0.706 | 63.1/99.6 | 13.3 | 0 |
| reranked | 0.600/0.280/0.183/0.104 | 0.571/0.752/0.797/0.896 | 0.571/0.660/0.674/0.689 | 0.600/0.691/0.711/0.744 | 0.600/0.682/0.692/0.703 | 6791.7/7432.0 | 1375.4 | 0 |

Reranking versus hybrid nDCG@10: 35 helped, 39 harmed, 126 unchanged.
Largest gains: 187 (+1.000), 506 (+1.000), 895 (+1.000), 1111 (+0.699), 483 (+0.569)
Largest losses: 654 (-1.000), 799 (-0.569), 1148 (-0.500), 1209 (-0.500), 1312 (-0.500)

## stackoverflow

Index build: 4236.4 s; CPU: 4239.2 s; artifacts: 88.3 MiB; peak process RSS: 2133.6 MiB.

| Strategy | P@1/3/5/10 | Recall@1/3/5/10 | MAP@1/3/5/10 | nDCG@1/3/5/10 | MRR@1/3/5/10 | p50/p95 ms | CPU s | Failures |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: |
| bm25 | 0.580/0.206/0.130/0.070 | 0.580/0.617/0.650/0.700 | 0.580/0.597/0.604/0.611 | 0.580/0.602/0.616/0.632 | 0.580/0.597/0.604/0.611 | 816.7/2912.9 | 320.5 | 0 |
| dense | 0.690/0.267/0.165/0.086 | 0.690/0.800/0.827/0.863 | 0.690/0.739/0.745/0.750 | 0.690/0.755/0.766/0.777 | 0.690/0.739/0.745/0.750 | 180.7/366.9 | 60.0 | 0 |
| hybrid | 0.637/0.241/0.154/0.085 | 0.637/0.723/0.770/0.853 | 0.637/0.676/0.686/0.697 | 0.637/0.688/0.707/0.734 | 0.637/0.676/0.686/0.697 | 1007.0/3285.3 | 378.6 | 0 |
| reranked | 0.380/0.182/0.125/0.073 | 0.380/0.547/0.623/0.730 | 0.380/0.451/0.468/0.483 | 0.380/0.476/0.507/0.542 | 0.380/0.451/0.468/0.483 | 6516.4/8583.8 | 2049.5 | 0 |

Reranking versus hybrid nDCG@10: 28 helped, 131 harmed, 141 unchanged.
Largest gains: q7754 (+1.000), q4403 (+0.613), q6099 (+0.613), q9491 (+0.613), q746 (+0.569)
Largest losses: q10316 (-1.000), q10568 (-1.000), q10914 (-1.000), q11085 (-1.000), q11726 (-1.000)

MRR is the reciprocal rank of the first positively judged native unit within each cutoff. Results are conditional on complete query coverage.
Stage timings, per-query rankings, environment, model revisions, Git provenance and hashes remain in the raw JSON artifacts.

## Interpretation

Dense retrieval is the best tested configuration on both datasets at nDCG@10:
0.753 for SciFact and 0.777 for StackOverflowQA. Against BM25, its gains are
0.084 and 0.145 respectively. Hybrid RRF is below dense on both, despite
slightly higher SciFact Recall@10 (0.878 versus 0.877). More work is needed to
separate candidate-pool effects from fusion behavior; these observations alone
do not justify changing production weights or models.

SciFact reranking moves nDCG@10 from 0.738 to 0.744 and Recall@10 from 0.878
to 0.896 versus hybrid. Among the 200 queries, it helps 35, harms 39, and
leaves 126 unchanged at nDCG@10. For example, query 187's relevant document
16855829 moves into first position, while query 654's relevant document
57574395 falls out of the top ten. Its median reranking stage alone is
6722 ms; the full reranked p50 is 6792 ms versus 63 ms for hybrid.

StackOverflowQA reranking reduces nDCG@10 from 0.734 to 0.542 and Recall@10
from 0.853 to 0.730. It helps 28, harms 131, and leaves 141 unchanged. Query
q7754's relevant answer d7754 reaches first position, but q10316's d10316
falls out of the top ten from first position. Median reranking stage is
5476 ms; full reranked p50 is 6516 ms versus 1007 ms for hybrid. The pinned
MS MARCO cross-encoder may transfer poorly to this task; that is a hypothesis,
not a verified causal explanation. Source length/truncation, answer style and
candidate composition also require inspection. These data do not support
claiming that reranking generally improves developer retrieval.

BM25 grows expensive with the larger StackOverflowQA candidate corpus:
median stage 816 ms versus 26 ms on SciFact. Dense stage medians are 181 ms
and 42 ms. Hybrid inherits both costs. RRF itself is about 0.1 ms median.
The native corpus and query content differ across datasets, so cross-dataset
quality values are descriptive rather than a controlled domain comparison.

## Build, resources and reproducibility

SciFact construction took 1410.98 s (embedding stage 1403.17 s), used
1411.91 s process CPU, persisted 26,502,279 artifact bytes and reached
1219.3 MiB process peak RSS. StackOverflowQA construction took 4236.42 s
(embedding stage 4220.28 s), used 4239.24 s process CPU, persisted
92,611,582 bytes and reached 2133.6 MiB peak RSS. These peaks include the
whole process and cannot be assigned to one configuration. Docker enforced
four available CPUs and a 6 GiB memory cap; one inference thread was set.
The wall time includes shared index construction once per dataset. Model load
and individual stage timings are recorded in the raw result.json files.
Warm-query p50/p95 values include retrieval work and exclude index build.
The OS disk cache was not controlled, so these are not strictly cold-cache
measurements. The small 128-record smoke diagnostics and one strategy warmup
preceded the full runs in separate processes.

Raw output and SHA-256 checksums are preserved under
`data/research/phase1f2/{scifact,stackoverflow}-full/`. Each contains the
selection, shared FAISS index and metadata, per-query ranked results, stage
wall/CPU timings, query failures, aggregate metrics, environment, resolved
model revisions, source hashes, host Git metadata, CSV, Markdown and a
checksum manifest. The comparison is regenerated with
`py -3.11 -m scripts.summarize_external_baselines`; it validates each raw
checksum and the expected query count before writing. Historical Phase 1E
artifacts and the benchmark annotations were not changed. Resume checkpoints
are atomic and skip already completed queries after validating the index
hashes and selected IDs.

Evaluation follows the pinned official metric semantics checked in Phase 1F.1:
linear-gain nDCG, full relevant-document denominator for MAP, and native
positive-qrel Recall and Precision. MRR is supplemental: reciprocal rank of
the first positive native unit within K. The official qrels may be incomplete;
unjudged documents count as nonrelevant. No answerability or source-span
metrics are inferred. There were zero query failures in all eight runs.

## Verification and next decision

Final isolated Linux backend regression: 204 passed with two existing
third-party deprecation warnings. Ruff and `git diff --check` passed. Output
checksums, selected-query identity and model revisions were verified. No new
model weights were downloaded, and no production KB or service was modified.

The shared `host-git.json` was captured at the smoke checkpoint before the
final runner edits. For precise full-run code provenance, both exact execution
source copies and their SHA-256 are recorded in the ignored output root;
`postrun-integrity.json` explains this timing and records each final result hash.
The Git HEAD revision is unchanged, but the tree is dirty because Phase 1F.2
remains uncommitted.

The pronounced StackOverflowQA reranking loss warrants a focused error study
of document lengths, truncation and candidate order before proposing any
adaptive retrieval or reranker change. Keep the official test split untouched
until a protocol and decisions are predeclared.
