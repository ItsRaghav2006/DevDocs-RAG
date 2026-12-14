# DevDocs-RAG frontend

This React and TypeScript application provides a dashboard, knowledge-base management, document ingestion status, hybrid search, grounded Chat with linked source citations, and runtime settings. It uses the FastAPI backend described in the [root README](../README.md).

## Run locally

Use Node.js 24 with npm. Start the API first, then run the following from `ui/`:

```powershell
npm.cmd ci
npm.cmd run dev -- --host localhost --port 5173 --strictPort
```

Open `http://localhost:5173`. Vite uses `http://localhost:8000` as the default API URL. For a different API URL, set the following in `ui/.env.local` before starting Vite or building:

```dotenv
VITE_API_BASE_URL=http://localhost:8000
```

The API must allow the exact frontend origin through `CORS_ALLOWED_ORIGINS`. Changing the hostname or port changes the origin. Use public configuration only in `VITE_*` variables because these values are visible to the browser.

## Checks

```powershell
npm.cmd run lint
npm.cmd run build
```

## Browser regressions

With Vite at `http://localhost:5173`, run these from `ui/`:

```powershell
node tests/chat-layout.e2e.mjs
node tests/documents-loading.e2e.mjs
```

These use headless Edge and controlled API responses at the default frontend API
base URL `http://localhost:8000`. Chat covers long Markdown, source toggles,
citation interactions, independent conversation scrolling and layouts down to
320?480. Documents covers pending uploads, rapid KB changes, overlapping refresh
and polling, late responses, and error recovery. Set `EDGE_PATH` if Edge is not
at its default Windows installation path. These are local checks, not CI tests.

### Evaluation Lab integration

`node tests/evaluation-lab.e2e.mjs` also needs an isolated API at
`http://127.0.0.1:18008` and a locally prepared historical Lab catalog containing
Phase 4E, Phase 4F and the SciFact report. A fresh checkout's aggregate-only preview
does not supply every fixture needed by this historical comparison test.
Do not point this integration test at production KB storage.

From the repository root, in a dedicated API terminal (using installed Python dependencies):

```powershell
$env:KB_ROOT = "$PWD/data/research/phase10/browser-kbs"
$env:VECTOR_INDEX_DIR = "$PWD/data/research/phase10/browser-index"
$env:PROCESSED_CHUNKS_PATH = "$PWD/data/research/phase10/absent.jsonl"
$env:DEVDOCS_LAB_DIR = "$PWD/data/research/phase10/lab"
python -m uvicorn src.api.main:app --host 127.0.0.1 --port 18008
```

Generate the separate local Lab directory from existing saved artifacts with
`python -m scripts.prepare_evaluation_lab --output data/research/phase10/lab`;
output must be new. See [report preparation](../docs/evaluation-lab.md).
Then from `ui/` in another terminal:

```powershell
$env:DEVDOCS_PHASE8_API = 'http://127.0.0.1:18008'
$env:DEVDOCS_PHASE8_KB_ROOT = "$((Get-Location).Parent.FullName)/data/research/phase10/browser-kbs"
# Optional: capture genuine screenshots into an ignored directory
$env:DEVDOCS_SCREENSHOTS = "$((Get-Location).Parent.FullName)/data/research/phase10/screenshots"
node tests/evaluation-lab.e2e.mjs
```

The optional local fixture root is restricted to that exact isolated directory.
Without it, the existing disposable Docker API must be named
`devdocs-phase8-browser`. Both variants create an intact-upload fixture for
snapshot migration; neither fixture performs real embedding/indexing. Catalog,
exports, snapshots, migration and versioned BM25 use the real isolated API;
model/verification answers and live vector diagnostics are controlled fixtures.
All seven routes are checked at 768?1024 and 390?800 without page overflow.

## Serve a production build locally

`npm.cmd run build` generates `dist/`. To inspect it locally, run `npm.cmd run preview -- --host localhost --port 5173 --strictPort` with the development server stopped. For another static server, serve the assets from `dist/` and configure its BrowserRouter fallback to return `index.html` for frontend routes such as `/documents` and `/chat`. Preserve normal asset handling and API routes. Set the API URL before building, and allow the static server's exact origin in the backend CORS settings.
