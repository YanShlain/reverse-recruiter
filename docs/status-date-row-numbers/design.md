SPEC: Status date column, Applied/Rejected styling and row numbers

Existing repo (ReverseRecruiter), branch `feat/status-date-row-numbers` cut from `dev` (548e915). This design describes the change against the current code. Ids are from `requirements.md` (FR-1..FR-7, NFR-1..NFR-6). Each section says what exists (path) and what this job changes.

## Contract

Two existing services, both stay where they are. No new service, dependency, endpoint, table or column.

| Service | Folder | Responsibility in this job |
|---|---|---|
| backend (python) | repo root `.` (uv project, package `backend/`, tests `tests/unit`, `tests/integration`) | Return `status_changed_at` (the `status_changed_at` of the position's latest `applications` row, null without one) next to `progress_stage` in `GET /pipeline`, `GET /pipeline/{id}`, `PATCH /pipeline/{id}` and search rows. FR-1. |
| frontend (react) | `frontend/` | Row-number column in both tables (FR-6, FR-7); Date column on the Pipeline table only (FR-2, FR-3); Applied plain text, Rejected bold dark grey (FR-4, FR-5). |

Backend changes (existing file: what changes):
- `backend/infrastructure/sqlite/store.py:161` `latest_stages()`: unchanged. New sibling `latest_status_dates() -> dict[str, str]`: same `ROW_NUMBER() OVER (PARTITION BY position_id ORDER BY status_changed_at DESC, rowid DESC)` query, selecting `status_changed_at` of row 1. Same ordering rule, so stage and date always come from the same row. One query for all rows, never per row (NFR-1).
- `backend/domain/repositories.py:26,34`: add `latest_status_dates` to `ISearchStore` and `IApplicationStore`.
- `backend/domain/entities.py:43,62`: `Job` and `PipelineJob` get `status_changed_at: str | None = None`. It is a read-time value: always overwritten from SQLite, never trusted from the JSON file.
- `backend/services/pipeline_service.py:27` `_with_stage(job, stages)`: takes the dates too and sets `job.status_changed_at = dates.get(job.job_id)` (so a stale JSON value becomes null when there is no `applications` row). `_shown`, `list_pipeline` read both dicts once per request.
- `backend/services/search_service.py:194`: next to the stage override, set `j.status_changed_at` from `latest_status_dates()` (read once per chunk, same as stages).
- `backend/api/models.py:24` `JobRow` and `backend/api/routers/search.py:23` `_to_row`: add `status_changed_at`. The pipeline router dumps the entity, so it needs no change.

Frontend changes:
- `frontend/src/api/client.ts:81` `JobRow`: `status_changed_at?: string | null`.
- `frontend/src/components/JobTable.tsx`: see User Flows. New optional prop `showDate?: boolean`.
- `frontend/src/pages/PipelinePage.tsx:38`: pass `showDate`.
- `frontend/src/pages/SearchPage.tsx`: no change. Row numbers derive from the `rows` array (SearchProvider), so tab switches keep them, a new search rebuilds them, and the rejected drop (`SearchPage.tsx:49-68`, `:100-106`) closes gaps by itself (FR-6).
- `frontend/src/index.css:187-195`: add `.status-applied` and `.status-rejected`.

Layout (repo conventions win): backend is the repo root, run from the root (`uv run pytest`); frontend in `frontend/`, tests are Playwright specs `frontend/e2e/*.test.ts` run by `npm test` against mock-mode servers (no Vitest, none added; the factory default `typecheck` script does not exist, `npm run build` runs `tsc -b`). No Python linter or type-checker; none added. `GET /healthz` is not required; the repo's `GET /api/v1/health` stays. Every file the backend stores stays under `DATA_DIR`.

### Assumptions
1. The date is `status_changed_at` exactly as stored (ISO-8601 with UTC offset, written by `PipelineService._record`). A repeated stage updates the same row's date (`record_status` upsert), so re-setting `applied` moves the date; the latest row by date wins, ties by rowid (same as the stage).
2. A job whose stage comes only from the JSON fallback (no `applications` row) has `status_changed_at = null` and shows "—" (clarification 9).
3. The Date column is placed after Status in the default order and takes part in the existing saved-column-order mechanism. The saved order is shared by both tables; the Search table simply does not render the Date column.
4. Row numbers use a fixed, first column outside the reorderable `COLUMNS` list, so `localStorage` `rr.jobTable.columnOrder` is unaffected and the number column can never be dragged.
5. During a streaming search the number is the index in the rows array so far; chunks append, so earlier numbers do not move.

## Constraints

- Date text: `D Mon YYYY` with English month abbreviations `Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec`, no leading zero on the day (`14 Dec 2026`, `3 Jan 2027`), computed from the browser's local date (`getDate/getMonth/getFullYear`). Month names come from a fixed array, not `toLocaleDateString`, because ICU versions differ ("Sept"). Null or unparsable value renders "—".
- Applied: font-weight 400, color inherited (not green). Rejected: font-weight 700, color `#495057` (rgb(73, 80, 87)). Other stages (`.status-stage` bold green `#198754`) and N/A (`.status-na`) unchanged.
- Row numbers: integers 1..N, N = length of the array given to the table, before sort and filter.
- `GET /pipeline` p95 under 300 ms at 500 staged jobs (NFR-1); at most two SQLite window queries per request, independent of row count.
- `status_changed_at` is a server-written string rendered as React text; no new input (NFR-4).

## Acceptance Scenarios

### Examples
1. Given job A has `applications` rows `applied` at 2026-12-10T09:00Z and `screening` at 2026-12-14T10:00Z, When `GET /pipeline` is called, Then A has `progress_stage: "screening"` and `status_changed_at: "2026-12-14T10:00:00+00:00"` (the date of the row that gave the stage).
2. Given a mocked pipeline row with `progress_stage: "applied"` and `status_changed_at: "2026-12-14T12:00:00+00:00"`, When the Pipeline page opens (browser time zone UTC), Then its Date cell reads `14 Dec 2026` and its Status cell reads "Applied" with font-weight 400 and a color that is not rgb(25, 135, 84).
3. Given a row with stage `rejected`, Then "Rejected" is bold (700) and colored rgb(73, 80, 87); a row with stage `screening` is still bold and rgb(25, 135, 84).
4. Given the Pipeline table shows three rows, Then the first column header is "#" and the cells read 1, 2, 3 in server order.
5. Given the Search page shows results, Then there is a "#" column with 1..N and no "Date" column.
6. Given two searches in a row that return the same jobs, When the second finishes, Then the numbers again read 1..N from the top of the new results.
7. Given the Pipeline table with Date sorted by one header click, Then the newest date is on top; a second click puts the oldest on top; a third click clears the sort.
8. Given a job moved to `rejected` in the details panel on the Search page, When the user switches to Pipeline and back to Search, Then that row is gone and the remaining rows read 1..N with no gap.
9. Given a PATCH sets `applied` on a job, When the response is read, Then `status_changed_at` is the time of that write.

### Boundaries
10. Job with no `applications` row (stage only in the JSON file): `status_changed_at` is null in the API and the Date cell reads "—".
11. A `status_changed_at` at 2026-12-31T23:30:00+00:00 with the browser in UTC+2 renders `1 Jan 2027` (local date, not the UTC date).
12. Empty pipeline: the table has a header row and no body rows; no number cells.
13. Single row: number 1. 500 rows: numbers 1..500, no duplicates.
14. A saved `rr.jobTable.columnOrder` written before this change (no date key) still loads; the Date column appears at its default spot (after Status) on Pipeline.
15. Dates sort chronologically as instants (not as text); rows without a date are last in both directions.

### Traps
16. Sorting or filtering the table does not renumber: with Company sorted Z to A the numbers read in a shuffled order (for example 3, 1, 2) and each job keeps its number. Filtering to one job leaves its original number (not 1).
17. Stage re-set: `applied`, then `screening`, then `applied` again. The latest row (by date, then rowid) gives both the stage and the date; the date is the third write's time, not the first's.
18. `latest_stages()` and `latest_status_dates()` must pick the same row: insert order and date order differ (an older-dated row inserted last) and the stage and date still belong to the same row.
19. JSON stage without `applications` row: the stage shows from JSON but the date is null, never a stale JSON value (a `status_changed_at` persisted in the JSON file is ignored).
20. The number column has no sort arrow, no funnel button, and cannot be dragged or dropped onto; dragging another column onto it does nothing.
21. Tab switch Search to Pipeline and back keeps the Search numbers unchanged (results kept by SearchProvider) when no stage changed.
22. The Date filter list shows formatted dates (`14 Dec 2026`, "—"); unchecking one date hides those rows and does not renumber the rest.
23. The Search results table has no Date column, even when the saved column order contains the date key.

### Invariants
24. For every API row, `status_changed_at` is null if and only if no `applications` row exists for the job.
25. `progress_stage` and `status_changed_at` in one response always come from the same `applications` row (when one exists).
26. A row's number depends only on its position in the array the server returned (after the app's own drops), never on sort, filter or column order.
27. Existing tests stay green (NFR-6); tests asserting Applied as bold green are updated, not removed.

## Performance SLA

- `GET /pipeline` with 500 staged jobs (500 `positions`/JSON records, 1-3 `applications` rows each): p95 under 300 ms on a local machine (NFR-1). Perf test: seed 500 jobs, call 20 times, assert the 95th percentile is under 300 ms; budget a correct solution meets with margin: about 50 ms. The date adds one window query over `applications`, no per-row query.
- Frontend: Pipeline page with 500 rows renders the numbers and dates in the same render pass as the other cells; numbering is one `Map` build (O(N)) memoized on `rows`. Playwright check: 500 stubbed rows, the table shows within 3 s.

## User Flows

Main flow: Pipeline page.
1. User opens "Pipeline". The table header reads, in order: `#`, Company, Position, Published, Applicants, Employees, Growth, Score, Location, Work type, Status, Date (a user may have reordered the others; `#` is always first).
2. Each body row starts with its number (test id `row-number`, plain text `1`, `2`, ...). The Status cell is a button (existing `status-button`) reading "Applied", "Screening", "Rejected", ... The Date cell reads `14 Dec 2026` or "—".
3. User clicks the "Date" header (accessible role columnheader, name starting with "Date"): rows sort newest first, `aria-sort="descending"`. Second click: oldest first (`ascending`). Third click: sort cleared.
4. User clicks the funnel button named "Filter Date" (`aria-label="Filter Date"`, test id `filter-btn-status_changed_at`): the menu (dialog "Sort and filter Date") lists the distinct formatted dates as checkboxes plus "(Blanks)" is not used; "—" is a value. Sort entries read "Sort oldest → newest" and "Sort newest → oldest". Unchecking a date hides those rows.
5. Numbers stay with their jobs through steps 3-4. After a stage change in the details panel the table refetches and numbers are rebuilt from the new response order (assumption of requirements).

Search flow:
1. User runs a search. The table shows `#` first and no Date column; Status shows "Applied" in plain text, other stages as today.
2. A second search rebuilds the numbers 1..N from the new results.
3. User opens a job's Status, sets Progress to "rejected", goes to Pipeline and back. The row is gone and the numbers read 1..N with no gap.

Controls and exact texts the frontend must use:
- Column header text `#` (test id `col-row_number`), cell test id `row-number`.
- Column header `Date` (test id `col-status_changed_at`), filter button `aria-label="Filter Date"`, test id `filter-btn-status_changed_at`.
- Empty date text `—` (em dash).
- Status button text stays `stageLabel` (capitalized), test id `status-button`; CSS classes `status-applied`, `status-rejected` on the button.

## API Contract

No new endpoint. One new response field, additive and nullable, in the repo's existing JSON style and error format (`{"detail": {"error", "message"}}`).

- `GET /api/v1/pipeline` -> 200 `[PipelineJob...]`; each has `status_changed_at: string | null`, e.g. `"2026-12-14T10:00:00+00:00"`.
- `GET /api/v1/pipeline/{job_id}` -> 200 job with `status_changed_at`; 404 `not_found` unchanged.
- `PATCH /api/v1/pipeline/{job_id}` body `{"progress_stage": "applied"}` -> 200 job with the new `status_changed_at`; 404 / 422 / 503 unchanged.
- `POST /api/v1/search/` (JSON and NDJSON chunks): each `JobRow` has `status_changed_at: string | null` (null for jobs with no stage).
- `GET /api/v1/health`: unchanged (the repo's health endpoint; `/healthz` is not added).

## Data Model

SQLite `DATA_DIR/reverse_recruiter.db`, no schema change, no migration. Used as is:
- `applications(position_id, company, position_name, status, status_changed_at)` with `UNIQUE(position_id, status)` (`record_status` upserts on it). `status_changed_at` is TEXT, ISO-8601 with offset.
- New read query in `latest_status_dates()`:
  `SELECT position_id, status_changed_at FROM (SELECT position_id, status_changed_at, ROW_NUMBER() OVER (PARTITION BY position_id ORDER BY status_changed_at DESC, rowid DESC) AS rn FROM applications) WHERE rn = 1`.
- The JSON file `DATA_DIR/pipeline_jobs.json` keeps its structure; `status_changed_at` is not read from it (overwritten from SQLite on every read path), so an extra key there is harmless.

## Invariants

- Stage and date come from the same row (invariant 25): both queries use the identical `ORDER BY status_changed_at DESC, rowid DESC`; a unit test inserts rows in date-different order and compares. Enforcement: one shared ordering clause (the builder uses one SQL constant or copies it verbatim, test guards drift).
- Date null iff no `applications` row (24): `_with_stage` assigns `dates.get(job_id)` unconditionally, so the JSON value never leaks.
- Row number independent of sort and filter (26): numbers come from a `Map<job_id, index+1>` built from `rows` (the prop, before filter and sort); render looks the number up by `job_id`.
- Number column cannot move (FR-7): it is rendered outside `COLUMNS` and `order`, with no `draggable`, no sort handler, no filter button.

## Security

- No new input: the date is server-written; React renders it as text (no `dangerouslySetInnerHTML`). A malformed date string (a hand-edited database) renders "—" because `Date` parsing yields NaN; it never throws (FM-4).
- No new endpoint, no auth change (NFR-2). The SQL has no parameters from the user.
- Abuse: none new. Stage changes still go through the validated `ProgressStage` enum (422 on bad value).

## Failure Modes

- FM-1: Stage and date from different rows (1:N rows with out-of-order inserts).
  Trigger: record `screening` with `changed_at` 2026-12-14, then `applied` with `changed_at` 2026-12-10 (inserted later, older date) for the same position; call `GET /pipeline`.
  Expect: `progress_stage` is `screening` and `status_changed_at` is 2026-12-14 (date order first, rowid second); never `screening` with the 12-10 date.
- FM-2: Stale or missing date for a JSON-only stage.
  Trigger: a pipeline job in the JSON file with `progress_stage: "applied"` and a `status_changed_at` key inside the file, and no `applications` row; `GET /pipeline`.
  Expect: 200, the job is listed, `status_changed_at` is null (the JSON value is ignored), Date cell "—".
- FM-3: Stage re-set keeps the old date.
  Trigger: PATCH `applied`, wait, PATCH `screening`, wait, PATCH `applied` again.
  Expect: the final `status_changed_at` is later than the second write's, and `GET /pipeline` agrees with the PATCH response.
- FM-4: Unparsable or empty date breaks the table.
  Trigger: a stubbed `GET /pipeline` row with `status_changed_at: "not-a-date"` and another with `""`.
  Expect: the page renders all rows, both Date cells read "—", no console error, sorting by Date puts them last.
- FM-5: Local-date off-by-one.
  Trigger: row with `status_changed_at: "2026-12-31T23:30:00+00:00"`, browser time zone `Asia/Jerusalem` (UTC+2).
  Expect: the cell reads `1 Jan 2027`.
- FM-6: Numbers follow the display order.
  Trigger: three rows, sort Company Z to A, then filter to the row that was number 3.
  Expect: after sorting the numbers read in a non-ascending order (each job keeps its number); after the filter the single row still reads 3.
- FM-7: Search numbers not rebuilt, or rebuilt on a tab switch.
  Trigger: (a) run a search returning jobs X, Y, Z, then run another returning Z, Y; (b) separately, search, go to Pipeline, return.
  Expect: (a) numbers 1, 2 over the new results; (b) numbers unchanged.
- FM-8: Rejected drop leaves a gap.
  Trigger: search returns 4 rows, set the 2nd to `rejected` in the details panel (stubbed PATCH), open Pipeline, return to Search.
  Expect: 3 rows read 1, 2, 3.
- FM-9: Saved column order breaks.
  Trigger: `localStorage["rr.jobTable.columnOrder"]` = a pre-change list without `status_changed_at`, or with an unknown key, then open Pipeline and Search.
  Expect: both pages render; Pipeline shows Date after Status; Search shows no Date column and no crash.
- FM-10: Date column leaks into Search.
  Trigger: open Search with the order list containing `status_changed_at`.
  Expect: no header "Date" in the Search table (clarification 4).
- FM-11: Number column draggable or sortable.
  Trigger: click the `#` header; drag the Company header onto it.
  Expect: no sort change (`aria-sort` absent), no `Clear sort` link, column order unchanged, no funnel button in `#`.
- FM-12: `GET /pipeline` slows with row count.
  Trigger: 500 staged jobs, 20 sequential calls.
  Expect: p95 under 300 ms; SQLite is queried a fixed number of times, not once per job.
- FM-13: Status look regression.
  Trigger: render rows with each stage.
  Expect: Applied weight 400 and not rgb(25, 135, 84); Rejected weight 700 and rgb(73, 80, 87); Screening/Interview/Offer/Hired/Withdrawn still bold rgb(25, 135, 84); N/A still bold rgb(108, 117, 125).
- FM-14: SQLite busy during the date read.
  Trigger: the existing busy-timeout condition (locked database) on `GET /pipeline`.
  Expect: same behavior as today for the stage read (the repo's existing error handling); no partial response with stages but without dates.

## Scaling

Single user, local. The first thing to grow is `GET /pipeline`: it reads the whole JSON file and two window queries over `applications`, linear in the staged jobs. At 500 jobs this is far below the 300 ms target. If it ever grows, merge the two window queries into one returning `(stage, date)` and cache per request; not done now (nothing speculative). The frontend builds numbers in O(N) and the table already renders every row without pagination.

## Deployment

Unchanged, local: `uv run uvicorn backend.main:app --port 8000` (`MOCK_MCP=true`, `DATA_DIR=data`), `npm run dev` in `frontend/`, tests `uv run pytest`, `npm run build`, `npm test` (Playwright, mock mode). No Dockerfile, compose or k8s change (DEPLOY is local; the repo's existing `docker-compose.yml` is untouched). The gate commands are in `checks.json`.
