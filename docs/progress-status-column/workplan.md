WORKPLAN: Progress stage as the Status column, position link, favicon (existing repo: backend at the repo root, frontend in frontend/)

## Tasks

### Task: tests
Written first, then locked. Source of truth: `design.md` Acceptance Scenarios, Performance SLA,
User Flows, API Contract, Data Model, Failure Modes. Python tests use the repo fixtures in
`tests/conftest.py` (`client`, per-test `DATA_DIR` = `tmp_path`, `reset_dependencies()` around each
test). Read SQLite state by opening `settings.data_dir / "reverse_recruiter.db"` with `sqlite3`
directly (close the connection). Python commands run from the repo root. Title or name every test
with its scenario or FM id. Updated tests keep their intent (NFR-3): a test that used Apply or a
lifecycle value only to put a job into some state now uses `PATCH {"progress_stage": ...}`.

1. `tests/conftest.py`: replace the fixture `in_progress_job_id` (`:42-47`, uses `POST /apply`) with
   `staged_job_id` (first search id, `PATCH /api/v1/pipeline/<id> {"progress_stage":"applied"}`,
   asserts 200). Update its users.
2. `tests/unit/test_sqlite_store.py`:
   - `test_edge_applications_status_check_rejects_lifecycle_states` (`:138`): the refused list
     becomes `("in_progress", "submitted", "skipped", "Rejected", "")`; add
     `test_edge_applications_check_accepts_rejected` (scenario 17, FR-2).
   - new: `test_risk_fm1_old_check_migrated_rows_kept` (writes the pre-job schema SQL into a file
     first), `test_risk_fm2_concurrent_migration` (4 threads + `threading.Barrier`),
     `test_risk_fm5_equal_timestamps_latest_is_last_inserted`, `test_edge_latest_stages_*`
     (empty table → `{}`; scenario 24 at store level), `test_perf_latest_stages_5000_rows`.
3. `tests/integration/test_api_pipeline.py` (one file per router): rewrite the lifecycle/confirm
   tests (`test_list_pipeline_by_lifecycle`, `test_confirm_skipped`, `test_apply_unknown_job_returns_404`)
   for the new contract. Scenarios 1-3, 17-19, 24, 26, 27. `test_risk_fm3_old_json_lifecycle_ignored_and_dropped`,
   `test_risk_fm4_reset_stage_is_latest`, `test_risk_fm6_legacy_and_stale_json_stage`,
   `test_risk_fm7_rejected_written_to_both_stores`, `test_risk_fm11_removed_endpoints`,
   `test_risk_fm12_invalid_and_removed_fields`, `test_risk_fm17_locked_db_patch_503` (monkeypatch
   `backend.infrastructure.sqlite.store.BUSY_TIMEOUT_S` = 0.2), `test_perf_pipeline_list_600_jobs`.
4. `tests/integration/test_api_search_pipeline.py` (it already covers search → pipeline):
   scenarios 4, 5, 28; `test_risk_fm8_rejected_never_in_search` (JSON and NDJSON),
   `test_risk_fm10_unrejected_job_returns`.
5. `tests/unit/test_search_rejected.py` (new): `SearchService` with the mock gateway, a real
   `SqliteStore` on `tmp_path` and the in-memory job store style of
   `tests/unit/test_search_speed_and_errors.py`: `test_risk_fm9_rejected_during_stream`
   (`iter_chunks(run, chunk_size=1)`).
6. Existing pytest files, edits only where the removed feature forces it:
   - delete `tests/unit/test_submitted_migration.py` and `tests/integration/test_api_applied_status.py`
     (both assert only removed behavior: the `submitted` alias, lifecycle `applied`, dimming,
     `include_rejected`); their still-valid intent (an unknown value is 422, not 500) moves into
     `test_risk_fm12_*`.
   - `tests/unit/test_pipeline_service.py`: remove `test_mark_in_progress_sets_lifecycle`,
     `test_confirm_applied`, `test_confirm_with_the_old_submitted_action_applies`; rewrite
     `test_update_rejected` as stage `rejected`; the in-memory fakes implement `list_with_stage`
     and `latest_stages` (design Data Model).
   - `tests/integration/test_api_applications.py`: remove `test_example_apply_writes_applied_row`,
     `test_edge_apply_on_screening_job_adds_no_applied_row`, `test_risk_fm6_lifecycle_not_written`,
     `test_risk_fm7_apply_with_existing_stage_writes_nothing`; `_apply` callers use PATCH;
     `test_edge_every_progress_stage_is_recorded` covers 7 stages; `test_api_apply_and_patch_responses_unchanged`
     keeps only the PATCH part.
   - `tests/integration/test_api_search.py` (`:98-111`, `:137-139`, `:196-253`),
     `tests/integration/test_api_search_filters.py` (`:214-222`, `:233-236`),
     `tests/integration/test_api_last_search.py` (`:122`), `tests/integration/test_api_search_pipeline.py`
     (`:1-28`), `tests/unit/test_growth_refetch.py` (`:74`, `:104`, `:148`): replace Apply /
     `lifecycle_status` set-up and assertions with `progress_stage`; the response-shape test asserts
     `lifecycle_status` and `dimmed` are absent.
7. Playwright (`frontend/e2e/`, mock mode; design Traps 31, 32):
   - delete `applied-status.test.ts` (lifecycle dropdown, dimming, sub-tabs, Review queue).
   - `status-column.test.ts` (new): scenarios 9-13, 15, 16, 20, 21, 23; FM-15, FM-16;
     `perf: 100 rows with Status buttons`. Stubbed rows and stubbed `GET|PATCH /api/v1/pipeline/<id>`
     and `GET /api/v1/pipeline` only; ids never in mock data (e.g. `st-1`).
   - `position-link.test.ts` (new): scenario 11, 22; FM-13; LinkedIn routed to a stub
     (`context.route(/www\.linkedin\.com/, ...)`).
   - `favicon.test.ts` (new): scenario 7, FM-18 (`page.request.get("/favicon.svg")`).
   - `jobs-table.test.ts`: `HEADERS` without "URL"; `LIST_FILTERS` uses
     `["progress_stage", "Status"]`, no `url`; `stubRow` drops `lifecycle_status` and `dimmed`;
     remove the Apply assertions from scenario 9 and scenario 14 (the X behaviour stays) and delete
     scenario 34 / FM-20b (select-all); `positions()` reads `[data-testid=position-link]`; the
     Pipeline Flow 6 stub uses `progress_stage`; add scenario 8 (no checkbox, no `col-url`) and 14
     (no "Apply (N)", menu links).
   - `growth-column.test.ts`: `rowIds` / `rowFor` read the position link; Flow 3 opens the panel
     with the row's `status-button`; the FM-13/FM-19 test expects the saved order minus
     `company_size`, `salary`, `url`, `lifecycle_status`, with `progress_stage` present (FM-14).
   - `results-table.test.ts`: the Employees cell index loses the "+ 1 for the checkbox column";
     the panel test opens it with `status-button`.
8. Do not weaken any remaining test. Do not touch `tests/builder/`.

### Task: backend
Python/FastAPI, service folder = repo root, package `backend/`. Design sections: Contract,
Constraints, API Contract, Data Model, Invariants, Security, Failure Modes.
1. `backend/domain/enums.py`: delete `LifecycleState`, `LEGACY_SUBMITTED`; add
   `ProgressStage.REJECTED = "rejected"` last (FR-2, FR-3).
2. `backend/domain/entities.py`: delete `lifecycle_status` from `Job` and `PipelineJob` (FR-3, FM-3).
3. `backend/infrastructure/sqlite/store.py`: `rejected` in the `applications` CHECK; the one-
   transaction rebuild migration in `__init__` (design Data Model steps 1-4; FM-1, FM-2); add
   `latest_stages()` with the `ROW_NUMBER()` query (FM-4, FM-5). Keep `BUSY_TIMEOUT_S` read at
   connect time; close every connection.
4. `backend/domain/repositories.py`: `IJobStore.list_by_lifecycle` → `list_with_stage(stage_ids)`;
   `latest_stages()` on `ISearchStore` and `IApplicationStore`.
5. `backend/infrastructure/json/job_store.py`: delete `_rename_submitted` and its call; replace
   `list_by_lifecycle` with `list_with_stage`; drop the `lifecycle_status` copy in
   `merge_search_snapshot` (FR-13, FM-3).
6. `backend/services/pipeline_service.py`: delete `FINISHED_STATES`, `_CONFIRM`,
   `mark_in_progress`, `confirm`; `list_pipeline()` without arguments; `update(job_id, progress_stage=None)`
   records first, then saves JSON (FM-7, FM-17); one stage helper applied to every returned job
   (FM-4, FM-6).
7. `backend/services/search_service.py`: in `iter_chunks`, after `merge_search_snapshot`, apply
   `latest_stages()` and drop `rejected` jobs (FR-10, FM-8, FM-9, FM-10).
8. `backend/api/models.py`: delete `ApplyRequest`, `ApplyResponse`, `ConfirmRequest`; `JobRow`
   loses `lifecycle_status` and `dimmed`; `PipelineUpdateRequest` keeps only `progress_stage` (FM-12).
9. `backend/api/routers/search.py`: `_to_row` without `dimmed` / `lifecycle_status`.
10. `backend/api/routers/pipeline.py`: `GET ""` without query parameters; delete `POST /confirm`;
    PATCH passes only the stage and maps `sqlite3.OperationalError` to the 503 `storage_unavailable`
    body used in `exclusions.py` (FM-11, FM-17).
11. Delete `backend/api/routers/apply.py`; remove it from `backend/main.py` imports and
    `include_router` (FM-11).
12. Docs: `README.md` (`:252-262` Apply section, `:266-303` Pipeline table, list/confirm examples,
    lifecycle sentence, `:328-331` curl flow; one line advising a copy of `data/` before the first
    run) and `CLAUDE.md` (endpoint list, "UI pages" and "Opening job tabs" rows, the pipeline
    lifecycle paragraph; keep the job sections). Must reflect: no `/apply`, no `/pipeline/confirm`,
    stages incl. `rejected`, Status = latest stage, rejected hidden from search.
13. No change to `pyproject.toml`, `uv.lock`, `Dockerfile`, `docker-compose.yml`,
    `backend/api/dependencies.py`.

### Task: frontend
React/Vite in `frontend/`. Design sections: Contract, Constraints, User Flows, Security.
1. `frontend/public/favicon.svg` (new, suitcase; Constraints) and the `<link rel="icon" ...>` line
   in `frontend/index.html` `<head>` (FR-1, FM-18).
2. `frontend/src/api/client.ts`: `JobRow` loses `lifecycle_status`, `dimmed`; delete `apply`,
   `confirm`; `listPipeline()` takes no arguments and calls `GET /pipeline`.
3. `frontend/src/components/JobTable.tsx`:
   - Status column: key `progress_stage`, label "Status", render the `status-button` of Flow 2
     step 4 (`N/A` + `status-na` when null), `sortValue` = lower-cased stage or null,
     `filterText` = stage or `"N/A"` (FR-4, FR-5, FM-16);
   - Position column: link or text per Flow 2 step 3 with the `^https?://` test (FR-6, FM-13);
     the other contents of the cell unchanged;
   - delete the URL column (FR-7; `loadOrder` already drops unknown keys, FM-14);
   - delete the row and header checkboxes, `selected` / `onSelect` props, `toggle`, `toggleAll`,
     and the `dimmed` row class (Assumption 7);
   - rename the `onPositionClick` prop and action to `onStatusClick` (FR-8).
4. `frontend/src/components/DetailsPanel.tsx`: delete `STATUSES`, `updateStatus` and the Status
   select; `STAGES` gains `rejected`; Progress select gets `data-testid="details-progress"`,
   `value={job.progress_stage ?? ""}` and the disabled "— not set —" option when there is no stage
   (FR-9, FM-15).
5. `frontend/src/pages/SearchPage.tsx`: delete `applyMutation`, the "Apply (N)" button, `selected`
   state and the `openJobUrls` import; `dropRows` no longer touches a selection; rename
   `handlePositionClick` to `openDetails`, pass it as `onStatusClick`; the row refresh after a panel
   change copies only `progress_stage` (Flow 3 step 4).
6. `frontend/src/pages/PipelinePage.tsx`: one table (Flow 4): delete `FILTERS`, the sub-nav, the
   Review queue toolbar, `confirmMutation`, `applyMutation`, `markRejected`, the "Mark rejected"
   button, `selected`, `useSearchParams`/`Link` imports if unused; query key `["pipeline"]`,
   `api.listPipeline()`; Status click opens the panel.
7. `frontend/src/App.tsx`: nav links "Search" (`/`) and "Pipeline" (`/pipeline`); delete
   "Review queue".
8. Delete `frontend/src/utils/applyBatch.ts` (no other user).
9. `frontend/src/index.css`: add `.status-btn` (button reset, left-aligned, pointer) and
   `.status-na` (exact color and weight in Constraints); delete styles only the removed UI used
   (`.job-table tr.dimmed`, `.subnav`, `.review`) after a grep shows no other user.
10. `npm run build` passes. Playwright specs are owned by the tests task; this task makes them pass.

## File ownership

| path or folder | owning task |
|---|---|
| `tests/conftest.py` (fixture swap only) | tests |
| `tests/unit/test_sqlite_store.py`, `tests/unit/test_pipeline_service.py`, `tests/unit/test_growth_refetch.py`, `tests/unit/test_search_rejected.py` (new) | tests |
| `tests/unit/test_submitted_migration.py`, `tests/integration/test_api_applied_status.py` (delete) | tests |
| `tests/integration/test_api_pipeline.py`, `test_api_applications.py`, `test_api_search.py`, `test_api_search_filters.py`, `test_api_last_search.py`, `test_api_search_pipeline.py` | tests |
| `frontend/e2e/status-column.test.ts`, `position-link.test.ts`, `favicon.test.ts` (new) | tests |
| `frontend/e2e/applied-status.test.ts` (delete) | tests |
| `frontend/e2e/jobs-table.test.ts`, `growth-column.test.ts`, `results-table.test.ts` | tests |
| `backend/domain/enums.py`, `backend/domain/entities.py`, `backend/domain/repositories.py` | backend |
| `backend/infrastructure/sqlite/store.py`, `backend/infrastructure/json/job_store.py` | backend |
| `backend/services/pipeline_service.py`, `backend/services/search_service.py` | backend |
| `backend/api/models.py`, `backend/api/routers/search.py`, `backend/api/routers/pipeline.py`, `backend/api/routers/apply.py` (delete), `backend/main.py` | backend |
| `README.md`, `CLAUDE.md` (sections named in backend step 12) | backend |
| `frontend/index.html`, `frontend/public/favicon.svg` (new) | frontend |
| `frontend/src/api/client.ts`, `frontend/src/components/JobTable.tsx`, `frontend/src/components/DetailsPanel.tsx` | frontend |
| `frontend/src/pages/SearchPage.tsx`, `frontend/src/pages/PipelinePage.tsx`, `frontend/src/App.tsx`, `frontend/src/index.css`, `frontend/src/utils/applyBatch.ts` (delete) | frontend |
| `docs/progress-status-column/` | spec and explainer agents |
| `pyproject.toml`, `uv.lock`, `frontend/package.json`, `frontend/package-lock.json`, `frontend/playwright.config.ts`, `Dockerfile`, `frontend/Dockerfile`, `docker-compose.yml`, `backend/api/dependencies.py`, `backend/api/routers/exclusions.py`, `tests/builder/`, other `frontend/e2e/*.test.ts`, `frontend/e2e/fixtures.ts` | nobody (untouched) |

Untracked folders (`factory/`, `.claude/`, `.idea/`) are untouched.

## Interfaces

- tests → backend (design Data Model, API Contract):
  - `ProgressStage` values incl. `REJECTED = "rejected"`; no `LifecycleState` import exists.
  - `SqliteStore(path)`; `await store.latest_stages() -> dict[str, str]`;
    `record_status(position_id, company, position_name, status, changed_at)` unchanged;
    module constants `DB_FILE`, `BUSY_TIMEOUT_S`.
  - `IJobStore.list_with_stage(stage_ids: set[str]) -> list[PipelineJob]`,
    `get_by_job_id`, `upsert_pipeline`, `merge_search_snapshot` (unchanged signatures).
  - `PipelineService(job_store, applications)`: `list_pipeline()`, `get_details(job_id)`,
    `update(job_id, progress_stage=None)`, interview methods and `upsert_from_search` unchanged.
  - `SearchService(job_store, store, gateway, scorer, pipeline)` unchanged; `store` also provides
    `latest_stages()`.
  - Endpoints and bodies in design API Contract: `GET /api/v1/pipeline` (no params),
    `GET|PATCH /api/v1/pipeline/{job_id}`, 404 `/apply`, 405 `/pipeline/confirm`, the 503
    `storage_unavailable` body.
- frontend → backend: `GET /pipeline`, `GET|PATCH /pipeline/{job_id}` (`{"progress_stage": ...}`),
  `POST /search/` rows without `lifecycle_status` / `dimmed` (design API Contract).
  `VITE_API_URL` unchanged.
- tests → frontend (design User Flows, Constraints): test ids `results-table`, `col-<key>`
  (`col-progress_stage`), `filter-btn-<key>`, `status-button`, `position-link`, `position-text`,
  `details-panel`, `details-progress`, `details-close`, `search-button`, `results-count`; class
  `status-na` with `rgb(108, 117, 125)` / 700; link attributes `target="_blank"`,
  `rel="noreferrer"`; option texts of the Progress select; nav link names "Search", "Pipeline";
  `link[rel="icon"][type="image/svg+xml"][href="/favicon.svg"]`.
- Env vars unchanged: `DATA_DIR`, `MOCK_MCP`, `VITE_API_URL`. Ports unchanged: backend 8000,
  frontend 5173.

## Order

1. tests task first; then the tests are locked.
2. backend and frontend run in parallel against design.md (the frontend relies only on the API
   Contract and User Flows).
3. Merge, then the gate (`docs/progress-status-column/checks.json`): backend from the repo root
   (`uv sync --extra dev`, `uv run pytest -q`, smoke `GET /api/v1/health`); frontend from
   `frontend/` (`npm ci`, `npm run build`, `npx playwright install chromium`, `npm test`;
   Playwright starts both servers itself).

## Done criteria

- tests: every FM has a test: pytest `test_risk_fm<n>_*` for FM-1..FM-12 and FM-17; Playwright
  tests titled with FM-13, FM-14, FM-15, FM-16, FM-18; perf tests named in design Performance SLA;
  the removed-behavior tests listed in step 6 and 7 are deleted or rewritten, no other assertion
  weakened.
- backend: `uv run pytest -q` from the repo root passes entirely; smoke `GET /api/v1/health` 200 in
  mock mode; `test_perf_*` within budget; `grep -rn "LifecycleState\|lifecycle_status\|FINISHED_STATES\|LEGACY_SUBMITTED" backend`
  is empty; `backend/api/routers/apply.py` gone; README and CLAUDE.md updated.
- frontend: `npm ci` and `npm run build` succeed; `npm test` passes all `frontend/e2e/` specs (new
  `status-column`, `position-link`, `favicon`, and the existing `jobs-table`, `growth-column`,
  `results-table`, `search-filters`, `search-warning`, `top-applicant`, `last-search`);
  `grep -rn "lifecycle_status\|applyBatch\|dimmed\|Review queue" frontend/src` is empty.
- Gate: every step in `docs/progress-status-column/checks.json` green.
