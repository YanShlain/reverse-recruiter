WORKPLAN: Status date column, Applied/Rejected styling and row numbers

## Tasks

### Task: tests
Written first and locked. Only edits or adds tests; never weakens an assertion except where noted.
1. `tests/unit/test_sqlite_store.py` (existing): add tests for `latest_status_dates()`: latest row wins by date then rowid; empty without rows; date and stage from the same row when insert order differs from date order (FM-1, scenarios 17, 18); stage re-set (FM-3). Prefix `test_risk_`.
2. `tests/unit/test_pipeline_service.py` (existing): date set from `applications`; JSON-only stage gives null date even when the JSON record carries a `status_changed_at` (FM-2, scenario 19).
3. `tests/integration/test_api_pipeline.py` (existing): `GET /pipeline`, `GET /pipeline/{id}`, `PATCH` return `status_changed_at` (scenarios 1, 9, 10); 500-job p95 under 300 ms (FM-12, Performance SLA). If the search router has an integration test, add one asserting search rows carry the field (`tests/integration/test_api_search.py`).
4. `frontend/e2e/status-column.test.ts` (existing): update the Applied expectation to weight 400 and not green, add Rejected rgb(73, 80, 87) bold, keep every other stage assertion (FM-13). Add `frontend/e2e/status-date-row-numbers.test.ts` (new): Date column only on Pipeline (FM-10), format `14 Dec 2026` and "—" (scenarios 2, 10), local-date boundary with `timezoneId` (FM-5), bad dates (FM-4), Date sort newest first then oldest then cleared and the `Filter Date` list (scenarios 7, 22), numbers in both tables, fixed after sort and filter (FM-6), `#` not sortable, filterable or draggable (FM-11), second search renumbers (FM-7a), tab switch keeps numbers (FM-7b), rejected drop closes gaps (FM-8), old saved column order (FM-9). Stub rows by route as `status-column.test.ts` does (trap 31 there: the e2e backend shares one `DATA_DIR`).
5. Name each risk test `test_risk_fm<n>_...` (python) or `FM-<n>` in the title (Playwright).

### Task: backend
Files: see File ownership. Build order:
1. `backend/domain/entities.py`: `status_changed_at: str | None = None` on `Job` and `PipelineJob` (design: Contract).
2. `backend/domain/repositories.py`: `latest_status_dates` on `ISearchStore` and `IApplicationStore`.
3. `backend/infrastructure/sqlite/store.py`: `latest_status_dates()` next to `latest_stages()`, same window and ordering; `latest_stages()` untouched (Data Model; FM-1, FM-3).
4. `backend/services/pipeline_service.py`: `_with_stage` takes stages and dates and assigns the date unconditionally; `_shown` and `list_pipeline` read both once (Invariants 24, 25; FM-2).
5. `backend/services/search_service.py` (~194): set `status_changed_at` from `latest_status_dates()` beside the stage override.
6. `backend/api/models.py` `JobRow` and `backend/api/routers/search.py` `_to_row`: add the field (API Contract).
7. Run `uv run pytest`; every existing test stays green (NFR-6). Update `CLAUDE.md` is not this task's job.

### Task: frontend
Build order:
1. `frontend/src/api/client.ts`: `status_changed_at?: string | null` on `JobRow`.
2. `frontend/src/index.css`: `.status-applied { font-weight: 400; color: inherit; }`, `.status-rejected { font-weight: 700; color: #495057; }` (Constraints; FM-13).
3. `frontend/src/components/JobTable.tsx`:
   - Status button class: `applied` -> `status-btn status-applied`, `rejected` -> `status-btn status-rejected`, other stage `status-stage`, none `status-na`.
   - New `formatStatusDate(iso)` with a fixed month array and local `getDate/getMonth/getFullYear`; invalid or null -> "—" (FM-4, FM-5).
   - New column `status_changed_at`, label "Date", after Status; `render` the formatted date; `sortValue` = `Date.parse` result or null (NaN -> null); `filter: "list"`, `filterText` = formatted date or "—". Optional `firstDir: "desc"` on `Column`; `nextSort` gets an optional fourth argument `firstDir` (default "asc", so existing callers and tests behave the same) and the header click passes it. Menu sort labels for this column read "oldest → newest" / "newest → oldest" (User Flows).
   - New prop `showDate?: boolean`; displayed columns = `order` minus the date column when `showDate` is false (FM-10, FM-9). `loadOrder` already inserts missing keys at their default spot.
   - Row numbers: `useMemo` `Map<job_id, index + 1>` from the `rows` prop; fixed first `<th data-testid="col-row_number">#</th>` (no draggable, no sort, no funnel) and `<td data-testid="row-number">` per body row, outside `COLUMNS` and `order` (FR-6, FR-7; FM-6, FM-11).
4. `frontend/src/pages/PipelinePage.tsx`: `<JobTable ... showDate />`. `SearchPage.tsx` and `SearchContext.tsx` are not edited (numbers derive from `rows`; design: Contract).
5. `npm run build` passes (type check) and `npm test` passes with the tests task's specs.

## File ownership

| Path | Owning task |
|---|---|
| `tests/unit/test_sqlite_store.py`, `tests/unit/test_pipeline_service.py`, `tests/integration/test_api_pipeline.py`, `tests/integration/test_api_search.py` (if present), any new `tests/**` file | tests |
| `frontend/e2e/status-column.test.ts`, `frontend/e2e/status-date-row-numbers.test.ts` (new), other `frontend/e2e/*` only if a row-count or column-position assertion needs the `#` column | tests |
| `backend/domain/entities.py`, `backend/domain/repositories.py` | backend |
| `backend/infrastructure/sqlite/store.py` | backend |
| `backend/services/pipeline_service.py`, `backend/services/search_service.py` | backend |
| `backend/api/models.py`, `backend/api/routers/search.py` | backend |
| `frontend/src/api/client.ts`, `frontend/src/components/JobTable.tsx`, `frontend/src/pages/PipelinePage.tsx`, `frontend/src/index.css` | frontend |
| `CLAUDE.md` (a short job section), `docs/status-date-row-numbers/*` | explainer / spec author |
| `docker-compose.yml`, `Dockerfile*`, `backend/main.py`, `frontend/playwright.config.ts`, `SearchPage.tsx`, `SearchContext.tsx` | nobody (not changed) |

## Interfaces

- backend -> frontend: `status_changed_at: string | null` on `GET /pipeline`, `GET|PATCH /pipeline/{id}` and search rows (design.md, API Contract). ISO-8601 with offset; the frontend never parses it on the server side.
- tests -> both: exact texts and test ids from design.md User Flows (`#`, `col-row_number`, `row-number`, `Date`, `col-status_changed_at`, `filter-btn-status_changed_at`, `aria-label="Filter Date"`, "—", `status-button` classes `status-applied` / `status-rejected`).
- tests -> backend: store method name `latest_status_dates()` returning `dict[str, str]`; entity field `status_changed_at`.
- Environment: none new (`DATA_DIR`, `MOCK_MCP` as today).

## Order

1. tests (locked after writing).
2. backend and frontend in parallel against design.md; the frontend e2e specs stub the API by route, so neither waits for the other.
3. Gate: `checks.json`.

## Done criteria

- tests: every `test_risk_fm*` and Playwright `FM-n` test exists for FM-1 to FM-13 (FM-14 covered by existing busy-database behavior, asserted unchanged by the existing storage-busy test).
- backend: `uv sync --extra dev`, `uv run pytest -q` all green, including the new store, service and API tests and the 500-job p95 test; smoke `GET /api/v1/health` returns 200.
- frontend: `npm ci`, `npm run build` (type check) and `npm test` (full Playwright suite) green, including the updated `status-column.test.ts` and new `status-date-row-numbers.test.ts`.
- No existing test weakened; the Applied color assertion changes only as required by FR-4.
