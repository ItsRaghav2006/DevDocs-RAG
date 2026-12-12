# Preliminary Phase 1E development baseline experiments

These results use AI-assisted provisional benchmark v0.2.1.
Development questions were evaluated exclusively. Three runs per baseline.
Frozen corpus 7 documents, 109 production chunks.
Benchmark SHA-256 `242f371e0b53ed84692403f1e11b43b1d45c8e280b6694a556c76e6363ed6bae`.

Execution used CPU-only Linux Docker on the verified Intel i5-13420H host.
The host has 16 GB RAM as specified for this experiment. Each experiment container
had a 4-CPU quota and 6 GiB memory limit, with Torch/FAISS/BLAS threads fixed to 1.
Other local services remained active. No exclusive host resource isolation or
empty OS disk-cache condition was established.

The image ID was sha256:0ab101d88986d3956405237b7c99238b6d80781662f0541c0d6940e6e65fb3bd.
Software was Python 3.11.18, Torch 2.15.0+cpu, Sentence Transformers 3.4.1,
FAISS CPU 1.10.0, NumPy 2.2.2 and rank-bm25 0.2.2.

The model revisions were pinned to the existing read-only cache.

- BAAI/bge-small-en-v1.5 at 5c38ec7c405ec4b44b94cc5a9bb96e735b38267a.
- cross-encoder/ms-marco-MiniLM-L-6-v2 at 233902d25c440f23af6f7d6e94d2946bac0bee0a.

Experiment containers had networking disabled and model loading was local-files-only.
A successful real-model smoke test preceded the twelve measured runs.
Its first reranked query took 4857.95 ms.
See [the fixed protocol](phase1e-baseline-protocol.md).

Each baseline has 90 warm query observations across three repetitions.
Quality metrics have 87 eligible observations from 29 answerable questions repeated
three times. The sole development missing-evidence question has undefined metrics.
The repetitions produced identical rankings per configuration and zero query errors.
There were 360 measured warm queries, 12 cold/warm-up queries, and one initial smoke query.

## Retrieval quality

Means below pool successful development queries across three runs.
Document metrics deduplicate documents within the returned pool.
Evidence success uses the first K chunks. Undefined metrics are excluded.

| Baseline | K | Precision | Recall | Hit rate | MRR | nDCG | Required evidence |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| bm25 | 1 | 0.7586 | 0.6966 | 0.7586 | 0.7586 | 0.7586 | 0.3448 |
| bm25 | 3 | 0.3563 | 0.8770 | 0.9310 | 0.8448 | 0.8550 | 0.6207 |
| bm25 | 5 | 0.2483 | 0.9713 | 1.0000 | 0.8621 | 0.8925 | 0.7586 |
| bm25 | 10 | 0.1310 | 1.0000 | 1.0000 | 0.8621 | 0.8951 | 0.8276 |
| dense | 1 | 0.8966 | 0.8172 | 0.8966 | 0.8966 | 0.8966 | 0.5517 |
| dense | 3 | 0.3793 | 0.9460 | 1.0000 | 0.9368 | 0.9382 | 0.7931 |
| dense | 5 | 0.2483 | 0.9816 | 1.0000 | 0.9368 | 0.9478 | 0.8966 |
| dense | 10 | 0.1310 | 1.0000 | 1.0000 | 0.9368 | 0.9498 | 0.8966 |
| hybrid | 1 | 0.8621 | 0.7828 | 0.8621 | 0.8621 | 0.8621 | 0.5172 |
| hybrid | 3 | 0.4023 | 0.9747 | 1.0000 | 0.9310 | 0.9441 | 0.8276 |
| hybrid | 5 | 0.2621 | 1.0000 | 1.0000 | 0.9310 | 0.9452 | 0.8966 |
| hybrid | 10 | 0.1310 | 1.0000 | 1.0000 | 0.9310 | 0.9452 | 0.8966 |
| reranked | 1 | 0.8966 | 0.8172 | 0.8966 | 0.8966 | 0.8966 | 0.5862 |
| reranked | 3 | 0.3908 | 0.9632 | 1.0000 | 0.9483 | 0.9467 | 0.8966 |
| reranked | 5 | 0.2621 | 1.0000 | 1.0000 | 0.9483 | 0.9558 | 0.8966 |
| reranked | 10 | 0.1310 | 1.0000 | 1.0000 | 0.9483 | 0.9558 | 0.9310 |

## Latency and CPU cost

| Baseline | Init ms | Index build ms | Ready ms | Cold query ms | Warm p50 ms | Warm p95 ms | Warm CPU mean ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| bm25 | 84.50 | 3.74 | 1128.36 | 59.04 | 1.57 | 2.40 | 1.73 |
| dense | 4717.98 | 19047.17 | 24754.40 | 44.81 | 26.56 | 34.67 | 31.84 |
| hybrid | 4244.05 | 19939.44 | 25038.71 | 59.54 | 26.75 | 38.74 | 28.38 |
| reranked | 3863.67 | 20204.54 | 30540.66 | 5515.73 | 5129.20 | 5924.55 | 5174.52 |

Initialization includes imports and model loads. Index build includes BM25 creation,
document embedding and FAISS construction. Ready also includes chunking, persistence
and a cold first query. Warm totals include evidence matching and metrics.
Cold query timings omit evidence matching and metric calculation.
OS file caching is uncontrolled, so cold means first query in a fresh process.
Ready excludes interpreter/container launch and entry-module imports.

## Category results at K=5

| Baseline | Category | MRR | Recall | Required evidence | Eligible observations |
| --- | --- | ---: | ---: | ---: | ---: |
| bm25 | api_usage | 0.8056 | 0.9444 | 0.7778 | 27 |
| bm25 | code_understanding | 0.8750 | 1.0000 | 0.8333 | 18 |
| bm25 | factual | 0.9444 | 0.9630 | 0.5556 | 27 |
| bm25 | multi_document | 1.0000 | 1.0000 | 1.0000 | 3 |
| bm25 | troubleshooting | 0.7500 | 1.0000 | 1.0000 | 12 |
| bm25 | unanswerable | undefined | undefined | undefined | 0 |
| dense | api_usage | 1.0000 | 1.0000 | 0.8889 | 27 |
| dense | code_understanding | 0.8889 | 1.0000 | 1.0000 | 18 |
| dense | factual | 0.9444 | 0.9407 | 0.7778 | 27 |
| dense | multi_document | 1.0000 | 1.0000 | 1.0000 | 3 |
| dense | troubleshooting | 0.8333 | 1.0000 | 1.0000 | 12 |
| dense | unanswerable | undefined | undefined | undefined | 0 |
| hybrid | api_usage | 0.9444 | 1.0000 | 0.8889 | 27 |
| hybrid | code_understanding | 0.8333 | 1.0000 | 1.0000 | 18 |
| hybrid | factual | 0.9444 | 1.0000 | 0.7778 | 27 |
| hybrid | multi_document | 1.0000 | 1.0000 | 1.0000 | 3 |
| hybrid | troubleshooting | 1.0000 | 1.0000 | 1.0000 | 12 |
| hybrid | unanswerable | undefined | undefined | undefined | 0 |
| reranked | api_usage | 0.9444 | 1.0000 | 0.8889 | 27 |
| reranked | code_understanding | 0.9167 | 1.0000 | 1.0000 | 18 |
| reranked | factual | 0.9444 | 1.0000 | 0.7778 | 27 |
| reranked | multi_document | 1.0000 | 1.0000 | 1.0000 | 3 |
| reranked | troubleshooting | 1.0000 | 1.0000 | 1.0000 | 12 |
| reranked | unanswerable | undefined | undefined | undefined | 0 |

## Evidence limitations

Span matchability counts {'matchable': 36, 'omitted_heading': 2}.
All required spans can fit individually in chunks for 27 of 29 answerable development queries.
The strict single-chunk span policy can impose a ceiling independent of rank quality.
A heading omitted by the parser or evidence split across chunks can prevent a match.
No annotations or chunk settings were adjusted using these results.

| Query | Unmatchable span cause | Source lines |
| --- | --- | --- |
| fp011 | omitted_heading | 58–64 |
| fp013 | omitted_heading | 58–64 |

## Query failures and repeated quality misses

| Baseline | Query errors | Queries missing a relevant document at rank 1 | Ranking stable across repetitions |
| --- | ---: | --- | --- |
| bm25 | 0 | fp002, fp003, fp010, fp012, fp013, fp015, fp028 | True |
| dense | 0 | fp002, fp010, fp014 | True |
| hybrid | 0 | fp002, fp013, fp014, fp028 | True |
| reranked | 0 | fp002, fp013, fp028 | True |

## Reproducibility and interpretation

Each result.json records fixed configuration, corpus and benchmark hashes, model
revisions, package versions, Git provenance, and all rankings and per-query metrics.
The summary records ranking stability across repeats and all per-query failures.
Three repetitions reuse the same questions and do not represent independent samples.
The development set has only one unanswerable item. It supplies no retrieval metric
denominator and this experiment measures no generation or abstention behavior.

## Recommendations

Retain BM25 as the low-cost lexical reference. Compare dense retrieval with RRF
using both graded ranking and evidence success before justifying the extra stage.
Assess reranking's incremental quality against its measured CPU cost.
Prioritize source-preserving chunk provenance and evidence coverage semantics
before interpreting strict evidence failures as ranking failures.
Keep these findings preliminary pending human benchmark adjudication.

## Interpretation of the observed differences

BM25 has the smallest warm-query CPU and latency cost. Its weakest MRR@5
category was troubleshooting (0.7500), and factual evidence success was 0.5556.
Dense retrieval improved evidence success at K=5 by 0.1379 over BM25 and
improved MRR@5 by 0.0747 on these questions.

RRF improved Recall@5 from dense retrieval's 0.9816 to 1.0000 with similar
median latency, while MRR@5 was slightly lower. It helped troubleshooting
(MRR@5 1.0000 versus dense 0.8333), but its code-understanding MRR@5 was lower
(0.8333 versus 0.8889). This is a category tradeoff on a small pilot.

Reranking improved MRR@5 to 0.9483 and evidence@3 to 0.8966, compared with
dense retrieval's 0.7931 evidence@3. At K=5 its evidence success was identical
to dense/RRF. At K=10 it reached 0.9310, the strict mapping ceiling of 27/29.
Its approximately 5.13-second median query cost is about 192 times RRF's
median on this setup. That cost supports treating reranking as an explicit
quality-versus-CPU choice before considering any later adaptive policy.

The recurring fp017 evidence miss illustrates the difference between document
ranking and exact reference-span retrieval. All four first repetitions ranked
the response-model document first. Dense placed its required spans at chunk
ranks 9 and 18, RRF at 10 and 13, BM25 at 12 and 7, and reranking at 6 and 4.
The first reranked run therefore captured both at K=10. Related passages,
including the response-model recap, can convey useful support while failing
the benchmark's exact-span rule. These scores do not establish answer faithfulness.

For fp002, lexical search ranked an error-handling validation passage first,
dense ranked dependency usage first, and RRF ranked the route-decorator
explanation first. The required path-binding span ranked 24th, 2nd and 3rd
respectively in those first runs, and 3rd after reranking. For fp028, the
required root-response span ranked 16th for BM25, 1st for dense, 5th for RRF
and 3rd after reranking. These are observed ranking misses relative to
the fixed labels.

## Recommended next work

1. Human-review the benchmark before using these numbers as validated ground truth.
   Preserve the development/test boundary and the disclosed category imbalance.
2. Address the structural mismatch between source-line evidence and chunks before
   judging strict evidence failures. The two omitted-heading cases are fp011 and
   fp013. No development span was unmatchable solely because it crossed chunks.
3. Retain BM25, dense and RRF as practical cost references. Study conditional
   reranking later with a separately approved protocol and fixed baselines.
4. Check token-budget/truncation behavior in future work. A 400-whitespace-token
   chunk is not a 400-model-token chunk. This experiment did not measure truncation.
5. Broaden independently reviewed development coverage before extrapolating category
   conclusions. Only one multi-document and one unanswerable development question exist.

## Artifacts and verification

Raw outputs are under data/research/phase1e-20261212/.

- smoke/ preserves the real-model smoke index and measurements.
- runs/<run-id>/ holds result.json, queries.csv, rankings.csv, report.md,
  measurements.json and isolated index artifacts.
- comparison.json and comparison.md contain the consolidated data.
- host-git.json records commit and dirty-tree provenance.
- environment.json records actual CPU, cgroup limits and cached weight hashes.
- source-snapshot/ and execution-source.patch preserve the executed measurement code.
- Baseline/repetition logs preserve command output.

The runner commit is 37102489fd96510cd2b785e3996c08c1a6093041.
Measurement additions remain uncommitted and are represented by captured
source hashes. Benchmark and corpus integrity checks were preserved.

The full Linux regression after instrumentation passed 182 tests, with the
existing Starlette/AnyIO and FAISS/NumPy deprecation warnings. Ruff and whitespace
checks were run separately. Baseline experiments used real cached models.
Automated adapter tests used synthetic models.
