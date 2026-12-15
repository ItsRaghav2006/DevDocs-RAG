# Frozen research corpus (Phase 1B)

This research corpus is separate from production data in `data/raw/`, `data/processed/`,
`data/index/`, and `data/kbs/`. Acquisition does not change the API or existing indexes.

## Initial source and provenance

The initial subset contains seven English Markdown tutorial pages from the official
[FastAPI repository](https://github.com/fastapi/fastapi/tree/8322a4445a3b25acd9b26b61192571b2d92f9bcd/docs/en/docs/tutorial).
It is pinned to release `0.128.0` and full commit
`8322a4445a3b25acd9b26b61192571b2d92f9bcd`. The
[FastAPI MIT license](https://github.com/fastapi/fastapi/blob/8322a4445a3b25acd9b26b61192571b2d92f9bcd/LICENSE)
includes the associated documentation. Each expected Git blob SHA-1 is recorded in
`src/evaluation/corpus.py`; acquisition checks it before saving the original UTF-8 bytes.
The subset covers path/query/body parameters, first steps, responses, errors, and
dependencies. It is small enough for CPU-only experiments, but it does not represent
the whole FastAPI documentation.

Other official sources were assessed for later corpus versions:

| Source | Verified source format and license | Future acquisition consideration |
| --- | --- | --- |
| [Python 3.11.9](https://github.com/python/cpython/tree/v3.11.9/Doc) | reStructuredText; [PSF License Version 2](https://github.com/python/cpython/blob/v3.11.9/Doc/license.rst) | Requires an rST-aware parser to preserve directives and code examples. Pin a full commit before acquisition. |
| [React documentation](https://github.com/reactjs/react.dev/tree/main/src/content) | MDX; [CC BY 4.0](https://github.com/reactjs/react.dev/blob/main/LICENSE-DOCS.md) | Requires MDX-aware extraction and attribution handling. Pin a full commit before acquisition. |
| [PostgreSQL 17.0 documentation](https://github.com/postgres/postgres/tree/REL_17_0/doc/src/sgml) | SGML; [PostgreSQL copyright/license](https://github.com/postgres/postgres/blob/REL_17_0/COPYRIGHT) | Requires SGML-aware extraction and source location handling. Pin a full commit before acquisition. |

These sources are **not** part of the initial corpus. Tags and branches above are
links for source review, not acquisition pins.

## Acquire and reproduce

From the repository root with Python 3.11 and project dependencies installed:

```powershell
python -m scripts.acquire_research_corpus
```

The command fetches only the seven pinned Markdown files (roughly 70 KB), checks
each against its expected Git blob hash, and writes:

```text
data/research/fastapi/0.128.0/<full-commit>/
  manifest.json
  source/docs/en/docs/tutorial/...md
```

`data/research/` is excluded from Git and Docker build context. The manifest
records the corpus schema version, documentation version, full source revision,
repository and license URLs, attribution, original source URLs, stable document IDs,
SHA-256 content hashes, Git blob hashes, byte sizes, and line counts. Documents
are sorted by source path; JSON keys and formatting are deterministic and no
acquisition timestamp is included. Repeating the command validates an existing
corpus without overwriting it. Corrupt or mismatched files produce an error.

Original Markdown bytes are retained, including headings and fenced code blocks.
Future evidence annotations should identify a document by `document_id` and a
1-based inclusive source-line range. `source_span()` hashes the selected raw line
bytes and produces a stable span ID independent of chunk boundaries. Source line
numbers refer to the pinned upstream Markdown file. If a later version changes
the document, it gets a different revision-specific document ID.

The manifest is an integrity and provenance record, not a benchmark dataset or
retrieval index. No benchmark questions or evaluation runner are created in this
phase. Git blob SHA-1 checks pinned Git objects; SHA-256 checks local bytes.

## Validate

```powershell
python -c "from pathlib import Path; from src.evaluation.corpus import FASTAPI_SPEC, validate_corpus; print(len(validate_corpus(Path('data/research'), FASTAPI_SPEC)['documents']))"
python -m pytest tests/test_corpus.py -q
python -m ruff check .
```
