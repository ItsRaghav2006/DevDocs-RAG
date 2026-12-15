# Offline retrieval evaluation

The runner uses the frozen corpus, versioned provisional benchmark and existing
retrieval components. Every invocation creates a unique run directory under
`data/research/runs/`. That ignored directory holds chunks, research indexes,
results and provenance. Production API imports and index paths are independent
of this CLI.

## Commands

Use the existing Python 3.11 project environment, or a disposable Linux container
when Windows security policy blocks the FAISS DLL. Acquire and validate the
corpus using the [corpus instructions](research-corpus.md) first.

The following commands are for future approved baseline experiments.
Phase 1D verification uses synthetic fixtures only.

```powershell
py -3.11 -m src.evaluation.runner --baseline bm25
py -3.11 -m src.evaluation.runner --baseline dense
py -3.11 -m src.evaluation.runner --baseline hybrid
py -3.11 -m src.evaluation.runner --baseline reranked
```

Selection defaults to development. K values default to 1, 3, 5, and 10.
Specify a subset with `--k 1 5`. Configure chunking with `--chunk-size 400`
and `--chunk-overlap 50`. Candidate, rerank and fusion settings are
`--candidate-limit 50 --rerank-limit 30 --rrf-k 60`.

After separate authorization to evaluate held-out questions, use
`--split test --authorize-held-out`. The flag is a deliberate operator
acknowledgment and is checked before constructing models or writing a run.

Dense baselines load the existing BGE model and cross-encoder on CPU explicitly
with local-files-only loading. Required model snapshots must already be cached.
Set `--embedding-revision FULL_COMMIT` and
`--reranker-revision FULL_COMMIT` to pin model snapshots. Requested and resolved
revisions are recorded. An unavailable resolved revision is recorded as null.
For a network-isolated environment with models already cached, set
`HF_HUB_OFFLINE=1` and `TRANSFORMERS_OFFLINE=1`.

## Reused components

- BM25 uses `BM25Searcher` and its existing tokenizer and scoring defaults.
- Dense retrieval uses `EmbeddingService`, its BGE query instruction,
  normalized `VectorStore` FAISS IndexFlatIP and `VectorSearcher`.
- Hybrid uses the existing `reciprocal_rank_fusion`, with vector ordering first.
- Reranked hybrid uses the existing `HybridSearcher` and `CrossEncoderReranker`.
- Parsing and chunk text come directly from `parse_markdown` and
  `chunk_document`. Frozen document IDs replace parser-generated IDs for research.

BM25 indexes are reconstructed from the saved chunks and recorded software
version. FAISS baselines also persist index, metadata and manifest artifacts.
No pickle-based indexes are used.

## Metrics and evidence mapping

Metric definitions follow [the evaluation foundation](evaluation.md).
The existing metric implementation deduplicates documents before document
metrics and deduplicates chunks for evidence success. Precision divides by K
even when the corpus has fewer distinct documents. With seven documents,
Precision@10 cannot reach 1.

The runner preserves each chunk's exact source-token character offsets alongside
its unchanged production text. It maps all whitespace-delimited tokens,
including overlapping text and large-block splits. Evidence is counted only
when every token of its original source-line span occurs inside an individual
retrieved chunk. Identical text elsewhere cannot satisfy an unrelated location.
Evidence crossing several chunks is conservatively unmatched, even if several
retrieved chunks jointly cover it. Heading tokens omitted by the production
parser are also unmatched. This strict policy must be considered when interpreting
all-required-evidence scores. Source offsets count Unicode characters after
UTF-8 decoding, while integrity checks hash the original bytes.

Each baseline returns its declared candidate pool for scoring. Document metrics
use up to K unique documents within that pool. Evidence metrics use its first K
chunks. A limited pool may contain fewer than K unique documents. Hybrid pools
are truncated at rerank_limit in both hybrid variants. Candidate limits are
recorded for comparisons. Defaults are fixed across queries.

Queries without positive judgments produce null document metrics. Missing
required spans produce null evidence metrics. Nulls are excluded per metric,
and eligible successful query counts are exported. Unanswerable queries have a
separate summary. A failure is excluded from metric means and explicitly counted,
so compare both failure rates and quality scores. A successful empty ranking
counts as a zero where the metric is defined.

## Reproducibility and exports

Each run contains `result.json`, `queries.csv`, `rankings.csv`, and `report.md`.
JSON embeds the Phase 1A experiment result schema and separate provenance,
latency and answerability summaries. CSV missing cells represent undefined
metrics or unavailable values. Index build failure writes `build-failure.json`
and raises the underlying error. Per-query failures yield a nonzero CLI exit
after exports have been saved.

Provenance records corpus-manifest and exact benchmark byte hashes, artifact
hashes, Git revision and dirty state, a tracked-diff hash and untracked-file
hashes, package versions, OS/CPU information where available, model identities
and revisions, seed, thread count, and retrieval/chunk settings.
Git metadata is captured before generating artifacts. If Git is unavailable,
revision and dirty state are explicitly unavailable.

Wall-clock stage times use perf_counter. Query total includes evidence mapping
and metric calculation. Model loading, corpus chunking and index building are
measured separately in index_build_ms. No warm-up is performed. Reported p50/p95
use linear interpolation over successful queries. Query failures retain observed
total time. CPU time uses process_time for this process only. Peak memory is null
because a portable reliable measurement is unavailable with current dependencies.

Python, NumPy and Torch seeds and CPU thread settings reduce variance. Floating
point results, hardware/library changes and tied FAISS scores can still alter
rankings. Record exact model revisions for stronger reproducibility. These
exports preserve experimental inputs and configuration, not a promise of
bit-identical inference across platforms.

## Verification and Phase 1E

```powershell
py -3.11 -m pytest tests/test_evaluation_runner.py tests/test_evaluation.py
py -3.11 -m ruff check .
git diff --check
```

Runner tests use temporary synthetic source files and manually checked rankings.
Adapter tests use real FAISS/BM25/fusion code with synthetic embedding and
cross-encoder models. Tests neither download models nor evaluate the pilot.

Before Phase 1E experiments, approve the development experiment matrix, model
revision pins and resource limits, assess the conservative evidence policy,
and retain the benchmark's provisional status in every report. Held-out questions
require explicit authorization.

The preliminary development-only Phase 1E experiments are documented in
[the fixed protocol](phase1e-baseline-protocol.md) and
[the comparison report](phase1e-baseline-results.md).
