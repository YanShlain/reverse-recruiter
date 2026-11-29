WORKPLAN: Search filters (existing repo: api at root, web in frontend/)

## Tasks

### Task: tests
Written first, then locked. Follows `design.md` Acceptance Scenarios and Failure Modes.
1. Mock data decision (design "Frontend details", last bullet): write the expected mock jobs (published, work type, enough variety for scores) into the unit tests as the contract the api task must meet.
2. `tests/unit/test_search_filters.py`: `SearchFilters` validation (scenarios 9, 10, 13, 14; FM-1, FM-6, FM-12).
3. `tests/unit/test_search_filtering.py`: age parser, filter and sort logic through `SearchService` with a fake gateway/scorer (scenarios 4, 7, 8, 11, 15, 16, 20-23; FM-2, FM-7, FM-8, FM-9, FM-14; assert the gateway args received).
4. `tests/integration/test_api_search_filters.py`: through `client` (scenarios 1-3, 5, 12, 17-19; FM-1, FM-3, FM-4, FM-5, FM-10). Includes the saved-search round trip and an old-format saved search written straight into `saved_searches.json`.
5. Name one `test_risk_*` per FM-n (FM-1 to FM-14 on the api side; FM-11, FM-13, FM-15 are covered by the Playwright tests below).
6. `frontend/e2e/search-filters.spec.ts` and `frontend/e2e/saved-search.spec.ts` (Playwright, mock mode): defaults shown (scenario 6), payload captured with `page.route`/`waitForRequest` after editing every filter, cleared fields send `null`, both checkboxes off sends `[]`, results order and hiding in mock mode, save then re-run, Search button disabled while loading (FM-11, FM-13).
7. Update `tests/conftest.py` only if needed, never weaken existing tests (fixtures stay valid through the mock data requirement).

### Task: api
Python/FastAPI at the repo root. Design sections: Constraints, API Contract, Invariants, Security.
1. New `backend/domain/search_filters.py`: `SearchFilters` (Constraints table; dedupe validator; `extra="ignore"`).
2. `backend/api/models.py`: `SearchRequest` extends `SearchFilters`, keeps `use_llm` and the pass-through fields, drops `date_posted` (FM-1, FM-6).
3. `backend/services/search_service.py`: pure helpers `parse_age_days`, `date_bucket`, `matches_work_type`; in `run_search` strip the filter-only keys, set `date_posted`, filter after the scoring loop (upsert stays before the filter, FM-5), sort by `(age unknown, age, -score)`, pass to `merge_search_snapshot` per FM-14. `run_saved` validates stored filters through `SearchFilters` (FM-3, FM-4) and raises `SearchServiceError(code="invalid_filters")`.
4. `backend/api/routers/search.py`: pass the validated filters to the service (replace `body.model_dump(exclude={"use_llm"})` by the allowlisted dump), validate `filters` in `save_search`, map `invalid_filters` to 422 in `run_saved` while keeping existing 404/401/503 behavior.
5. `backend/infrastructure/linkedin_mcp/gateway.py`: only change needed is the mock: `MockLinkedInGateway.get_job_details` returns varied `published` and `work_type` (per the tests task). The real `search_jobs` already strips `None` and forwards what it is given (FM-10 unchanged); check `scripts/mcp_list_search_tool.py` output only if a live server is available.
6. Update `CLAUDE.md` endpoint/filters paragraph for the new fields (only the sentence about search filters and the Search page).
7. Dockerfile and compose: no change; confirm `docker compose build backend` is not affected.

### Task: web
React/Vite in `frontend/`. Design sections: Constraints, API Contract, Deployment (frontend details).
1. `frontend/src/api/client.ts`: add `SearchFilters` interface; keep `request` helper as the only `fetch` caller.
2. `frontend/src/pages/SearchPage.tsx`: state and inputs with the test ids from the design; one `filters` object used by `runSearch` and `saveMutation`; empty numeric input sends `null`; button disabled while loading (FM-11, FM-13).
3. Minimal styling in the existing stylesheet only if the toolbar wraps badly (no restyle).
4. Add `@playwright/test` devDependency, `frontend/playwright.config.ts` (two `webServer` entries, fixed ports 8000/5173, `reuseExistingServer: false`, temp `DATA_DIR`, chromium only, `MOCK_MCP=true`), script `"test": "playwright test"`, and `.gitignore` entries for `test-results/` and `playwright-report/` (FM-15).
5. `npm run build` passes (type check). Playwright specs are owned by the tests task; this task makes them pass.
6. `frontend/Dockerfile`: only touch if `npm ci` now fails there; devDependencies must not break the image build.

## File ownership

| path or folder | owning task |
|---|---|
| `tests/` (unit, integration, `conftest.py`) | tests |
| `frontend/e2e/` | tests |
| `backend/domain/search_filters.py` (new) | api |
| `backend/api/models.py`, `backend/api/routers/search.py` | api |
| `backend/services/search_service.py` | api |
| `backend/infrastructure/linkedin_mcp/gateway.py` (mock part) | api |
| `CLAUDE.md` (search filters paragraph) | api |
| `frontend/src/api/client.ts`, `frontend/src/pages/SearchPage.tsx`, `frontend/src/styles*` (if needed) | web |
| `frontend/package.json`, `frontend/package-lock.json`, `frontend/playwright.config.ts`, `frontend/.gitignore` / root `.gitignore` entries | web |
| `frontend/Dockerfile`, `docker-compose.yml`, `Dockerfile` | web (only if broken; otherwise untouched) |
| `docs/search-filters/` | the spec and explainer agents |

Existing untracked files (`factory/`, `scripts/search_result.json`, etc.) are untouched.

## Interfaces

- web to api: `POST /api/v1/search/` body and `POST /api/v1/search/saved` body with `max_days_old`, `min_match_score`, `work_type`, `max_pages`, `keywords`, `location`, `use_llm` (design: API Contract, Constraints). Saved run: `POST /api/v1/search/saved/{id}/run?use_llm=`.
- tests to api: mock data contract (design: Frontend details, last bullet) and error codes `invalid_filters` (422).
- tests to web: UI test ids `search-keywords`, `search-location`, `max-days`, `min-score`, `work-onsite`, `work-hybrid`, `max-pages`, `search-button`, `save-search-button`, `results-table`.
- Playwright config (web) starts the backend: port 8000, `MOCK_MCP=true`, `DATA_DIR` temp folder; the frontend reaches it through the existing `VITE_API_URL` default (`frontend/src/api/client.ts`; the web builder confirms the default points at `http://localhost:8000/api/v1`, else sets it in the config's `webServer.env`).
- Env vars: none new.

## Order

1. tests task first, then lock the tests.
2. api and web tasks run in parallel against design.md (own git worktrees, merged into `dev`).
3. On `dev` after merge: `uv run pytest`, `npm run build`, `npm test` (Playwright).

## Done criteria

- tests: files exist, collect without import errors once the api task is merged, and every FM-n has a `test_risk_*` (api side) or a Playwright test (FM-11, FM-13, FM-15).
- api: `uv run pytest` passes entirely (new `test_search_filters*`, `test_api_search_filters`, all `test_risk_*`, and the pre-existing tests unchanged); smoke: `GET /api/v1/health` returns 200 in mock mode.
- web: `npm ci` and `npm run build` succeed; `npx playwright install chromium` then `npm test` passes in mock mode (all `e2e/` specs).
- Gate (`checks.json`): api steps `uv sync`, `pytest`, smoke; web steps `npm ci`, `build`, `playwright install`, `test`.
