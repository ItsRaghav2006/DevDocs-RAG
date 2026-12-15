# Retrieval diagnostics API (Phase 2B)

Opt in by calling POST /search/diagnostics or
POST /knowledge-bases/{kb_id}/search/diagnostics. Existing Search/Ask requests
and responses are unchanged and do not collect traces. Both diagnostics routes
accept {"query":"dependency injection","mode":"hybrid","top_k":5}.
Mode is vector or hybrid; top_k is 1..20, query length is 1..1000, and unknown
request fields are rejected. Add ?download=true for an attachment named
retrieval-trace.json. Ordinary requests also return machine-readable JSON.

The version 1.0 envelope contains trace, summary and identifier_format=sha256.
Trace stages expose candidate ranks/scores, RRF source contributions,
cross-encoder previous ranks/rank changes and stage latency. Summary includes
stage counts, timings, rejected count, promotions and demotions. Positive rank
change means promotion. Vector mode has one dense stage. Hybrid mode uses the
same retriever/reranker configuration as existing search; diagnostic requests
reject candidate/rerank limits above 100 instead of changing those settings.

API traces omit query text, passage bodies, filenames, source paths, headings,
URLs and arbitrary metadata. Native document/chunk IDs are consistently
SHA-256 fingerprinted, including rejection records. Fingerprints allow comparison
within exports but are pseudonyms, not access control or strong anonymization
against known-ID guessing. Offline Phase 2A traces retain their richer metadata
contract. Keep this local API access-restricted for sensitive corpora; this
feature does not add authentication.

Storage is request-local: no history cache, database, files or trace retrieval
endpoint. Responses send Cache-Control: no-store and nosniff. At most four stages,
200 candidates per stage, 200 rejections, and 512 KiB of serialized output are
allowed. Oversized exports fail with 413; invalid settings/requests use 422;
missing/incompatible indexes use 503. KB lookup preserves 400/404 behavior and
registry locking. Existing retrieval limits cap computation, but requests still
pay normal model inference costs. Errors do not disclose index paths.

Tests use synthetic candidates and temporary registry storage. The measured
30-repetition, five-candidate Linux fixture had median plain retrieval 0.0128 ms
and diagnostics including JSON export 0.1786 ms (about 0.166 ms added). This is
a small-fixture measurement, not a real-model performance claim or latency SLA.
Full backend regression and focused API checks require no models or indexes.
Docker startup for verification automatically resumed 13 unrelated containers
from GeoReasoner and CampusMart restart policies; they were not modified.
