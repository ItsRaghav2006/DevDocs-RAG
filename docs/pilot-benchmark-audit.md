# Phase 1C.1 audit of the FastAPI pilot

This audit records findings for the original draft. The
[Phase 1C.2 changelog](pilot-benchmark-changelog.md) records their disposition.

This AI-assisted audit covers provisional dataset `0.1.0` and FastAPI
`0.128.0` at revision `8322a4445a3b25acd9b26b61192571b2d92f9bcd`.
The audit checked each of the 50 reference answers or abstention labels,
all 61 evidence spans, and every query against all seven source pages.
The worksheet tables preserve the 350 existing judgments (302 grade 0,
12 grade 2, and 36 grade 3). Their audit notes identify proposed changes.
The eight missing-evidence labels are scoped to the frozen corpus.

- [Development reviewer worksheet](pilot-review-dev.md) for the 30 development items.
- [Held-out reviewer worksheet](pilot-review-test.md) for the 20 test items.
  Keep this worksheet with reviewers and out of retrieval tuning.

## Severity

Each question is counted once at its highest severity. A **major** issue
affects scoring, held-out validity, or whether the currently cited evidence
supports a material claim. A **minor** issue concerns citation context,
wording, or category fit. A **clear** item has no issue at either level,
though its worksheet may suggest a secondary relevance label.

| Severity | Questions | Finding |
| --- | ---: | --- |
| Critical | 0 | Every reference answer can be supported somewhere in the frozen subset, or is appropriately labeled missing evidence. |
| Major | 9 | Four incomplete evidence packages, two single-page-solvable multi-document items, and three additional held-out overlap or source-independence concerns. |
| Minor | 14 | Broader or more precise spans, better question scope, or clearer category framing. |
| Clear | 27 | The existing reference and evidence support the task at the stated scope. |

### Major findings by split

| Development ID | Finding | Proposed correction |
| --- | --- | --- |
| fp003 | The citation explains type annotations in general. The answer specifies `int`. | Add Path Parameters line 21. |
| fp011 | The citation names Pydantic but leaves out the handler parameter used in the answer. | Add Request Body lines 58–64, or narrow the answer. |
| fp018 | The cited sentence refers to “those cases” without identifying them. | Include Response Model lines 24–30 and review this item with the held-out worksheet custodian. |
| fp029 | Path Parameters lines 81 and 89 answer both parts. | Mark Path Parameters directly sufficient and relabel or replace the question. |

The other five major cases and their proposed corrections are detailed
in the held-out worksheet. The main split risk is that one test question
nearly recombines two development questions. Three other test questions
overlap development question premises to varying degrees. The explicit
topic-group check passes, but it cannot detect overlap in meaning across
different group names. Shared documents alone are expected in this pilot.
Review should focus on reused answers, near-paraphrases, and closely
related questions that test the same rule.

### Document judgments and answerability

Relevance was judged by useful support for the actual answer, with
generic mentions treated as zero. The strongest omitted judgment is
Path Parameters for the question about the API schema standard (fp026).
Handling Errors independently demonstrates the invalid-body diagnostic
requested by fp015. Request Body supplies partial support for the path
binding question fp002. The worksheet suggests grades for reviewer
adjudication. Check both positives and zeros before accepting a record.

All eight missing-evidence labels stand. Two prompts could be narrowed
to reduce ambiguity. There are nearby mentions of authentication,
databases, validation, and direct responses, but those passages leave
out the requested procedures. Judge the labels against these seven files.
They are not claims about the rest of the FastAPI docs.

## Unresolved code includes

Each directive below refers to a Python file under upstream `docs_src`
outside the frozen subset. Counts are occurrences and include repeated
references to the same file. Line numbers refer to the original Markdown.

| Page | Occurrences | Directive lines |
| --- | ---: | --- |
| Request Body | 6 | 25, 33, 62, 129, 137, 146 |
| Dependencies | 4 | 34, 66, 72, 129 |
| First Steps | 7 | 5, 186, 200, 269, 323, 335, 345 |
| Handling Errors | 8 | 28, 42, 80, 92, 130, 162, 186, 242 |
| Path Parameters | 10 | 5, 19, 121, 127, 143, 155, 171, 177, 191, 230 |
| Query Parameters | 6 | 5, 64, 78, 121, 131, 176 |
| Response Model | 16 | 7, 40, 72, 94, 112, 116, 120, 144, 186, 196, 206, 218, 226, 240, 323, 337 |
| **Total** | **57** | |

Zero questions require expanding an include to establish the intended
answer. The code questions ask about behavior visible in prose, inline
syntax, URLs, or JSON output. That limits what the category measures.
Explain the visible scenario explicitly where a question sounds as
though it expects the reviewer to inspect the actual Python function.
The eight code items should be reviewed for this distinction before
making any claims about code comprehension.

## Human review and disposition

1. Read each question and the pinned passage in context. Mark Accept,
   Revise, or Reject. For a revision, record replacement wording and
   the exact source lines that support the revised answer.
2. Review all seven grades independently. For multi-document items,
   try to answer from each cited document in isolation. If one is
   sufficient, update the category and the judgments, or replace the item.
3. Check held-out overlap separately with a reviewer who can compare
   both splits. Keep related items together or replace the leaked item,
   then check the distribution and version any approved changes.
4. Rebuild and validate the dataset after approval of the annotations.
   Preserve the prior version and document the adjudication. The
   current dataset retains its provisional status.
