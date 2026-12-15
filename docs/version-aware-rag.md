# Version-aware RAG and source provenance

Versioned retrieval uses immutable local snapshots and an opt-in API under
`/knowledge-bases/{kb_id}/versions`. Legacy search, indexing and generation keep
their existing defaults. Versioned retrieval uses the existing structural
chunker and an in-memory BM25 index for each selected edition. This path
requires no embedding model or production index changes.

## Register and compare editions

Send `POST /knowledge-bases/demo/versions` with a body like this.

```json
{
  "library": "example",
  "version": "2.0.0",
  "release_id": "v2.0.0",
  "source_revision": "immutable-upstream-revision",
  "document_key": "query-reference",
  "source": "query.md",
  "text": "The limit parameter is deprecated."
}
```

Use a stable document key across editions and provide the publisher's actual
revision if known. The registration caller supplies these identifiers. The
server verifies local content and span correspondence; upstream authorship,
release labels and authenticity require a trusted registration process.

- `GET /versions` lists snapshot metadata relative to the KB route.
- `GET /versions/snapshots/{id}` returns the stored UTF-8 text and hash.
- `GET /versions/compare/{left}/{right}` compares snapshots of the same library
  document. It reports digest differences and added/removed line multiset
  counts. Reordering can change the digest without changing those counts.

Snapshots live under each KB's `source-snapshots/` directory. Each record
contains text, its SHA-256 and an identity derived from library, version,
release, revision and document key. Updates publish atomically under the KB lock.
Identical registrations are idempotent. Different content under the same
identity produces HTTP 409. A KB may hold at most 100 snapshots of at most
250,000 text characters each. Back up this sidecar with the existing KB data.
The trusted boundary is local application storage; a writer able to rewrite
both the snapshot and its hashes can undermine these integrity checks.

## Legacy sources

`POST /versions/migrate/{document_id}` accepts the same edition metadata
without `source` or `text`. It reads the original upload through the KB document
record, checks file size, path containment and SHA-256, then extracts text
using the existing document parser. The resulting snapshot records the original
upload hash and the extracted-text hash. The caller must supply the edition
labels. Migration leaves original files, records, chunks and indexes in place.

`POST /ask/verified` can also verify an existing indexed chunk immediately if
its original upload is present and intact, the stored filename agrees, and the
chunk text occurs at one exact position. Normalized, duplicated, missing or
modified passages may fail that check and remain metadata-only. The built-in
legacy corpus lacks corresponding upload records. Register a trusted snapshot
of the desired FastAPI edition and use the versioned API for independently
checkable citations. No heuristic offset or version is fabricated.

## Search and answer

Post to `/versions/search` or `/versions/ask` with, for example,
`{"question":"Compare Query in v1.0 and v2.0","library":"example","compare":true}`.
The `versions` array can set one edition or two comparison editions directly.
Optional `release_id` and `source_revision` filters apply to each requested
edition. Omitted versions require explicit selection by default.
`unspecified=highest_stable` opts into the numerically highest stable edition
available locally, with ambiguity reported if multiple revisions match.
Support covers dotted numeric versions with optional suffixes, exact matching
and unambiguous major/minor prefixes. It does not evaluate dependency ranges.

The response explains resolution and groups passages by library, version, release
and revision. Comparison answers use independent model calls, citation namespaces
and verified source snapshots. Side-by-side output leaves the comparison visible
without asking the model to merge facts across editions. The shared request
deadline covers both groups. Each group's response includes phase 5 verification,
correction and abstention reports. Claims explicitly naming another edition fail
the scope check, including during correction. Comparison divides the remaining
shared deadline among the editions still to answer. A slow first edition therefore
gets a bounded slice, and unused time remains available to later editions.
Edition instructions are included in generation and correction; retrieval and
evidence checks use the original question and only that edition's passages. Scope parsing and claim verification
remain bounded heuristics and do not prove compatibility.

An older local stable edition receives a `potentially_outdated` diagnostic.
Passages mentioning removal or deprecation are identified by chunk ID. These are
signals to inspect the cited text, not authoritative product lifecycle labels.
An explicit same-edition signature can contradict a generated call using a
removed keyword. Contradictory evidence within an edition remains subject to
Phase 5 abstention. Similar APIs across different editions are assessed separately.

## Measurement and limits

`src/evaluation/version_metrics.py` measures scope selection, passage scope
accuracy, contamination, agreement with explicit outdated labels and exact
answer agreement for supplied labels. Results can be carried in
`export_verified_answers(..., version_diagnostics=...)`. An absent denominator
or missing labels yield null as applicable.

The two-edition fixture selected both requested editions, returned only
in-scope passages (zero contamination), and matched the stale-version labels
for both editions. Both mocked answers matched their edition-specific reference
text. A wrong-edition statement and a call using a removed parameter abstained.
These are fixture outcomes. The fixtures do not estimate real-world retrieval
quality or semantic verification accuracy. No live model experiment was needed.

Verification ran all 412 backend tests in isolated, network-disabled Linux
Docker. Eleven Phase 6 cases cover version selection, comparison, snapshot
integrity and API behavior, including the existing verified Ask endpoint with
intact and tampered original uploads. Two third-party deprecation warnings came
from Starlette/AnyIO and FAISS/NumPy. Ruff and Git whitespace checks passed.
