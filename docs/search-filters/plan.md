# Plan: search filters

## Deliverable and layout
Existing services stay in place: `api` at the repo root (`backend/`), `web` in `frontend/`.

Files that change:
- `backend/api/models.py`: `SearchRequest` gets `max_days_old` (default 7), `min_match_score` (default 60), `work_type` as a list of on-site/hybrid, `max_pages` bounded 1-5.
- `backend/api/routers/search.py`: pass the new filters to the service.
- `backend/services/search_service.py`: map days to the MCP date bucket; after scoring, drop jobs older than N days or below the min score (still stored in the pipeline); sort results by parsed published age (newest first), then match score descending; unparsable age goes last.
- `backend/infrastructure/linkedin_mcp/gateway.py`: forward only MCP-supported, validated keys.
- `frontend/src/pages/SearchPage.tsx`, `frontend/src/api/client.ts`: inputs for days, min score, work type (two checkboxes), max pages; all included in Save search and in re-running a saved search.
- New tests in `tests/unit`, `tests/integration`, and Playwright specs plus config in `frontend/` (adds `@playwright/test`).

## Architecture
Form -> `POST /api/v1/search` -> `SearchService.run_search` -> MCP `search_jobs` (text, location, date bucket, work type, max pages) -> details -> score -> filter by days and min score -> merge into pipeline -> response. Saved searches already store a filters dict, so they carry the new fields; old ones fall back to defaults. Storage stays JSON files (existing).

## Build order and tests
1. Backend: validation, filter and sort logic with unit tests (422 on bad values, "N days ago" parsing, unscored or unparsable jobs, boundaries, age-then-score ordering with ties and unknown ages).
2. Backend: integration tests via `client`, including saved-search round trip and old saved searches.
3. Frontend: inputs and wiring; `npm run build`.
4. Playwright UI tests in mock mode: fill filters, check the request payload and results, save and re-run a search.
5. Process: backend and frontend tracks run as parallel sub-agents in separate git worktrees; merge both into `dev`; then run `uv run pytest`, `npm run build`, and Playwright on `dev`.
Risk tests: invalid or hostile values never reach the MCP call; no-filter behavior unchanged apart from the new defaults.

## How it runs
Unchanged: `uv run uvicorn backend.main:app`, `npm run dev`, `docker compose up --build`, `uv run pytest`. Added: `npx playwright test` in `frontend/` with `MOCK_MCP=true`.

## Out of scope
Remote work type, other filters (job type, experience level, easy apply), user-selectable sorting, changing the 25-job cap, scorer changes, database migration, CI setup.
