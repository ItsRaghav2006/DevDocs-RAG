# FastAPI pilot benchmark (Phase 1C)

This is a **provisional, machine-checked annotation draft**, not human-reviewed ground
truth. It targets only the seven Markdown files in the [frozen research corpus](research-corpus.md).
No questions target FastAPI features outside those files as if they were covered.

## Files and reproduction

- `benchmarks/fastapi_pilot_v0.1.annotations.jsonl` is the compact authored record:
  question, paraphrased reference answer, topic group, split, and source anchors.
  An anchor is either a unique text fragment or an inclusive line range at the
  pinned revision. Unanswerable records have `answer: null` and no evidence.
- `benchmarks/fastapi_pilot_v0.1.json` is the deterministic Phase 1A schema snapshot.
  It contains resolved 1-based source lines, hashes of the exact line bytes, stable
  span and document IDs, and judgments for all seven frozen documents.
- `scripts/build_pilot_benchmark.py` resolves and validates annotations against the
  pinned corpus. It does not run retrieval or generation.

After [acquiring the corpus](research-corpus.md#acquire-and-reproduce):

```powershell
python -m scripts.build_pilot_benchmark --check
python -m pytest tests/test_pilot_benchmark.py tests/test_evaluation.py -q
python -m ruff check .
```

The `--check` command rereads every frozen file, validates its manifest and Git blob,
finds each unique evidence anchor, and compares the rebuilt JSON snapshot byte for
byte. CI-safe unit tests validate the checked-in snapshot without downloading docs.
Those tests cannot independently prove that a source sentence supports an answer;
that requires human review.

## Annotation plan

| Category | Questions |
| --- | ---: |
| Factual and conceptual | 12 |
| API usage and syntax | 11 |
| Code understanding | 8 |
| Troubleshooting | 6 |
| Multi-document reasoning | 5 |
| Unanswerable or missing evidence | 8 |

Thirty questions are in `dev` and twenty in held-out `test` (60:40). Related
questions are assigned a shared `topic_group`, and no group spans both splits.
Questions are paraphrased rather than copied from documentation. The test split
must remain untouched during retrieval tuning; any edits after human review should
increment the dataset version and retain a change log.

For answerable questions, each cited frozen document receives relevance grade 3
when it independently supports the answer. In multi-document questions, each
required document receives grade 2 because it supplies only part of the combined
answer. Explicit grade overrides mark secondary support (grade 1) or a
fully sufficient alternative (grade 3). Remaining documents are provisionally
judged 0. All seven documents were
considered for each query to reduce incomplete-judgment bias, but these grades
need an independent human relevance review. Each answerable evidence span is
required and points to an exact source line or range. `source_sha256` checks the
original line bytes. The stored `span_id`
depends on document ID, line range, and line hash, not retrieval chunks.

All eight unanswerable questions mean **not answerable from this frozen seven-file
subset**. They are not claims that no answer exists in FastAPI's full documentation
or elsewhere. They have empty reference answers and evidence, seven zero judgments,
and the `missing_evidence` scenario marker. Retrieval metrics that require positive
judgments are undefined for these questions; later generation evaluation should
assess correct abstention separately.

## Review protocol and limitations

Before using this draft as ground truth, at least one developer should read every
question, answer, and highlighted source line in context. A second reviewer should
resolve ambiguous cases, inspect all seven document judgments, check whether
multi-document answers truly require both sources, and verify that unanswerable
questions are absent from this subset. Reviewers should also check for semantic
paraphrases crossing splits. Record adjudications and bump the dataset version.

The upstream Markdown uses include directives for several code samples; referenced
`docs_src` files are **not** in this initial corpus. Code-understanding questions
therefore rely on visible JSON, URL, syntax, or explanatory text only. The pilot is
small, concentrated on FastAPI tutorials, and cannot support general claims about
RAG quality or cross-framework transfer. No benchmark scores are reported here.

The corrected snapshot identifies itself as version `0.2.1`.
See the [annotation changelog](pilot-benchmark-changelog.md) and the
[development](pilot-review-dev.md) and [held-out](pilot-review-test.md) worksheets.
