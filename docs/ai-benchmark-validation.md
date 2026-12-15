# AI-assisted validation of pilot v0.2.0

The source review covered 50 questions, all seven document grades per question,
and every evidence span. The source was the unchanged pinned FastAPI corpus.
The result is provisional version 0.2.1, with 43 questions accepted as written,
7 revised and 0 rejected. Revised decisions refer to the input dataset and
include the applied correction. Human adjudication remains pending.

The records are in
`benchmarks/reviews/ai-assisted-v0.2.0/decisions.json`. They are separate
from the local human review files under `data/research/reviews/`. Each
question has a decision, rationale, evidence integrity checks, all seven
input/final document grades, and semantic-overlap notes. Input and output
snapshot hashes identify exactly which annotations were reviewed.

See the [changelog](pilot-benchmark-changelog.md) for the seven corrections.
The [development](pilot-review-dev.md) and [held-out](pilot-review-test.md)
worksheets have been synchronized with version 0.2.1 and retain blank human
decision fields.

The retained split remains 30/20. Shared component knowledge persists between
development and held-out questions about general filtering, dependencies and
error handling. Their held-out answers require additional rules, but the
split does not isolate all underlying concepts. The records identify related
questions, including within-test boolean coercion shared by fp038 and fp042.
This pilot supports exploratory evaluation with that limitation disclosed.
The category imbalance persists, particularly for missing evidence (1/7).

The five multi-document items require distinct source facts, but several
are combinations of independent facts. Human reviewers should assess whether
that provides the intended reasoning difficulty. Code items use visible
syntax, prose, URLs and JSON responses. Unresolved external Python includes
limit the kinds of code reasoning these items measure.

All eight abstention cases concern missing evidence in this seven-file corpus.
Technical answers may exist in the full FastAPI documentation. Reviewers
should check the negative labels, alternative grades and acceptable answer
variants before promoting any annotation to human-reviewed status.
