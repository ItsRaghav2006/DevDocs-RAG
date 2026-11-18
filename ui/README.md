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

With the Vite dev server still running on `http://localhost:5173`, run the Documents regression in a separate terminal from `ui/`:

```powershell
node tests/documents-loading.e2e.mjs
```

The regression uses headless Microsoft Edge and mocks API responses targeting the default `http://localhost:8000` base URL. It covers switching KBs with pending requests, uploading during the initial load, overlapping polling and refresh, and refresh after an error. The Windows Edge path is used by default. Set `EDGE_PATH` in the test command's environment when Edge is installed elsewhere. This check runs separately from the current GitHub Actions workflow.

## Serve a production build locally

`npm.cmd run build` generates `dist/`. To inspect it locally, run `npm.cmd run preview -- --host localhost --port 5173 --strictPort` with the development server stopped. For another static server, serve the assets from `dist/` and configure its BrowserRouter fallback to return `index.html` for frontend routes such as `/documents` and `/chat`. Preserve normal asset handling and API routes. Set the API URL before building, and allow the static server's exact origin in the backend CORS settings.
