# Local benchmark review

From Windows PowerShell in the repository root, use the existing Python 3.11
environment and acquired frozen corpus.

```powershell
py -3.11 -m scripts.review_benchmark
```

Open http://127.0.0.1:8765 in a browser. Choose Development or Held-out test.
Inspect the reference answer, original source excerpts, answerability, and all
seven grades. Enter a reviewer name, select Accept, Revise, or Reject, and save.
Revise and Reject require notes. A star on an item indicates a recorded decision.
Reloading or relaunching resumes saved decisions.

Decisions default to `data/research/reviews/pilot.json`, under the ignored
research directory. Use `--records data/research/reviews/reviewer-name.json`
for another reviewer. The saved file records the dataset hash, reviewer,
decision, notes, and UTC timestamp. A different snapshot requires a separate file.
Keep one process per records file. Concurrent processes sharing a file could
overwrite each other's decisions. Writes from this single-process server use
atomic replacement. The server binds only to loopback and stops with Ctrl+C.

The tool displays plain escaped source text and requires an explicit decision.
Saving records does not change the dataset's provisional status. Reviewers
should record proposed annotation corrections in their notes for adjudication.

## Split proposal assessed during Phase 1C.3 finalization

The whole-group exchange below was rejected after semantic review. Keep
the existing assignments. Development fp046
teaches response filtering through include/exclude, overlapping the proposed
held-out response-basics fp016, fp017, and fp019. Development fp014 also
teaches requiredness through defaults, overlapping proposed held-out
query-basics fp008 and fp010. Reassigning these groups would introduce
material semantic overlap. A balanced replacement requires question-level
redesign and another approved dataset revision.

The snapshot and worksheets retain matching version metadata because
the approved conditional split change did not qualify for application.
The subsequent AI-assisted review updated the annotations to version
`0.2.1`. Prior review files remain bound to their original snapshot hash.

The current development/test counts are 30/20, but missing-evidence counts
are 1/7 and multi-document counts are 1/4. This makes development abstention
checks weak and concentrates those challenges in the held-out set.

Proposed whole-group exchanges keep all related questions together.

- Move `coverage-gaps` and `http-errors` to development.
- Move `query-basics` and `response-basics` to held-out test.

| Category | Current dev | Current test | Proposed dev | Proposed test |
| --- | ---: | ---: | ---: | ---: |
| Factual | 9 | 3 | 7 | 5 |
| API usage | 9 | 2 | 7 | 4 |
| Code understanding | 6 | 2 | 5 | 3 |
| Troubleshooting | 4 | 2 | 4 | 2 |
| Multi-document | 1 | 4 | 2 | 3 |
| Missing evidence | 1 | 7 | 5 | 3 |
| Total | 30 | 20 | 30 | 20 |

Five multi-document questions across groups of five prevent an exact 60:40
category ratio under this group assignment. The proposal improves abstention
coverage while retaining three multi-document held-out tasks.

Before applying it, a reviewer should check the scalar query rules against
the development request-body questions, and response filtering against
the development include/exclude schema question. These are potential semantic
links despite distinct topic-group names. Approval should include adjudication
of those relationships. The proposal has not been applied.

Review progress counts recorded decisions, including Revise and Reject.
Completion requires human adjudication of revisions and an approved dataset
version. Keep held-out questions with the designated reviewer during tuning.
