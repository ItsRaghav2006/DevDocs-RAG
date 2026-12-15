# API reference

The running application publishes its authoritative request/response schemas at
`/docs` and `/openapi.json`. This inventory was generated from the isolated release
API, not from a proposed interface. Examples assume loopback port 8000.

| Method | Path | Request schema | Successful response |
| --- | --- | --- | --- |
| GET | `/health` | ? | 200 |
| GET | `/config` | ? | 200 |
| POST | `/search` | SearchRequest | 200 |
| POST | `/search/diagnostics` | DiagnosticsRequest | 200 |
| POST | `/knowledge-bases/{kb_id}/search/diagnostics` | DiagnosticsRequest | 200 |
| POST | `/ask` | AskRequest | 200 |
| POST | `/knowledge-bases/{kb_id}/search` | SearchRequest | 200 |
| POST | `/knowledge-bases/{kb_id}/ask` | AskRequest | 200 |
| GET | `/knowledge-bases` | ? | 200 |
| POST | `/knowledge-bases` | KnowledgeBaseRequest | 201 |
| GET | `/knowledge-bases/{kb_id}` | ? | 200 |
| DELETE | `/knowledge-bases/{kb_id}` | ? | 204 |
| GET | `/knowledge-bases/{kb_id}/documents` | ? | 200 |
| POST | `/knowledge-bases/{kb_id}/documents` | Body_upload_knowledge_base_document_knowledge_bases__kb_id__documents_post | 201 |
| DELETE | `/knowledge-bases/{kb_id}/documents/{document_id}` | ? | 204 |
| GET | `/knowledge-bases/{kb_id}/jobs` | ? | 200 |
| GET | `/knowledge-bases/{kb_id}/jobs/{job_id}` | ? | 200 |
| POST | `/ask/verified` | VerifiedAskRequest | 200 |
| GET | `/knowledge-bases/{kb_id}/versions` | ? | 200 |
| POST | `/knowledge-bases/{kb_id}/versions` | SnapshotInput | 201 |
| POST | `/knowledge-bases/{kb_id}/versions/migrate/{document_id}` | Edition | 201 |
| GET | `/knowledge-bases/{kb_id}/versions/snapshots/{snapshot_id}` | ? | 200 |
| GET | `/knowledge-bases/{kb_id}/versions/compare/{left}/{right}` | ? | 200 |
| POST | `/knowledge-bases/{kb_id}/versions/search` | VersionQuery | 200 |
| POST | `/knowledge-bases/{kb_id}/versions/ask` | VersionAsk | 200 |
| GET | `/evaluation/capabilities` | ? | 200 |
| GET | `/evaluation/experiments` | ? | 200 |
| GET | `/evaluation/experiments/{experiment_id}` | ? | 200 |

## Behavior and boundaries

- Existing standard `/search` and `/ask` contracts are preserved. Hybrid is the
  default; vector-only is explicit. Standard Ask sources and `[S1]` markers use
  the same returned order. Empty or unusable evidence is not a fabricated answer.
- `/ask/verified` takes `kb_id` and a bounded `policy`. Its `full`, `partial` or
  `abstain` response is separate from the standard `answerable` contract.
- `/knowledge-bases/{kb_id}/versions/search` is snapshot-scoped BM25, not the
  production hybrid pipeline. Comparison answers keep citation lists separate.
- Diagnostics are explicit replay requests, not a free copy of an earlier search.
  IDs are fingerprinted; content and private source paths are excluded.
- Evaluation endpoints are read-only projections of an operator-configured directory.
  `?download=true` exports a validated report; clients cannot supply file paths.
- Execution is offline only. No API route executes snippets or controls Docker.

## Errors and operational states

Validation uses bounded Pydantic schemas. Unknown KB/document/job/snapshot/report
IDs generally return 404; conflicts such as duplicate data and protected KB deletion
return 409. Invalid KB paths/IDs are rejected; schema errors use 422. Consult the
particular route for 400 versus 422 because legacy contracts are retained.
Missing or incompatible indexes and unavailable model/provider services are explicit
service errors rather than empty successful search results. Verified operational
failures may instead be structured abstention responses with failure reasons.

Standard Ask has a shared 300-second retrieval/generation budget and a 120-second
default provider-attempt limit. The standard Chat client allows 315 seconds.
Verified policy timeouts are explicit and bounded to 300 seconds. Cancellation
of a browser request does not prove synchronous model work stopped; resource
controllers bound admitted inference and report settled work separately.

See [diagnostic limits](retrieval-diagnostics-api.md), [version semantics](version-aware-rag.md),
[verified policy](verified-answer-pipeline.md), and [configuration](setup.md#configuration).
