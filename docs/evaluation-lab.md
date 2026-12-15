# Evaluation Lab

The Lab reads bounded projections of existing research files. The publisher
runs offline and copies only allowlisted numeric measurements, native query
IDs, hashed candidate IDs, controlled provenance fields and sampled routing
decisions. The API serves validated version 1.0 JSON reports. It has no general
filesystem reader, raw trace endpoint, experiment runner or Docker access.

## Setup

From the repository root, publish a catalog to a new directory.

```powershell
py -3.11 -m scripts.prepare_evaluation_lab
```

The release preview includes five aggregate-only reports under
`benchmarks/lab-preview/`: Phase 4E and Phase 4F FastAPI development runs,
SciFact and StackOverflowQA training subsets, and the synthetic verified-answer
smoke. Reports contain strategy aggregates and controlled provenance.
Per-query rows, passages, traces and external dataset records stay local.
Historical comparison displays the recorded aggregates. Cross-run deltas are
unavailable when the benchmark, split, cohort or protocol differs.

```powershell
docker compose -f docker-compose.yml -f docker-compose.lab.yml config --quiet
docker compose -f docker-compose.yml -f docker-compose.lab.yml up -d api
Invoke-RestMethod http://localhost:8000/evaluation/experiments
```

For a directly launched API, point `DEVDOCS_LAB_DIR` at `benchmarks/lab-preview`.
To regenerate the bundled aggregates from the original saved runs, use a new output
directory and compare the resulting catalog to the bundled directory.
Git preserves LF line endings for the hash-bound benchmark and report files.

```powershell
py -3.11 -m scripts.prepare_evaluation_lab --public-preview --output data/research/preview-regenerated
git diff --no-index -- benchmarks/lab-preview data/research/preview-regenerated
```

The default local output is the Git-ignored `data/research/lab/`. The publisher uses
the saved Phase 4E and 4F FastAPI development runs, SciFact and StackOverflowQA
training subsets, and the Phase 5 verified-Q&A smoke report when those local
files exist. The richer local catalog requires the original artifacts.
For a saved synthetic executable-answer result, pass
`--synthetic-execution-report <file>`. The publisher projects decision metrics
without exposing the original generated code or test inputs.

The API reads `data/research/lab/` by default. Set `DEVDOCS_LAB_DIR` to an
operator-selected directory when using a custom output location. With an
existing Docker deployment, mount only the prepared directory read-only and set
`DEVDOCS_LAB_DIR` to its container location. Keep historical raw research data
outside the served directory. There are no request parameters for a filesystem
location. Report IDs are a restricted set of characters, linked paths are
rejected, oversized or invalid reports are omitted, and export uses the exact
validated response. Existing search, chat and index defaults are preserved.

## Workflows

- Evaluation Lab compares strategy metrics, quality versus p95 response cost,
  response versus settled latency, total CPU and separately labeled memory
  measurements. Per-query deltas use paired defined nDCG@10 within a run.
  Historical reports show their own recorded values and flag incompatible
  cohort, split and scoring protocols. Strategy timings remain environment-specific.
- Search supports vector, hybrid with reranking, and versioned BM25. Diagnostic
  replay reruns a selected vector or hybrid query and returns hashed candidate
  ranks, score contributions and stage timings. Saved samples show adaptive
  routing, recovery and selective reranking when the original trace captured
  those stages. Live adaptive retrieval remains an offline capability.
- Chat supports Standard, Verified and Versioned verified. Verified messages
  expand claim checks, abstention details, corrections and citation provenance.
  Version comparisons keep each edition's answer and citation numbering
  separate. You can load a saved execution report locally for the exact answer
  it contains. An imported report is user-supplied evidence; the UI does not
  authenticate that file, execute it or send it to the server.
- Knowledge Bases registers immutable edition snapshots and compares their
  revisions, hashes and line changes. Documents can migrate an intact legacy
  upload into a versioned snapshot with caller-supplied release metadata. Missing
  snapshots or unverifiable sources stay visible as such.
- Dashboard and Settings show API health and the published research catalog.
  API liveness does not probe model readiness. Browser request defaults for
  Search and Verified Chat validate top K, context token budget, generation
  deadline and correction attempts. Offline CPU, memory and inference settings
  are reported from saved runs where available.

## Verification

The lab publisher projected the actual 30-query and 12-query FastAPI development
runs and the 200-query and 300-query external training subsets, plus one verified
answer smoke report. No measurements were fabricated. Relevance results are
preliminary, and the synthetic smoke is labeled separately. No new generation,
indexing or benchmark was required to populate those saved comparisons.

The browser regression uses an isolated API on `127.0.0.1:18008` with temporary
KB storage, Vite on localhost:5173, and Edge. It forwards catalog and version
management requests to the real API and supplies marked fixtures for model
responses and live vector traces. Set `DEVDOCS_PHASE8_API=http://127.0.0.1:18008`
and optionally `DEVDOCS_SCREENSHOTS`, then run
`node tests/evaluation-lab.e2e.mjs` from `ui/`. The disposable API container
must be named `devdocs-phase8-browser` for the test's hash-checked upload fixture.
The existing Chat and Documents regressions remain independently runnable.

The full isolated Linux suite reported **427 passed, 11 skipped and two
third-party deprecation warnings**. The skips are the existing offline execution
tests that require Docker socket access. The Phase 8 Edge regression and both
existing Edge regressions passed, including the 320Ã—480 Chat layout. Frontend
lint, the production build, Ruff and Git whitespace checks passed. Vite warned
that the main minified chunk is 525.47 kB. Chat model responses and live ranker
diagnostics in Edge were controlled fixtures; snapshots, migration, versioned
BM25, report selection and export used the isolated API.

Screenshots are saved locally under `data/research/phase8-screenshots/`.
Files named `fixture` depict controlled responses. The Lab screenshots use
saved Phase 4E measurements.

## Phase 10 verification update

The expanded browser integration instructions, including an explicitly isolated
local Python API option, are in [the frontend guide](../ui/README.md#browser-regressions).
The integration now checks all seven routes at tablet and mobile sizes. Current
screenshots and their fixture boundaries are in [the gallery](screenshots/README.md).
Chat is lazy-loaded: the initial JavaScript chunk is 386.32 kB (120.41 kB gzip),
with a separate 139.18 kB Chat chunk. The earlier 525.47 kB warning above describes
the historical Phase 8 build, not the current bundle. See [the release audit](phase10-release-audit.md)
for current tests and the post-reboot Docker limitation.
