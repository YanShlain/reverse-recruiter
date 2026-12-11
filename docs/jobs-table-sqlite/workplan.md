WORKPLAN: Jobs table columns, filters, exclusions and SQLite storage (existing repo: api at the repo root, web in frontend/)

## Tasks

### Task: tests
Written first, then locked. Source of truth: `design.md` Acceptance Scenarios, Performance SLA,
User Flows, API Contract, Failure Modes. Python tests use the repo fixtures in `tests/conftest.py`
(`client`, per-test `DATA_DIR` = `tmp_path`, `reset_dependencies()` around each test). Read SQLite
state by opening `settings.data_dir / "reverse_recruiter.db"` with `sqlite3` directly (close the
connection). All Python commands run from the repo root.

1. `tests/unit/test_sqlite_store.py` (new): `SqliteStore` on `tmp_path`. Schema has the five tables
   and constraints (design Data Model); upsert and uniqueness per table (scenarios 1, 26, 37, 40);
   composite key in `applications` (scenario 27); `company_key` normalization (scenario 25);
   restart persistence via a second `SqliteStore` on the same file (scenario 39).
   `test_risk_fm4_concurrent_upserts_same_key` (threads), `test_risk_fm8_hostile_text_stored_verbatim`
   (store level), `test_perf_upsert_100_positions_into_50k` (SLA).
2. `tests/integration/test_api_exclusions.py` (new; one file per router): scenarios 2-4, 20, 21, 24, 25.
   `test_risk_fm1_double_click_company_x`, `test_risk_fm2_case_and_spaces`,
   `test_risk_fm8_hostile_text_via_api`, `test_risk_fm9_invalid_input_422`,
   `test_risk_fm10_excluded_id_never_fetched` (counting wrapper on `MockLinkedInGateway.get_job_details`,
   NDJSON `start.total` = 4), `test_risk_fm11_excluded_company_hidden_but_stored`,
   `test_risk_fm14_locked_db_503` (monkeypatch `backend.infrastructure.sqlite.store.BUSY_TIMEOUT_S` = 0.2),
   `test_perf_exclusion_endpoints_p95` (SLA).
3. `tests/unit/test_search_exclusions.py` (new): `SearchService` with a stub or mock gateway, a real
   `SqliteStore` on `tmp_path` and the in-memory job store style already used in
   `tests/unit/test_search_speed_and_errors.py`. Scenario 22, `test_risk_fm3_same_id_twice_one_row`,
   `test_risk_fm12_exclusion_during_stream` (`iter_chunks(run, chunk_size=1)`).
4. `tests/integration/test_api_applications.py` (new): scenarios 5, 6, 27-29.
   `test_risk_fm5_repeat_status_updates_date`, `test_risk_fm6_lifecycle_not_written`,
   `test_risk_fm7_apply_with_existing_stage_writes_nothing`,
   `test_risk_fm23_legacy_pipeline_job_gets_application_row` (writes `pipeline_jobs.json` directly).
5. `tests/integration/test_api_last_search.py` (new): scenarios 7, 8, 23, 35 (API part); a 422
   search body is not stored. `test_risk_fm13_restart_keeps_everything` (`reset_dependencies()` + a
   new `TestClient(app)` on the same `DATA_DIR`), `test_risk_fm15_corrupt_last_search_is_null`,
   `test_risk_fm18_saved_search_endpoints_gone` (writes `saved_searches.json`; 404s; health 200;
   file unchanged).
6. Existing pytest files, edits only where the removed feature or a changed signature forces it:
   - delete `tests/integration/test_api_saved_search.py`;
   - remove the saved-search tests: `tests/integration/test_api_search.py::test_api_saved_search_run_rows_carry_growth`;
     in `tests/integration/test_api_search_filters.py`: `test_example_saved_search_round_trip`,
     `test_edge_saved_search_invalid_filters_rejected_and_not_stored`, `_write_saved`,
     `test_risk_fm3_old_saved_search_runs_with_defaults`, `test_risk_fm4_corrupt_saved_filters_give_422`
     (and imports they orphan); in `tests/integration/test_api_search_stream.py`:
     `test_example_saved_search_streams`, `test_edge_missing_saved_search_is_an_http_error_not_a_stream`
     (fix the module docstring); `tests/integration/test_api_search_warnings.py::test_saved_search_stream_carries_warnings`;
   - constructor calls: `SearchService(store, None|no_saved_searches, ...)` →
     `SearchService(store, SqliteStore(tmp_path_or_settings.data_dir / DB_FILE), ...)` in
     `tests/unit/test_growth_refetch.py:64`, `tests/unit/test_search_filtering.py:57`,
     `tests/unit/test_search_speed_and_errors.py:216,232`; `PipelineService(store)` →
     `PipelineService(store, SqliteStore(...))` in those files and `tests/unit/test_pipeline_service.py:46`.
     No assertion changes.
7. Playwright (`frontend/e2e/`, mock mode):
   - `fixtures.ts` (new): `export const test = base.extend(...)` overriding `page` so that
     `/\/api\/v1\/search\/last$/` (GET) is fulfilled with `null` (200, `application/json`); re-export `expect`.
   - switch the import to `./fixtures` in `growth-column.test.ts`, `results-table.test.ts`,
     `search-filters.test.ts`, `search-warning.test.ts`, `top-applicant.test.ts` (design Trap 36).
   - `results-table.test.ts`: the Employees / Company size test becomes "Employees column shows the
     LinkedIn count; Company size and Salary are gone" (scenario 10, FR-1).
   - `growth-column.test.ts` old-order test: keep writing `OLD_SAVED_ORDER`, expect the shown keys to
     equal it minus `company_size` and `salary` (FM-19).
   - delete `saved-search.test.ts`; remove any save-search assertions elsewhere.
   - `jobs-table.test.ts` (new): scenarios 9-15, 17-19, 30-34 and FM-8 (UI part), FM-16, FM-17,
     FM-20, FM-21, FM-22, `perf: filtering 500 rows`. X tests use stubbed NDJSON rows with companies
     and ids that never occur in mock data (e.g. "E2E Excl Co", id `e2e-1`), so real exclusions never
     touch mock companies. Title each test with its scenario or FM id.
   - `last-search.test.ts` (new; imports from `@playwright/test`, not the fixture): scenario 16 and
     Flow 1 (form filled after reload; checks every field including both checkboxes).
8. Do not weaken any remaining test. `tests/conftest.py` unchanged.

### Task: api
Python/FastAPI, service folder = repo root, package `backend/`. Design sections: Contract,
Constraints, API Contract, Data Model, Invariants, Security, Failure Modes.
1. `backend/domain/exclusions.py` (new): `company_key(company: str) -> str` = `company.strip().lower()` (FM-2).
2. `backend/infrastructure/sqlite/__init__.py`, `backend/infrastructure/sqlite/store.py` (new):
   `DB_FILE`, `BUSY_TIMEOUT_S`, schema SQL, `SqliteStore` exactly as in design Data Model:
   per-operation connection, `with conn:` transaction, `?` parameters only, upserts as listed
   (FM-1, FM-3, FM-4, FM-5, FM-8, FM-13). Read the module global `BUSY_TIMEOUT_S` at each connect
   (not as a default argument) so tests can monkeypatch it (FM-14). Close every connection
   (`contextlib.closing`) so Windows can delete per-test temp folders.
3. `backend/domain/repositories.py`: add `ISearchStore`, `IApplicationStore`; delete
   `ISavedSearchStore` and the `SavedSearch` import.
4. `backend/domain/entities.py`: delete `SavedSearch` (`entities.py:95`).
5. `backend/services/search_service.py`: constructor slot 2 becomes `store: ISearchStore`
   (replacing `saved_store`); `start` drops ids in `excluded_position_ids()` before building the
   `SearchRun` (FM-10); `iter_chunks` calls `upsert_positions(batch)` once per chunk, then reads both
   exclusion sets and filters `shown` by `company_key(j.company)` and `job_id` before
   `merge_search_snapshot` (FM-11, FM-12); delete `run_saved`, `saved_filters` and imports they
   orphan (`ValidationError`, `SearchFilters` if unused).
6. `backend/services/pipeline_service.py`: constructor `PipelineService(job_store, applications: IApplicationStore)`;
   `mark_in_progress` calls `record_status(job_id, company, position, "applied", now)` only when it
   set the stage; `update` calls `record_status` when `progress_stage is not None`; both after
   `upsert_pipeline` (FR-8, FM-5, FM-6, FM-7, FM-23).
7. Delete `backend/services/saved_search_service.py` and `backend/infrastructure/json/saved_search_store.py`.
8. `backend/api/dependencies.py`: add `get_sqlite_store()` (`lru_cache`,
   `SqliteStore(get_data_dir() / DB_FILE)`), pass it to `PipelineService` and `SearchService`;
   remove `get_saved_search_store` and `get_saved_search_service`; `reset_dependencies()` clears
   `get_sqlite_store`.
9. `backend/api/models.py`: add `ExcludeCompanyRequest`, `ExcludePositionRequest`,
   `ExcludeCompanyResponse`, `ExcludePositionResponse` with the limits in design Security (FM-9);
   delete `SavedSearchCreateRequest`.
10. `backend/api/routers/exclusions.py` (new, prefix `/exclusions`): the two POST endpoints;
    `sqlite3.OperationalError` → 503 `storage_unavailable` (FM-14). Register in `backend/main.py`.
11. `backend/api/routers/search.py`: in `run_search` save the last search right after validation
    (before `_stream` / `svc.run_search`); add `GET /last` (validate with `SearchRequest`, `null` on
    any failure, FM-15); delete the three saved-search routes and orphaned imports (FM-18).
12. Docs: `README.md` endpoint table and saved-search text (`README.md:187-189`, `:199`, `:226-238`)
    replaced by `GET /search/last` and a new "Exclusions" section with curl examples; one sentence
    that `DATA_DIR/reverse_recruiter.db` holds the five tables. `CLAUDE.md`: endpoint list,
    "Persisted data" row (SQLite file and `infrastructure/sqlite/`), the `SearchService` /
    `PipelineService` / saved-search notes; keep the existing `## Job: jobs-table-sqlite` section.
13. No Dockerfile, `docker-compose.yml`, `pyproject.toml` or `uv.lock` change (design Deployment).

### Task: web
React/Vite in `frontend/`. Design sections: Contract, Constraints, User Flows, API Contract.
1. `frontend/src/api/client.ts`: remove `SavedSearch`, `runSavedStream`, `listSaved`, `saveSearch`,
   `runSaved`; add `getLastSearch(): Promise<LastSearch | null>` (`GET /search/last`),
   `excludeCompany(company)`, `excludePosition({position_id, company, position})` and the response types.
2. `frontend/src/components/JobTable.tsx`:
   - remove the `company_size` and `salary` columns (FR-1); `loadOrder` already drops unknown keys (FM-19);
   - `Column` gains `filter?: "text" | "number"` (text = displayed value for "contains"; number =
     the existing `sortValue`) and `cellClass?: (row) => string | undefined`;
   - filter row (`data-testid="filter-row"`) with the controls, names and test ids of design Flow 3;
     filter state in `JobTable`; `filteredRows` in `useMemo` before sorting; literal
     `toLowerCase().includes`; numeric bounds inclusive, null fails a set bound, `NaN` ignored (FM-22);
     stop pointer/drag events from the filter inputs reaching the header;
   - `cellClass` for Score (`> 70` good, `< 50` bad, null none) and Growth (`> 20` good) (FM-16, FM-17);
   - optional props `onExcludeCompany?(row)`, `onExcludePosition?(row)`; when given, render the X
     buttons of Flows 4 and 5 (text "X", exact accessible names, test ids, titles, disabled while pending);
   - select-all acts on the visible rows (FM-20).
3. `frontend/src/pages/SearchPage.tsx`: remove `savedQuery`, `saveMutation`, the "Save search"
   button, the save success/error lines and the "Saved:" list (`SearchPage.tsx:62-65`, `124-128`,
   `169-170`, `253`, `263-278`); load the last search once on mount and fill the form (Flow 1);
   exclusion handlers: call the API; on success remove rows (company key or `job_id`) from `rows`
   and `selected`; on failure `setError(message)` (Flows 4-5, FM-20, FM-21).
4. `frontend/src/index.css`: add `.hl-good`, `.hl-bad` (exact colors in Constraints), filter-row and
   X-button styles; remove `.saved-list button` (`index.css:154`).
5. `frontend/playwright.config.ts`: `reuseExistingServer: !process.env.CI` on both web servers.
6. `npm run build` passes. Playwright specs are owned by the tests task; this task makes them pass.

## File ownership

| path or folder | owning task |
|---|---|
| `tests/unit/test_sqlite_store.py`, `tests/unit/test_search_exclusions.py` (new) | tests |
| `tests/integration/test_api_exclusions.py`, `test_api_applications.py`, `test_api_last_search.py` (new) | tests |
| `tests/integration/test_api_saved_search.py` (delete) | tests |
| `tests/integration/test_api_search.py`, `test_api_search_filters.py`, `test_api_search_stream.py`, `test_api_search_warnings.py` (remove saved-search tests only) | tests |
| `tests/unit/test_growth_refetch.py`, `test_search_filtering.py`, `test_search_speed_and_errors.py`, `test_pipeline_service.py` (constructor calls only) | tests |
| `frontend/e2e/fixtures.ts`, `jobs-table.test.ts`, `last-search.test.ts` (new) | tests |
| `frontend/e2e/growth-column.test.ts`, `results-table.test.ts`, `search-filters.test.ts`, `search-warning.test.ts`, `top-applicant.test.ts` (edits listed in Task: tests) | tests |
| `frontend/e2e/saved-search.test.ts` (delete) | tests |
| `backend/domain/exclusions.py` (new), `backend/domain/repositories.py`, `backend/domain/entities.py` | api |
| `backend/infrastructure/sqlite/` (new) | api |
| `backend/infrastructure/json/saved_search_store.py` (delete) | api |
| `backend/services/search_service.py`, `backend/services/pipeline_service.py`, `backend/services/saved_search_service.py` (delete) | api |
| `backend/api/dependencies.py`, `backend/api/models.py`, `backend/api/routers/search.py`, `backend/api/routers/exclusions.py` (new), `backend/main.py` | api |
| `README.md`, `CLAUDE.md` (sections named in api step 12) | api |
| `frontend/src/api/client.ts`, `frontend/src/components/JobTable.tsx`, `frontend/src/pages/SearchPage.tsx`, `frontend/src/index.css` | web |
| `frontend/playwright.config.ts` (`reuseExistingServer` only) | web |
| `docs/jobs-table-sqlite/` | spec and explainer agents |
| `pyproject.toml`, `uv.lock`, `frontend/package.json`, `frontend/package-lock.json`, `Dockerfile`, `frontend/Dockerfile`, `docker-compose.yml`, `tests/conftest.py`, `tests/builder/`, `frontend/src/pages/PipelinePage.tsx`, `frontend/src/components/DetailsPanel.tsx`, `docs/jobs-table-storage/` | nobody (untouched) |

Untracked folders (`factory/`, `.claude/`, `.idea/`) are untouched.

## Interfaces

- tests → api (design Data Model, API Contract):
  `backend.infrastructure.sqlite.store.SqliteStore(path)` with the methods in Data Model; module
  constants `DB_FILE = "reverse_recruiter.db"`, `BUSY_TIMEOUT_S`; `backend.domain.exclusions.company_key`;
  `SearchService(job_store, store, gateway, scorer, pipeline)`; `PipelineService(job_store, applications)`;
  table and column names exactly as in Data Model; endpoints `POST /api/v1/exclusions/companies`,
  `POST /api/v1/exclusions/positions`, `GET /api/v1/search/last`; the 503 `storage_unavailable` body.
- web → api: the three endpoints above (design API Contract); `POST /search/` unchanged;
  `VITE_API_URL` unchanged.
- tests → web (design User Flows, Constraints): test ids `results-table`, `filter-row`,
  `filter-<key>`, `filter-<key>-min`, `filter-<key>-max`, `exclude-company`, `exclude-position`,
  `col-<key>`, `search-button`, `search-keywords`, `search-location`, `max-days`, `min-score`,
  `max-pages`, `work-onsite`, `work-hybrid`, `results-count`; accessible names `Filter <Label>`,
  `Min <Label>`, `Max <Label>`, `Exclude company <company>`, `Exclude position <position>`; button
  text "X", "Search", "Apply (N)"; classes `hl-good`, `hl-bad`, `.error`; exact CSS colors.
- Env vars unchanged: `DATA_DIR`, `MOCK_MCP`, `VITE_API_URL`. Ports unchanged: backend 8000, frontend 5173.

## Order

1. tests task first; then the tests are locked.
2. api and web run in parallel against design.md (web relies only on the API Contract).
3. Merge, then the gate (`docs/jobs-table-sqlite/checks.json`): api from the repo root
   (`uv sync --extra dev`, `uv run pytest -q`, smoke `GET /api/v1/health`); web from `frontend/`
   (`npm ci`, `npm run build`, `npx playwright install chromium`, `npm test`; Playwright starts both
   servers itself).

## Done criteria

- tests: new files collect once api is merged; every FM has a test: pytest `test_risk_fm<n>_*` for
  FM-1..FM-15, FM-18, FM-23; Playwright tests titled with FM-8 (UI), FM-16, FM-17, FM-19, FM-20,
  FM-21, FM-22; perf tests named in design Performance SLA; saved-search tests removed; no other
  assertion changed.
- api: `uv run pytest -q` from the repo root passes entirely (new and existing); smoke
  `GET /api/v1/health` 200 in mock mode; `test_perf_*` within budget; README and CLAUDE.md updated;
  no saved-search code left (`grep -ri saved_search backend` is empty).
- web: `npm ci` and `npm run build` succeed; `npm test` passes all `frontend/e2e/` specs (new
  `jobs-table`, `last-search`, and the existing `growth-column`, `results-table`, `search-filters`,
  `search-warning`, `top-applicant`).
- Gate: every step in `docs/jobs-table-sqlite/checks.json` green.
