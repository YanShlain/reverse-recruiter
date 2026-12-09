# Plan: company-growth

## Deliverable and layout
Existing repo, same two services: backend (`backend/`) and frontend (`frontend/`). Changes only:
- New `backend/domain/company_growth.py`: `parse_company_growth(text) -> float | None`, reading the "Company-wide / 2 year growth" block.
- `backend/domain/entities.py`: extend the company-size mixin with `headcount_growth_pct` and `fast_growing`, derived from `description`.
- `backend/config.py`: `FAST_GROWING_THRESHOLD_PCT` (default 30).
- `backend/infrastructure/linkedin_mcp/gateway.py`: mock jobs get growth values (one fast-growing, one null).
- `backend/services/search_service.py`: `_cached_details` returns None (so details are refetched) when the stored description has no insights block (FR-12).
- `backend/api/models.py`, `backend/api/routers/search.py`: add the fields to `JobRow` and its mapping (and the pipeline row mapping if separate).
- `frontend/src/api/client.ts`, `components/JobTable.tsx`, `components/DetailsPanel.tsx`.
- Tests: `tests/unit/`, `tests/integration/test_api_search.py`, `frontend/e2e/`.
- Docs: `README.md`, `CLAUDE.md`.

## Architecture
No new component or store. The only extra network calls are the approved refetch of stored jobs that lack the insights block (they are refetched when a search returns them; pipeline state is kept by the existing merge). The growth figure is already in the job text from mcp-server-linkedin (Premium account). Like company_size, it is parsed from `description` when a Job/PipelineJob is built, so it flows through search, `pipeline_jobs.json` and the API untouched. `fast_growing` is computed against the configured threshold. Non-Premium text gives null.

## Build order and tests
1. Parser + unit tests (real block from the live pages, negatives, upsell, Engineering growth ignored, free-text percent ignored, out-of-range).
2. Entity fields, config threshold, tests for the threshold and for loading old stored jobs without the keys.
2b. Refetch in `_cached_details` + unit tests: no block refetched, block reused, status/interviews kept after refetch.
3. Mock data, `JobRow`, integration test: mock search returns a fast-growing row and a null row.
4. Frontend types, Growth column (sort, nulls last, tag), DetailsPanel, saved column order compatibility.
5. Playwright check (mock mode): column renders, tag appears, sort works, old saved order still shows the column.
6. README and CLAUDE.md. Risk tests: parse failure leaves null, saved localStorage order without the new column.

## How it will be run
Unchanged: `uv run pytest`; in `frontend/`: `npm run build`, `npm test`. Manual: `MOCK_MCP=true` backend + `npm run dev`. Env var to set: only optional `FAST_GROWING_THRESHOLD_PCT`. No SyncGTM variables.

## Out of scope
SyncGTM, company_growth.json cache, function-level growth (Engineering), tenure, total employees, company URL storage, filtering or scoring by growth, the string-instead-of-dict MCP observation, committing (the user reviews first).

## Skipped
- Containers/Docker changes: nothing new to run; approved by the user (defaults accepted, local repo flow). Docker compose untouched.
- Growth filter in the search form: not asked; not in this job (out of scope, can be a later request).
- 12-month figure: not available in the page text; the UI shows 2-year growth.
