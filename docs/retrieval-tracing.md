# Optional retrieval tracing (Phase 2A)

Tracing is disabled by default. No Search/Ask API schema changes are required.
`HybridSearcher.search(query, top_k=5, trace=RetrievalTrace())` fills a caller-owned
collector; create a new collector for every request. The response remains the
existing results/timings object. Query text and passage bodies are not stored.
Available metadata (source, headings, page, native IDs and source offsets) is
copied from the actual candidate records. Trace files may still contain private
source names; keep research artifacts local.

Version 1.0 schemas live in `src/retrieval/tracing.py`: RetrievalTrace,
TraceStage, TraceCandidate and CandidateRejection. Each stage records raw score,
one-based rank, chunk/document IDs, metadata, observed count and latency.
RRF records each source's summed reciprocal-rank contribution; duplicate IDs
within a ranking contribute exactly as the current fusion implementation does.
Cross-encoder entries contain model scores, previous fused-pool rank and rank
change (positive means promotion). Fusion ordering, duplicate behavior and ties
are observed unchanged. Rejections cover actual `rerank_limit` and `top_k`
cutoffs only. No score threshold or synthetic rejection policy is inferred.
Stages see candidates returned by each backend, not unseen corpus records.
Errors still raise normally; an in-progress caller collector can contain partial
observations. No tokenizer truncation or claim-verification inference is added.

Pilot CLI: add `--trace` to `python -m src.evaluation.runner` with the existing
corpus/benchmark settings. QueryResult.trace is optional; result.json contains
the typed trace and retrieval parameters record tracing_enabled. The existing
held-out authorization gate still applies. External CLI:
`python -m src.evaluation.external_runner --dataset scifact --output
 data/research/new-run --trace` (all existing budget/training guards apply).
This command is illustrative; do not rerun experiments merely to obtain traces.
Existing checkpoints without traces cannot be resumed with tracing enabled;
use a new approved output directory instead. Historical baseline files are
unchanged. The four baseline strategies expose last_trace and reset it for each
search, preventing stale per-query exports.

Trace construction adds work and increases output size. Stage timing values
measure the existing retrieval calls; total wall time may include trace overhead.
Do not compare traced latency to historical untraced timings without labelling
that difference. Lightweight tests cover ranking parity, RRF arithmetic, source
mapping, rank changes, cutoff reasons, empty/duplicate candidates, invalid values,
default-off behavior and evaluation export. No model inference is needed.
