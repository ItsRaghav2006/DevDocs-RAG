# Phase 1F.1 external acquisition and verification

Both approved datasets were acquired at the immutable revisions listed in
[the source assessment](external-benchmarks.md). Original files are preserved
under data/research/external/frozen-v1/raw/. The small committed
benchmarks/external_sources.v1.json catalog contains source URLs, hashes,
license references and aggregate verification results. Dataset rows and
rankings remain in the ignored research directory.

## Acquired and converted sizes

| Dataset | Downloaded payload bytes | Downloaded bytes including dataset cards | Converted JSONL bytes |
| --- | ---: | ---: | ---: |
| SciFact | 4,554,789 | 4,579,191 | 8,184,863 |
| StackOverflowQA | 27,843,033 | 27,844,676 | 57,010,563 |

The converted size includes corpus, queries, and train/test qrels. Files were
expanded from Parquet into JSONL, with no ZIP extraction. Including the pinned
official evaluator source and license files, the original download total is
32,456,754 bytes across 16 files. Metadata trees and generated verification
reports occupy additional space.

## Dataset validation

| Dataset | Corpus units | Query records | Train qrel pairs / queries | Test qrel pairs / queries |
| --- | ---: | ---: | ---: | ---: |
| SciFact | 5,183 | 1,109 | 919 / 809 | 339 / 300 |
| StackOverflowQA | 19,931 | 19,931 | 13,951 / 13,951 | 1,994 / 1,994 |

Both datasets have zero duplicate corpus IDs, zero duplicate query IDs,
zero duplicate qrel pairs and zero missing references. All downloaded qrel
scores are 1. Train and test query memberships are disjoint.

SciFact has no separate native partition column. Its supplied qrels define
membership and together cover all 1,109 query records. StackOverflowQA's native
partition column has 13,951 train, 3,986 val, and 1,994 test records. Published
train/test qrels match those partitions exactly. The 3,986 val queries are
retained, but no validation judgments are invented.

The original IDs and all source Parquet columns are preserved in conversion,
including partition/language fields where present. The normalized retrieval
adapter selects title/text and native IDs while preserving exact relevance
grades. Both real training splits also passed the normal preparation CLI.

## Provenance and conversion

scripts/acquire_external_datasets.py obtains immutable HF files and verifies
their sizes against the pinned repository metadata. Large files are checked
against upstream LFS SHA-256 values. Ordinary files are checked against their
upstream Git blob hashes. Each original also receives a local SHA-256 entry.
Existing matching files are reused and conflicting contents are rejected.

scripts/verify_external_datasets.py runs in a disposable Linux container.
Only PyArrow 26.0.1 and pytrec-eval-terrier 0.5.11 are needed for conversion
and official metric comparison. These tools are isolated from host and
production dependencies.

Rows are sorted by native IDs, with qrels sorted by query/corpus ID. Output is
UTF-8, LF-terminated JSONL with deterministic key order. Every row is checked
for equality after JSON serialization, including original code whitespace,
Unicode text and ancillary columns. A second conversion validated identical
output bytes using the existing-file checks.

Local locations are as follows.

- raw/ preserves Parquet, TSV, dataset cards, metadata trees, and evaluator code/licenses.
- converted/scifact/ and converted/stackoverflow/ hold deterministic exports and split provenance.
- prepared/scifact-train/ and prepared/stackoverflow-train/ hold validated adapter bundles.
- acquisition.json records timestamps, source revisions, original sizes and hashes.
- verification.json records counts, integrity results and controlled-ranking metric comparisons.
- split-membership.json records native partition validation.

## License and attribution verification

The acquired SciFact dataset cards declare CC-BY-SA-4.0. StackOverflowQA's
CC-BY-SA-3.0 declaration comes from the CoIR paper. Its downloaded dataset
cards contain no license field. Attribution metadata identifies the upstream
dataset authors and original Stack Overflow contributors and retains the
primary source references.

The converted StackOverflowQA records expose synthetic native IDs and no
dedicated original-post URL column. Complete per-post attribution cannot be
verified from those fields alone. Resolve attribution requirements before
redistribution. The current artifacts remain local.

- [Pinned SciFact card](https://huggingface.co/datasets/BeIR/scifact/blob/b3b5335604bf5ee3c4447671af975ea25143d4f5/README.md)
- [Pinned StackOverflowQA card](https://huggingface.co/datasets/CoIR-Retrieval/stackoverflow-qa-queries-corpus/blob/c3489d969c2ee1c8dc07dc70566c0f92db99848e/README.md)
- [CoIR license declaration](https://aclanthology.org/2025.acl-long.1072.pdf#page=9)

## Official evaluator parity

Eight training queries from each real dataset were selected deterministically.
Controlled rankings combine their original positive qrels with known
unjudged distractors. No retriever or model generated these rankings.

The verification code executes the unchanged static evaluate method extracted
from each pinned official source file, using the pytrec_eval binding provided
by pytrec-eval-terrier. Only decorators and eager type-annotation evaluation
are bypassed to avoid installing the complete benchmark frameworks. The source
method bodies remain unchanged and their original files and licenses are preserved.

| Train-record controls | Official BEIR maximum difference | Official CoIR maximum difference |
| --- | ---: | ---: |
| SciFact, 8 queries | 0.00000370118 | 0.00000370118 |
| StackOverflowQA, 8 queries | 0.00000333333 | 0.00000333333 |

All comparisons passed for nDCG, MAP, Recall and Precision at K=1,3,5,10.
The official wrappers round aggregates to five decimal places. The declared
tolerance is 0.0000051. These checks establish metric agreement for the
controlled rankings. They produce no external retrieval baseline score.

Native-unit scoring retains linear nDCG gain, full relevant-unit MAP
denominators, explicit self-ID handling, and unavailable evidence coverage.
Synthetic unit tests additionally cover graded relevance, ties, missing
results, and zero-positive qrels.

## Resource estimates for subsequent approved experiments

The following are extrapolations from Phase 1E, not new inference measurements.
Native-unit text lengths differ from the pilot and introduce substantial uncertainty.

| Dataset | Corpus word count mean / median / p95 | One dense indexing pass | One full 30-candidate reranking pass |
| --- | --- | --- | --- |
| SciFact | 214.6 / 204 / 356 | Approximately 15–16 minutes | Approximately 26 minutes for 300 test queries |
| StackOverflowQA | 161.5 / 104 / 478 | Approximately one hour | Approximately 2.8 hours for 1,994 test queries |

Using separate dense indexes for dense, hybrid and reranked baselines over three
repetitions would require nine dense indexing passes. Combined with three
reranking passes, rough end-to-end planning is about four hours for SciFact
and eighteen hours for StackOverflowQA. Runtime may differ with truncation,
sequence length, batch padding and concurrent local services.

Float32 384-dimensional vector storage is approximately 7.6 MiB for SciFact
and 29.2 MiB for StackOverflowQA, before copies and metadata. A 4–6 GiB
container allowance remains a planning limit for CPU execution on a 16 GB host.
The approved cached BGE and cross-encoder models suffice for an initial study.

## Commands

Run acquisition from the existing Python 3.11 project environment.

```powershell
py -3.11 -m scripts.acquire_external_datasets
```

In an isolated Linux conversion container with current source/scripts mounted
read-only and only the external research directory writable, install PyArrow
and pytrec-eval-terrier into a temporary tools directory. Set PYTHONPATH to
that tools directory and the project source, then run:

```text
python -m pip install --only-binary=:all: --no-deps --target /tmp/verification-tools pyarrow==26.0.1 pytrec-eval-terrier==0.5.11
python -m scripts.verify_external_datasets
```

The normal project CLI can prepare the verified JSONL exports without PyArrow.

```powershell
py -3.11 -m scripts.prepare_external_benchmark --format rows-jsonl --input data/research/external/frozen-v1/converted/scifact --provenance data/research/external/frozen-v1/converted/scifact/provenance-train.json --output data/research/external/frozen-v1/prepared/scifact-train
py -3.11 -m scripts.prepare_external_benchmark --format rows-jsonl --input data/research/external/frozen-v1/converted/stackoverflow --provenance data/research/external/frozen-v1/converted/stackoverflow/provenance-train.json --output data/research/external/frozen-v1/prepared/stackoverflow-train
```

Preparation requires a new destination. Acquisition and conversion can validate
existing files. External baseline execution still requires approval.

## Verification checkpoint

The final focused command was run in the existing Windows Python environment:

```powershell
py -3.11 -m pytest -o addopts='' tests/test_external_acquisition.py tests/test_external_benchmarks.py tests/test_evaluation.py -q
```

Result: 38 passed in 0.49 seconds. Ruff reported `All checks passed!`.
The complete backend suite ran against the current source in a disposable Linux
container, with source, scripts, tests and benchmark metadata mounted read-only.
No production KB or model-cache volume was mounted. Result: 199 passed, two
third-party deprecation warnings, in 4.78 seconds. The warnings concern the
Starlette/AnyIO BlockingPortal alias and FAISS's use of a private NumPy namespace.

The container used the existing CPU-only API image and temporary pytest,
pytest-cov and httpx installations. Conversion tools were likewise temporary;
host and production dependency declarations were unchanged. Model offline flags
were set for regression tests. No model weights were downloaded, no retrieval
experiments ran, and no application service was restarted.
