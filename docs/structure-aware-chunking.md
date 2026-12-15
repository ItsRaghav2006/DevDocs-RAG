# Opt-in structure-aware Markdown chunking (Phase 3A)

The existing `ChunkingConfig` and `chunk_document` remain the fixed-budget
baseline. Existing APIs and KB ingestion continue to use it by default.
`StructureChunkingConfig` and `chunk_markdown` in src/ingestion/structured.py
provide a separate strategy. No existing index or corpus is migrated.

## Rules and provenance

ATX and Setext headings establish hierarchical section parents; headings inside
fenced code do not create sections. Repeated headings have distinct section IDs.
Each section links to its enclosing section and direct child chunk IDs. A root
parent spans the document. Parent records retain source text and subtree ranges;
only child chunks enter retrieval indexes. This avoids returning duplicate full
sections in ordinary retrieval. Root/ancestor text duplicates source text in the
optional parent file; it is not embedded automatically.

Paragraphs, contiguous lists, pipe tables, fenced and indented code are packed
as complete blocks when they fit. Chunks never cross direct section boundaries.
Headings are retained in source text; heading_path accompanies every child.
Front matter is retained as a separate block rather than parsed into headings.
This is a lightweight structural scanner, not a full CommonMark/MDX parser.
HTML, directives, nested list semantics and escaped pipes are not interpreted.
No external Markdown code includes are expanded.

Every child text is an exact contiguous slice of the supplied Unicode source.
Metadata includes one-based inclusive start/end lines, zero-based half-open
character offsets, exact source-token offsets, source SHA-256, section parent,
block kinds and chunking configuration. File ingestion preserves CRLF and uses
UTF-8 decoding; malformed UTF-8 raises an error instead of fabricating offsets.
Offsets are Unicode character positions, not UTF-8 byte positions. IDs hash
source revision, document ID, configuration and offsets. The same inputs produce
the same IDs; a source/configuration change deliberately changes child IDs.

The budget is whitespace tokens, matching the baseline, not model subword tokens.
Overlap is a maximum: complete trailing blocks are reused only when they fit
both the overlap and next-chunk budgets. Oversized blocks fall back to bounded
source windows, preferring complete lines. A single oversized line requires
splitting at token boundaries. All fragments carry split_reason, such as
oversized_code. Fragments may be syntactically incomplete or have unmatched
fences; no synthetic closers or table headers are inserted. Oversized-block
overlap uses token windows and can cut a line. Unclosed fences are preserved.

## Usage (new research output only)

```powershell
py -3.11 -m src.ingestion.build_index --input-dir path/to/markdown --output data/research/new-structure/chunks.jsonl --strategy structure --chunk-size 400 --chunk-overlap 50
```

A sibling chunks.parents.jsonl stores the parent records. --parents-output can
choose another path, which must differ from the child output. The child JSONL
retains all six legacy retrieval fields; existing BM25, embeddings and FAISS
consumers accept its additional metadata.

Pilot offline evaluation accepts --chunk-strategy structure in addition to the
existing flags. The default remains fixed. The research adapter uses exact new
source offsets directly, and records strategy/version in experiment config.
Existing single-chunk evidence semantics are preserved. No benchmark or retrieval
quality claim has been made for this new strategy.

## Index compatibility

Every new child has a chunking contract: strategy=structure, schema_version=1.0,
chunk_size, chunk_overlap and token_counter=whitespace. Index builders reject
mixed versions/strategies/configurations before embedding. VectorStore.add also
rejects mixed batches before mutating the index. New FAISS manifests record the
contract and load validates it against the checksummed metadata.
`VectorStore.load(..., expected_chunking=config.to_dict())` additionally requires
an exact caller-selected configuration. Unlabeled old records/manifests retain
legacy fixed behavior. Legacy artifacts do not contain enough information to
verify their original size/overlap; those settings cannot be inferred.

## Verification

Tests use only short source fixtures and tiny synthetic vectors. They check
empty/malformed Markdown, nested/repeated headings, BOM/front matter, code,
lists/tables, CRLF/Unicode, tiny budgets, overlap, determinism, token/line mapping,
parent links, baseline equivalence, evaluation export and manifest mismatches.
No model downloads, index rebuilds or large experiments are required.
