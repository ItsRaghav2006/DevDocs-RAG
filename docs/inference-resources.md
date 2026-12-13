# Resource-aware CPU inference

Phase 4C adds an optional InferenceRuntime shared by EmbeddingService and
CrossEncoderReranker. Existing callers keep their previous behavior when they
supply no runtime. Construct the runtime with an InferenceConfig or use the
offline runner's --inference-config JSON file option.

## Configuration and execution

The version 1.0 policy provides cpu_threads, embedding_batch_size,
rerank_batch_size, max_concurrency, timeout_seconds, cache_capacity and
cache_max_bytes. CPU threads are process-wide. Explicit conflicting runtime
policies raise an error, so compare thread counts in separate processes.
Other code in that process must keep the selected thread count. A null thread
setting leaves thread management to the caller.

A shared runtime caps combined embedding/reranking concurrency. The global
inference cap is four active workers across runtime instances. Backpressure
raises InferenceBusy immediately, with no waiting task queue. A timed-out
operation raises InferenceTimeout and retains both local/global slots until
the synchronous backend finishes. Late outputs cannot populate the query cache.
This bounds background model work but cannot forcibly cancel a PyTorch call.
The recovery controller has its own four bounded orchestration workers.
Instrumented services should be reused across requests.

Embedding batch defaults are 32 and reranking batch defaults are 32 when a
runtime is supplied. Explicit document batch_size still overrides its default.
embed_queries batches uncached unique queries and restores their requested
order. The single-query interface remains available. Lazy model loading is
protected by an instance lock. Opt-in model loaders use CPU and local_files_only.

## Query cache and instrumentation

The bounded LRU stores normalized float32 query vectors. Its key hashes query
text plus model identity, resolved revision, instance, sequence limit, backend,
dtype, prompt configuration, instruction and normalization version. Unknown
revisions bypass the cache. A mismatch with an explicitly requested revision
raises an error. Old-version entries cannot satisfy a new key and expire through
LRU eviction. Both entry and byte limits apply. Cache returns are copied.
Concurrent cold requests can receive backpressure instead of sharing a pending
result. No cache is persisted on disk.

Counters record cache hits/misses/bypasses/evictions, active/completed requests,
timeouts, rejected requests, inference wall time and process CPU time.
Current/peak process RSS is reported on Linux and unavailable on unsupported
platforms. CPU/RSS include activity from other threads. Shared-runtime counters
are cumulative rather than isolated per-query allocations. Caller-side
normalization and export work is outside the timed backend region.

Trace version 1.4 adds optional inference_resources with configuration and
consumption snapshots. Existing traces omit this field when no runtime is used.
The offline runner exports the effective thread count and full inference policy.
The four baseline strategies and API schemas retain their existing behavior.

## Controlled comparison

Three separate offline CPU containers used the existing pinned cached models.
Each used four available CPUs and a 4 GiB memory limit. Five warm repetitions
measured three queries and six short synthetic passages with batch size eight.
Embedding timing covers the three-query batch, reranking timing covers all
three queries over six candidates. Document vectors were computed in memory.
No external index or benchmark question was used. All three runs completed in
well under the ten-minute total experiment allowance.

| Threads | Query batch ms | Embedding queries/s | Rerank three queries ms | Rerank queries/s | Reported peak RSS MiB | Process CPU s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 36.26 | 82.73 | 126.27 | 23.76 | 605.7 | 1.24 |
| 2 | 22.80 | 131.57 | 76.89 | 39.01 | 611.5 | 1.25 |
| 4 | 24.51 | 122.40 | 75.95 | 39.50 | 616.4 | 2.33 |

Relative to one thread, embedding speedups were 1.59x and 1.48x for two and
four threads. Reranking speedups were 1.64x and 1.66x. Dense and reranked
orderings matched exactly for all queries/configurations. Each cached batch
had three hits, with 15 measured hits per configuration. Cached batch medians
were 0.0266, 0.0231 and 0.0382 ms.

These are small-fixture measurements on a shared host, in fixed 1/2/4 order.
Model imports are outside the script's initialization timer and OS page-cache
state was uncontrolled. The results do not establish a production latency or
quality improvement. Two threads gave the strongest embedding throughput here.
Four threads used more process CPU for a small reranking gain. No production
default was selected from these observations.

Raw results and logs are under ignored data/research/phase4c/threads-{1,2,4}/
and its sibling logs. checksums.json preserves them and execution-script.py
records the exact measured script before a later line-wrap-only lint edit.
Runtime source hashes and Git provenance are in execution-provenance.json.
The measurement package versions were torch 2.15.0+cpu,
sentence-transformers 3.4.1 and NumPy 2.2.2.

## ONNX and INT8 feasibility

The installed SentenceTransformer constructor accepts an ONNX backend argument.
Its CrossEncoder 3.4.1 constructor does not. ONNX Runtime is absent and the shared
cache contains no ONNX graphs. Embedding ONNX work would require approved
runtime/export dependencies and a separately versioned artifact. Cross-encoder
support requires an explicit compatibility plan for this installed version.
Current upstream documentation describes ONNX inference and dynamic INT8
quantization for CPU, but those APIs must be checked against 3.4.1 before use.

Quantized model inference must preserve pooling, BGE query instructions,
normalization and reranker activation behavior. A later comparison needs
numerical/ranking checks and quality evaluation on permitted data. No ONNX or
INT8 speedup was measured here, and no runtime or model migration was performed.

- [Official embedding inference guidance](https://sbert.net/docs/sentence_transformer/usage/efficiency.html)
- [Official cross-encoder inference guidance](https://sbert.net/docs/cross_encoder/usage/efficiency.html)
