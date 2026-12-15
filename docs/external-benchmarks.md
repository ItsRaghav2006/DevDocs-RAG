# Phase 1F external retrieval benchmark integration

Phase 1F established the source assessment and adapters below. Approved Phase
1F.1 acquisition and controlled-rank verification are recorded in
[the acquisition report](external-dataset-verification.md).
External retrieval experiments still require approval.

## Recommended datasets and alternatives

| Candidate | Relevance and quality | Corpus and official splits | Download planning |
| --- | --- | --- | --- |
| BEIR SciFact, recommended general retrieval control | Scientific claim-to-abstract retrieval with expert-origin judgments. Useful small out-of-domain control for a documentation retriever. | 5,183 abstracts, 1,109 query records. BEIR advertises 300 test queries and train/test qrels. | Pinned HF corpus and query Parquet files total 4,534,898 bytes, plus approximately 20 KB qrels. |
| CoIR StackOverflowQA, recommended code-related task | Real developer questions mapped to high-voted answers containing prose and code. Stronger developer relevance than SciFact. | 19,931 answer units and 19,931 query records. Published qrels have 13,951 train rows and 1,994 test rows. | Official loader's two repositories contain 27,843,033 payload bytes including both qrel splits, approximately 26.6 MiB. |
| CoIR CoSQA, deferred | Human-labeled web-query/code pairs. Hub includes zero labels, which must be retained. Dataset licensing notices conflict. | 20,604 corpus/query records. Qrel split rows 19,604 train, 500 valid, 500 test. | Consolidated repository payload approximately 3.61 MB. |
| CoIR CodeSearchNet, deferred | Code/docstring retrieval, with language-specific subsets. CoIR reverses the original text-to-code direction for its CodeSearchNet task. | Approximately 1M units across six languages in the paper. Preserve each official language configuration. | Entire Hub repository approximately 372 MB. Python-specific listed payload totals approximately 141.6 MB, dominated by queries. |
| BEIR CQADupStack, deferred | Developer question duplication is relevant, but its full collection is larger. | BEIR reports 457K corpus units and 13,145 test queries across the collection. | Reassess a separately pinned community subset before acquisition. |

The planning table above records the initial metadata observations. Phase 1F.1
verified the recommended datasets against their downloaded payloads and counted
distinct evaluation queries. Retain the full official candidate corpus when
restricting evaluation queries. Reducing the corpus changes the retrieval task.

The BEIR repository describes its dataset layout and candidate collections.
The CoIR paper explains the task constructions. Sources are linked below.

- [Official BEIR source](https://github.com/beir-cellar/beir/tree/ef83d29307061c65d04b035b4f4e7c18bd8374af)
- [Official CoIR source](https://github.com/CoIR-team/coir/tree/89d0e769c18f0576a766072ba1071d4e04cca3dd)
- [CoIR paper](https://aclanthology.org/2025.acl-long.1072/)
- [SciFact metadata](https://huggingface.co/api/datasets/BeIR/scifact)
- [StackOverflowQA corpus/query metadata](https://huggingface.co/api/datasets/CoIR-Retrieval/stackoverflow-qa-queries-corpus)
- [StackOverflowQA split metadata](https://datasets-server.huggingface.co/info?dataset=CoIR-Retrieval/stackoverflow-qa-qrels)
- [CodeSearchNet file metadata](https://huggingface.co/api/datasets/CoIR-Retrieval/CodeSearchNet/tree/25e0292562b7bee26dd9b2d83a03981795862c77?recursive=true)

## Immutable acquisition targets and licensing

| Artifact | Revision | License source |
| --- | --- | --- |
| BeIR/scifact corpus and queries | b3b5335604bf5ee3c4447671af975ea25143d4f5 | Official BEIR Hub card declares CC-BY-SA-4.0. |
| BeIR/scifact-qrels | 2938d17dc3b09882fdb8c12bbbe2e2dc0e75a029 | Official BEIR qrels card declares CC-BY-SA-4.0. |
| CoIR-Retrieval/stackoverflow-qa-queries-corpus | c3489d969c2ee1c8dc07dc70566c0f92db99848e | CoIR paper declares CC-BY-SA-3.0 for StackOverflowQA. Hub license metadata is absent. |
| CoIR-Retrieval/stackoverflow-qa-qrels | 33d4a6f7f40e230708ff418f37444caa1b9767fc | Preserve the same upstream license and attribution references. |
| CoIR-Retrieval/cosqa, alternative consolidated package | 0846fa3b963a21bead36e9fab61451fc83b777a6 | Licensing ambiguity described below. |
| CoIR-Retrieval/CodeSearchNet | 25e0292562b7bee26dd9b2d83a03981795862c77 | Paper declares MIT with a research-purpose qualifier. Audit original source notices before acquisition. |

Pinned source URLs for recommended artifacts follow.

- [SciFact files](https://huggingface.co/datasets/BeIR/scifact/tree/b3b5335604bf5ee3c4447671af975ea25143d4f5)
- [SciFact qrels](https://huggingface.co/datasets/BeIR/scifact-qrels/tree/2938d17dc3b09882fdb8c12bbbe2e2dc0e75a029)
- [StackOverflowQA corpus and queries](https://huggingface.co/datasets/CoIR-Retrieval/stackoverflow-qa-queries-corpus/tree/c3489d969c2ee1c8dc07dc70566c0f92db99848e)
- [StackOverflowQA qrels](https://huggingface.co/datasets/CoIR-Retrieval/stackoverflow-qa-qrels/tree/33d4a6f7f40e230708ff418f37444caa1b9767fc)

The original BEIR SciFact ZIP is also available from the official host.
The published MD5 is 5f7d1de60b170fc8027bb7898e2efca1. Its URL is mutable, so
record archive SHA-256 after acquisition along with this published checksum.
A metadata-only HEAD request failed local certificate validation during this
review, so exact ZIP size remains unverified. The HF payload size above is the
verified planning alternative.

- [Official SciFact archive](https://public.ukp.informatik.tu-darmstadt.de/thakur/BEIR/datasets/scifact.zip)
- [Published archive checksum](https://github.com/beir-cellar/beir#available-datasets)

There are source discrepancies to preserve in provenance. The CoIR paper's
StackOverflowQA appendix lists a 3,986-query dev partition, but the inspected
qrels repositories publish train and test only. Do not manufacture a dev split.
The paper also mentions a different sampled evaluation count in its narrative,
so the pinned artifact and loader define the operational query inventory.

For CoSQA, the original authors distinguish their MIT code from their
Computational Use of Data Agreement dataset license. That conflicts with the
CoIR paper's MIT description. Defer CoSQA until those notices are reconciled.
The adapter makes no dataset-license assumption and records missing metadata.

- [Original CoSQA authors' notice](https://github.com/Jun-jie-Huang/CoCLR)
- [CoIR paper license section](https://aclanthology.org/2025.acl-long.1072.pdf#page=9)

Preserve upstream attribution, license URLs and available original source
identifiers in any approved local acquisition. Package-code licenses do not
establish a dataset license.

## CPU, memory and storage planning

For 384-dimensional float32 vectors, one vector per native unit requires
7,961,088 bytes for SciFact and 30,614,016 bytes for StackOverflowQA. Keeping an
embedding array and its FAISS copy roughly doubles that vector storage.
These figures exclude strings, BM25 postings, model memory and index metadata.
Reserve approximately 1–3 GiB process RAM and at least 0.5 GiB research disk for
SciFact, 1 GiB for StackOverflowQA. These are planning allowances rather than
measured dataset footprints. A 6 GiB isolated container fits the planned scope
within a 16 GB host, subject to other running services.

Phase 1E embedded 109 chunks in roughly 19–20 seconds. Linear extrapolation
suggests roughly 15–16 minutes for 5,183 units and about one hour for 19,931.
Real sequence lengths and truncation can change these estimates substantially.
At the observed approximately 5.1 seconds per 30-candidate reranked query,
300 queries would require about 26 minutes and 1,994 about 2.8 hours.
Start with an approved diagnostic smoke query set and preserve the full corpus.
Existing cached models suffice for an initial study. No extra model is proposed.

## Adapter and offline preparation

The standalone module is src/evaluation/external.py. It accepts official
corpus/query row dictionaries and either hyphenated BEIR qrel fields or
underscored CoIR fields. It preserves native string IDs, all integer grades
including explicit zeros, official split names and unjudged queries.
Evaluation query selection follows the official loader's qrel keys.
Unknown references, duplicate IDs/pairs and conflicting aliases are rejected.

The BEIR loader verifies all three input SHA-256 hashes before reading its
JSONL corpus, JSONL queries and TSV qrels. CoIR can be supplied as row iterables
or as explicitly converted JSONL files. Parquet decoding is outside this
standard-library adapter. The approved isolated conversion environment uses
PyArrow 26.0.1. It adds no production dependency.
Conversion must retain every native row, record source and converted hashes,
and document any ignored ancillary columns. Phase 1F.1 retains all source columns
in its deterministic JSONL exports.

Create a provenance JSON matching ExternalProvenance with dataset_id, framework,
split, official_splits, retrieval_unit, source_urls, full source_revisions,
license metadata, file_sha256 and conversion_notes. Required file hashes are
corpus.jsonl, queries.jsonl and qrels/<split>.tsv for BEIR, or corpus.jsonl,
queries.jsonl and qrels.jsonl for the CoIR row export.

After separately approved acquisition and conversion, local preparation uses
the following commands. They contain no download or retrieval step.

```powershell
py -3.11 -m scripts.prepare_external_benchmark --format beir --input data/research/external/scifact/raw --provenance data/research/external/scifact/provenance.json --output data/research/external/scifact/prepared
py -3.11 -m scripts.prepare_external_benchmark --format coir-jsonl --input data/research/external/stackoverflow/export --provenance data/research/external/stackoverflow/provenance.json --output data/research/external/stackoverflow/prepared
py -3.11 -m pytest tests/test_external_benchmarks.py
```

Prepared bundles include original units and qrels, provenance and normalized-row
hashes. New destination directories are required. Human answerability and
evidence-span fields remain unavailable. No reference answers are invented.

## Evaluation semantics

Native records produce one retrieval record per official unit. Title and text
are joined with one newline, with no Markdown parsing or additional chunking.
These records can be passed to the existing BM25, embedding and FAISS components.
The adapter is independently usable from the frozen-pilot runner.

The implemented score-based scorer preserves document versus passage unit
metadata. It computes P, Recall, linear-gain nDCG and MAP cutoffs, plus diagnostic
MRR and hit rate. The pilot's exponential-gain nDCG is kept separate. TREC
map_cut divides by the full relevant-unit count, even above the cutoff.
No evidence metric is inferred from relevance qrels.

- [Official BEIR evaluator](https://github.com/beir-cellar/beir/blob/ef83d29307061c65d04b035b4f4e7c18bd8374af/beir/retrieval/evaluation.py)
- [Official CoIR loader](https://github.com/CoIR-team/coir/blob/89d0e769c18f0576a766072ba1071d4e04cca3dd/coir/data_loader.py)
- [TREC nDCG definition](https://github.com/usnistgov/trec_eval/blob/master/m_ndcg_cut.c)
- [TREC MAP cutoff definition](https://github.com/usnistgov/trec_eval/blob/master/m_map_cut.c)

The self-ID exclusion default matches BEIR's default. Disable it explicitly
when a task requires self-ID retrieval. Score ties use descending native IDs.
Explicit nonpositive grades remain in the stored judgments and contribute
zero gain. Zero-positive-qrel queries are reported and scored as zeros under
this external protocol. Such queries are not automatically deemed unanswerable.

Missing result queries are treated as empty results for diagnostic aggregation
and make official_query_coverage_complete false. All official evaluation query
IDs must be present for a comparable result. Phase 1F.1 compared controlled
rankings of real train records against both pinned official evaluation methods.
This establishes metric parity for those controls, with no claim about an
external retrieval experiment or a leaderboard score.

For document-level qrels, any later passage indexing must map passages to parent
IDs and predeclare score aggregation before document scoring. Never propagate
document relevance to fabricated passage/evidence labels. A native passage
benchmark keeps its passage ID as the retrieval target. Chunked and native-unit
runs should have separate protocol identifiers and reports.

## Remaining approval

Acquisition and isolated conversion were approved and completed in Phase 1F.1.
An external retrieval smoke/evaluation protocol still needs approval, including
the official split, full candidate corpus, resource limits and fixed model
revisions. The custom pilot held-out split remains outside these experiments.
