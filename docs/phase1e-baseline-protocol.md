# Preliminary development baseline protocol

Phase 1E evaluates the frozen FastAPI 0.128.0 corpus and provisional
AI-assisted benchmark 0.2.1 on its 30 development questions.
The held-out split is excluded from search execution.

## Fixed configuration

- Production parser and chunker, 400 whitespace tokens with 50 overlap.
- BM25Okapi defaults k1=1.5, b=0.75 and epsilon=0.25.
- Dense model BAAI/bge-small-en-v1.5, revision
  `5c38ec7c405ec4b44b94cc5a9bb96e735b38267a`.
- Cross-encoder ms-marco-MiniLM-L-6-v2, revision
  `233902d25c440f23af6f7d6e94d2946bac0bee0a`.
- FAISS IndexFlatIP, normalized embeddings and the production BGE query prefix.
- Candidate limit 50, fusion constant 60, fused/reranked pool limit 30.
- Seed 0, embedding batch size 32, Torch/FAISS/OpenMP/BLAS thread count 1.
- Docker CPU quota 4, memory limit 6 GiB, networking disabled.
- Existing model cache and corpus mounted read-only, isolated writable output.

## Execution and timing

An initial reranked smoke test builds the index and searches the first
development question. Its output is preserved separately from the measured runs.
After success, three complete measured repetitions use this order.

| Repetition | Baseline order |
| --- | --- |
| 1 | BM25, dense, hybrid RRF, reranked hybrid |
| 2 | Dense, hybrid RRF, reranked hybrid, BM25 |
| 3 | Hybrid RRF, reranked hybrid, BM25, dense |

Each run starts a fresh isolated container and Python process. The backend
is constructed, the first development question is searched once to record
the first-query latency, and then all 30 questions are measured.
The warm-up query is fixed as fp001 for every baseline.
No retrieval parameter or annotation is changed between runs.

The backend records imports, model loading, document embedding, BM25/FAISS
construction and persistence separately. The report sums imports/model loading
as initialization and BM25/embedding/FAISS work as index construction.
The runner's original index_build_ms remains an inclusive setup measurement.
Process CPU time uses process_time. OS file caches are uncontrolled and other
local services remain active, so first-query latency is process cold rather
than a claim about an empty disk cache. The encoder already ran during indexing.
Warm query totals include evidence matching and metrics. First-query times
cover retrieval stages only.
Ready timing starts inside the experiment script, after its entry-module
imports and initial validation. It excludes interpreter/container launch.

## Reproduction

Use an existing compatible Linux API image with dependencies installed.
The experiment process needs no Internet access. Mount current source,
scripts and benchmark read-only, the corpus subtree read-only, and a fresh
research output directory writable. Mount the existing Hugging Face cache
read-only with HF_HOME pointing to it. Set HF_HUB_OFFLINE=1,
TRANSFORMERS_OFFLINE=1 and TOKENIZERS_PARALLELISM=false. Set OMP_NUM_THREADS,
OPENBLAS_NUM_THREADS and MKL_NUM_THREADS to 1.

Capture host Git metadata in the output directory's host-git.json using
`src.evaluation.runner.git_metadata` and canonical_bytes before starting.
This preserves revision and working-tree hashes when Git is absent inside
the image. The runner is committed at
`37102489fd96510cd2b785e3996c08c1a6093041`; measurement additions are
represented by the dirty-tree provenance.

The experiment entry points are below. Replace the output path with the
dedicated research directory prepared for that experiment.

```powershell
python -m scripts.run_baseline_experiment --smoke --output data/research/phase1e-20261212
python -m scripts.run_baseline_experiment --baseline bm25 --repetition 1 --output data/research/phase1e-20261212
python -m scripts.summarize_baseline_experiments data/research/phase1e-20261212
```

Run each remaining baseline and repetition in the order above. The final
command only reads saved results and computes comparison tables.
Raw result.json files, per-query CSV files, index artifacts, measurement JSON
and logs remain under the ignored research output directory. Preserve them
alongside the consolidated comparison.json and comparison.md.

## Interpretation

Report all six metrics at K=1,3,5,10 and their eligible counts.
Precision@10 is bounded by the seven-document corpus. Document metrics
deduplicate documents inside the candidate pool, while evidence metrics
use the first K chunks. Complete required spans must fit inside individual
chunks. Omitted headings and cross-chunk spans can impose a ceiling on
evidence scores. The comparison identifies those cases without changing labels.

Repetitions quantify runtime variation and ranking repeatability on these
same questions. They do not supply independent evidence of generalization.
All findings remain preliminary pending human benchmark adjudication.
