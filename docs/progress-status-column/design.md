SPEC: Progress stage as the Status column, position link, favicon

Existing repo (ReverseRecruiter), branch cut from `dev` (HEAD ceec5b1). This design describes the
change against the current code. Requirement ids are from `requirements.md` (FR-1..FR-13,
NFR-1..NFR-5). Every section says what exists (path:line) and what this job adds, changes or
removes.

## Contract

Two existing services. Both stay where they are. No new service, framework, dependency, endpoint
or table.

| Service | Folder | Responsibility in this job |
|---|---|---|
| backend (python) | repo root `.` (uv project `pyproject.toml`; package `backend/`; tests in `tests/unit`, `tests/integration`) | `ProgressStage` gains `rejected`; the `applications` CHECK gains `rejected` (existing database rebuilt in place, rows kept). `LifecycleState`, `lifecycle_status`, `FINISHED_STATES`, the `submitted` alias, the `rejected` PATCH flag, the `lifecycle`/`include_rejected` list filters, `POST /apply` and `POST /pipeline/confirm` are removed. Every `progress_stage` the API returns is the position's latest stage in `applications`. `GET /pipeline` = every job that has a stage. Search results never contain a position whose latest stage is `rejected`. |
| frontend (react) | `frontend/` | Favicon (`public/favicon.svg` + `<link rel="icon">`). Results table: Status column shows the progress stage ("N/A" when none) as a button that opens the details panel; Position text is a LinkedIn link; URL column and row checkboxes removed. Details panel: lifecycle Status dropdown removed, Progress dropdown gains `rejected`. Search page: Apply removed. Pipeline page: one table, no sub-tabs, no Review queue bar; top-menu "Review queue" link removed. `utils/applyBatch.ts` deleted. |

What exists and stays:
- JSON pipeline store `backend/infrastructure/json/job_store.py` (`DATA_DIR/pipeline_jobs.json`)
  keeps pipeline jobs, including their `progress_stage` and interviews. SQLite
  `backend/infrastructure/sqlite/store.py` (`DATA_DIR/reverse_recruiter.db`) keeps the stage
  history in `applications` (requirements clarification 2).
- `GET /api/v1/health`, `GET /api/v1/ready`, the request-logging middleware and the unhandled-error
  handler (`backend/main.py:32-47`) are unchanged.
- Search, exclusions (`backend/api/routers/exclusions.py`), last search, interviews: unchanged
  except where named below.
- Existing tests stay green (NFR-3). Only tests asserting removed behavior (lifecycle, Apply,
  confirm, skipped, `submitted` alias, URL column, checkboxes, position click opens the panel) are
  deleted or rewritten, keeping their intent; the list is in `workplan.md`, Task: tests.

Layout rules the builders and the gate rely on (repo conventions win over factory defaults):
- The backend is the repo root. Python code lives in the `backend` package (`backend/api`,
  `backend/domain`, `backend/services`, `backend/infrastructure`), entry point
  `backend.main:app`, tests in `tests/unit` and `tests/integration` (one integration file per
  router). Every backend command runs from the repo root (`uv run pytest`). No Python linter or
  type checker is configured; none is added. `tests/builder/` is a builder scratch folder; leave it
  alone.
- Composition root `backend/api/dependencies.py` is unchanged (no new cached dependency).
- The frontend calls the backend only through `frontend/src/api/client.ts` (the only `fetch`),
  base URL `VITE_API_URL` (default `http://localhost:8000/api/v1`). Static files live in
  `frontend/public/` (Vite serves them at `/`).
- UI tests are Playwright specs `frontend/e2e/*.test.ts`, run by `npm test` against mock-mode
  servers started by `frontend/playwright.config.ts` (one shared `DATA_DIR` for the whole run).
  There is no Vitest; none is added.
- Every file the backend stores stays under `settings.data_dir` (`DATA_DIR`, default `data/`).

### Assumptions (non-blocking choices made here)
1. "positions table" in the brief = SQLite `applications` (requirements Assumptions). The latest
   stage of a position = its `applications` row with the greatest `status_changed_at`; on an exact
   tie, the row inserted last (greatest `rowid`) wins.
2. Fallback for data written before the stage history existed: when a pipeline job has no
   `applications` row, its stored JSON `progress_stage` is used. When both exist, `applications`
   wins (FR-13: the 3 existing stages stay visible whether or not they have rows).
3. `PATCH /pipeline/{job_id}` writes the `applications` row first, then the JSON record, so a
   failed SQLite write changes nothing (FM-17). Today the order is the reverse
   (`backend/services/pipeline_service.py:107-109`).
4. A stage can still be changed after `rejected` (no lock; a mis-click must be undoable). The
   latest stage rules: a job moved from `rejected` to `screening` shows up in searches again.
5. A job set to `rejected` from the Search page keeps its row in the current table (Status cell
   shows "rejected") until the next search, which no longer returns it.
6. Rejected jobs are still fetched, scored, stored and upserted into `positions` during a search
   (as today); they are only left out of the response. NDJSON `start.total` and `processed` still
   count them.
7. The row checkboxes and the header select-all checkbox are removed: their only uses were Apply
   (Search) and Confirm / Re-open URLs (Pipeline), all removed by FR-11 and FR-12. `JobTable`
   loses its `selected` and `onSelect` props.
8. Removed request fields are ignored, not rejected: `PATCH` bodies with `lifecycle_status` or
   `rejected` return 200 and change nothing (pydantic's default `extra="ignore"`, as the model
   already does today); `GET /pipeline?lifecycle=...&include_rejected=...` returns the full list.
9. `PipelineJob.submitted_at` stays in the entity and the JSON (stored history); nothing writes it
   any more.
10. The Status column key becomes `progress_stage` (`col-progress_stage`,
    `filter-btn-progress_stage`). A saved order naming `lifecycle_status` or `url` drops them and
    inserts `progress_stage` at its default spot (`loadOrder`, `JobTable.tsx:245-257`).
11. Status sorts alphabetically by the stage text, "N/A" last in both directions (the existing
    `compareValues` null rule). Its filter list labels the empty value "N/A" (not "(Blanks)").
12. The Pipeline page keeps the repo's order (by position, `job_store.py:50`).

## Constraints

| Item | Value | Source |
|---|---|---|
| Progress stages (enum `ProgressStage`, `applications.status` CHECK, Progress dropdown order) | `applied`, `screening`, `interview`, `offer`, `hired`, `withdrawn`, `rejected` | FR-2, `backend/domain/enums.py:21-27` |
| Values never accepted for `progress_stage` | `in_progress`, `submitted`, `skipped`, `Rejected` (case-sensitive), `""` → 422 | FR-3 |
| Results table columns, default order | Company, Position, Published, Applicants, Employees, Growth, Score, Location, Work type, Status | FR-4, FR-7 |
| Status cell text | the latest stage value as stored (`screening`), or `N/A` | FR-4 |
| `N/A` style | class `status-na`: `font-weight: 700`, `color: #6c757d` = `rgb(108, 117, 125)` | FR-4 |
| Position link | `<a>` with `href` = row `url`, `target="_blank"`, `rel="noreferrer"`; only when `url` matches `^https?://` (case-insensitive); otherwise plain text | FR-6, NFR-5 |
| Favicon | `frontend/public/favicon.svg` (suitcase, valid SVG with `xmlns` and `viewBox`, no `<script>`, < 2 KB); `<link rel="icon" type="image/svg+xml" href="/favicon.svg">` in `frontend/index.html` | FR-1 |
| Existing data to keep | 559 pipeline jobs, 3 with a stage (1 `screening`, 2 `withdrawn`), 1 with old `lifecycle_status` `in_progress` | FR-13, NFR-2 |
| Load | one user, one backend process, <= 1,000 pipeline jobs, <= 5,000 `applications` rows, <= 125 jobs per search, <= 500 rows in the table | NFR-1 |
| Table render | 100 rows without visible delay | NFR-1 |
| SQLite busy timeout | 5 s (`BUSY_TIMEOUT_S`, `store.py:12`), unchanged | NFR-2 |

## Acceptance Scenarios

Mock mode (`MOCK_MCP=true`): job ids 1001-1005 (Acme Corp, TechStart, BigCo, StartupXYZ,
CloudNine), positions "Engineer — Role <id>", URLs `https://www.linkedin.com/jobs/view/<id>`
(`backend/infrastructure/linkedin_mcp/gateway.py:507`). Default filters show 1001 and 1003;
"all-five filters" (`max_days_old` null, `min_match_score` null, `work_type` []) show all five.

### Examples
1. Given a search, When `PATCH /api/v1/pipeline/1001 {"progress_stage":"rejected"}`, Then 200, body `progress_stage` = `"rejected"`, and `applications` holds (`1001`, ..., `rejected`, <ISO date>) (FR-2).
2. Given 1001 at `screening`, When `GET /api/v1/pipeline/1001`, Then `progress_stage` = `"screening"` and the body has no `lifecycle_status` key (FR-3, FR-4).
3. Given 1001 `screening` and 1003 `interview` and no stage on the others, When `GET /api/v1/pipeline`, Then exactly two jobs, 1001 and 1003, with those stages (FR-12).
4. Given 1001 `rejected`, When a search runs with all-five filters (JSON and NDJSON), Then no row 1001; `GET /api/v1/pipeline` still lists 1001 with `rejected` (FR-10).
5. Given 1001 `screening`, When a search runs, Then the 1001 row has `progress_stage` `"screening"` and no `lifecycle_status` or `dimmed` key (FR-3, FR-4).
6. Given a fresh data dir, When `POST /api/v1/apply {"job_ids":["1001"]}`, Then 404; When `POST /api/v1/pipeline/confirm {"job_ids":["1001"],"action":"applied"}`, Then 405 (FR-11, FR-12).
7. UI: Given any page, When it loads, Then `head` has `link[rel="icon"][type="image/svg+xml"][href="/favicon.svg"]` and `GET /favicon.svg` on the UI address returns 200 with an SVG body (FR-1).
8. UI: Given a default search, When the table renders, Then its headers are exactly Company, Position, Published, Applicants, Employees, Growth, Score, Location, Work type, Status; there is no `col-url` and no checkbox in the table (FR-7, Assumption 7).
9. UI: Given a stubbed row with stage `screening`, Then its Status cell holds a button with text `screening`; a row without a stage shows a button with text `N/A`, class `status-na`, computed `font-weight` 700 and `color` `rgb(108, 117, 125)` (FR-4).
10. UI: Given a row, When the user clicks its Status button (stage or `N/A`), Then the details panel opens for that row (`details-panel` shows "<position> — <company>") (FR-8).
11. UI: Given a row with url `https://www.linkedin.com/jobs/view/1001`, Then the Position cell has a link (role `link`, name = the position text) with that `href`, `target="_blank"`, `rel="noreferrer"`; clicking it opens a new tab and the details panel stays closed (FR-6, FR-8).
12. UI: Given the details panel, Then there is no `details-status` select; the select "Progress stage" (`details-progress`) lists `applied`, `screening`, `interview`, `offer`, `hired`, `withdrawn`, `rejected` (FR-9).
13. UI: Given the panel of a row with no stage, When the user picks `rejected`, Then `PATCH /pipeline/<id> {"progress_stage":"rejected"}` is sent once and the row's Status button then reads `rejected` (FR-2, FR-9, Assumption 5).
14. UI: Given the Search page, Then there is no button named `Apply (N)`; the top menu has links "Search" and "Pipeline" only (no "Review queue") (FR-11, FR-12).
15. UI: Given `GET /pipeline` returns 3 jobs (`screening`, `withdrawn`, `rejected`), When the user opens `/pipeline`, Then one table with 3 rows and those Status texts; no "In progress" / "Applied" / "Skipped" links, no "Review queue" text, no "Confirm applied" / "Confirm skipped" / "Re-open URLs" / "Mark rejected" buttons (FR-12).
16. UI: Given the Pipeline page, When the user clicks a Status button, Then the panel opens; When the stage is changed there, Then the list is fetched again and the row shows the new stage (FR-12).

### Boundaries
17. `progress_stage` values: each of the 7 stages → 200; `"in_progress"`, `"submitted"`, `"skipped"`, `"Rejected"`, `""`, `123` → 422 and no `applications` row (FR-2, FR-3).
18. `PATCH {}` → 200, job unchanged, no `applications` row (Assumption 8).
19. `GET /api/v1/pipeline` on a fresh data dir → 200 `[]`; after a search with no stage set → still `[]` (FR-12).
20. Status filter list on rows (`applied`, `screening`, none, none) → values `applied`, `screening`, `N/A`; unchecking `N/A` hides both stage-less rows (FR-5).
21. Status sort on (`screening`, none, `applied`, `interview`): ascending → applied, interview, screening, N/A; descending → screening, interview, applied, N/A (FR-5, Assumption 11).
22. URL edge values: `""`, `javascript:alert(1)`, `ftp://x` → Position is plain text, no `a` in the cell; `HTTPS://WWW.LINKEDIN.COM/jobs/view/1` → link (FR-6, NFR-5).
23. Keyboard: Tab reaches the Position link and the Status button of a row; Enter on the Status button opens the panel (NFR-4).

### Traps
24. Re-setting an earlier stage: `screening` → `interview` → `screening` again: the latest stage is `screening` (the upsert refreshes the `screening` date, `store.py:117-124`), everywhere: `GET /pipeline/{id}`, `GET /pipeline`, search rows (FM-4).
25. Equal timestamps: `record_status(1001, applied, t)` then `record_status(1001, screening, t)` → latest is `screening` (FM-5).
26. Legacy job: `pipeline_jobs.json` has 9001 with `progress_stage` `withdrawn` and no `applications` row → `GET /pipeline` lists 9001 as `withdrawn` (FM-6).
27. Stale JSON stage: JSON says `screening`, `applications` latest says `interview` → API returns `interview` (FM-6).
28. Rejected, then moved back to `screening` → the next search returns the row again with `screening` (FM-10, Assumption 4).
29. The Progress dropdown of a stage-less job shows "— not set —" (value `""`, disabled), not `applied`; choosing `applied` sends the PATCH (the current `value={job.progress_stage || "applied"}`, `DetailsPanel.tsx:117`, would swallow that first choice) (FM-15).
30. Old `localStorage["rr.jobTable.columnOrder"]` containing `url` and `lifecycle_status` → no page error, no URL header, Status present (FM-14).
31. Playwright isolation: the backend keeps one `DATA_DIR` for the whole `npm test` run; a stage set on a mock job (1001-1005) through the real backend would change other specs (a rejected 1001 disappears from every later search). Every UI test that sets or shows a stage stubs `PATCH|GET /api/v1/pipeline/<id>` and `GET /api/v1/pipeline` with stubbed rows whose ids never occur in mock data.
32. Clicking a `target=_blank` link in Playwright opens a real tab: specs route `**/www.linkedin.com/**` to a 200 stub before clicking, so no test reaches the internet.

### Invariants
33. Every `progress_stage` in an API response equals the latest `applications` stage of that position when one exists, else the JSON `progress_stage` (Assumptions 1, 2).
34. No search response (JSON, or any NDJSON chunk) contains a position whose latest stage is `rejected` at the time its chunk is built.
35. `GET /pipeline` contains exactly the pipeline jobs that have a stage (by invariant 33).
36. `applications.status` is always one of the 7 stages (CHECK); the migration never loses or changes a row.
37. No API response or stored JSON record written after this job contains `lifecycle_status`.

## Performance SLA

Load: one user, one backend process (NFR-1). LinkedIn fetching dominates search time; the targets
cover only what this job adds (one `latest_stages()` read per search chunk and per pipeline read).

| Target | Agreed | Perf test input | Test budget | Expected on a correct solution |
|---|---|---|---|---|
| `GET /api/v1/pipeline` | no visible delay (NFR-1) | `pipeline_jobs.json` with 600 jobs (3 KB description each), 300 of them with a stage; 1,000 `applications` rows; 20 sequential calls through `TestClient` | p95 < 500 ms | < 150 ms |
| `SqliteStore.latest_stages()` | inside the above | 5,000 `applications` rows over 2,000 positions; 20 calls | each < 50 ms | < 10 ms |
| UI render | 100 rows without visible delay (NFR-1) | Playwright: stubbed NDJSON search with 100 rows (half with a stage, half `N/A`) | 100 rows and 100 Status buttons visible < 2 s after clicking Search; a Status click shows the panel < 1 s (stubbed `GET /pipeline/<id>`) | < 300 ms |

Perf test names: `test_perf_pipeline_list_600_jobs` (integration),
`test_perf_latest_stages_5000_rows` (unit), Playwright `perf: 100 rows with Status buttons`.

## User Flows

Accessible names and test ids below are exact; builders use them verbatim, tests find elements by
them.

### Flow 1: any page (FR-1)
1. The browser tab shows the suitcase icon: `frontend/index.html` `<head>` has
   `<link rel="icon" type="image/svg+xml" href="/favicon.svg" />`; the file is
   `frontend/public/favicon.svg`.
2. The top menu (`App.tsx`) has two links: "Search" (`/`) and "Pipeline" (`/pipeline`). No
   "Review queue" link.

### Flow 2: Search page, read the table (FR-4, FR-5, FR-6, FR-7, FR-11)
1. The user clicks "Search" (`search-button`). Rows stream in as today. There is no button
   "Apply (N)", no row checkbox and no header checkbox.
2. Table (`results-table`) headers: Company, Position, Published, Applicants, Employees, Growth,
   Score, Location, Work type, Status (`data-testid="col-<key>"`, Status = `col-progress_stage`).
3. Position cell: when `url` matches `^https?://` (case-insensitive), the position text is
   `<a className="position-link" data-testid="position-link" href={url} target="_blank" rel="noreferrer">`;
   otherwise a `<span data-testid="position-text">`. The "Applied on LI" badge, the
   "Top applicant" tag (`top-applicant-tag`) and the X button (`exclude-position`) follow as today.
4. Status cell: one `<button type="button" className="status-btn" data-testid="status-button" title="Open details">`
   whose text (= accessible name) is the stage (`screening`) or `N/A`; with `N/A` the button also
   has class `status-na`.
5. Status funnel (`filter-btn-progress_stage`, name "Filter Status"): value list of the shown
   stages plus `N/A`; sort entries as for other list columns.

### Flow 3: open details from the Status cell (FR-8, FR-9, FR-2)
1. The user clicks (or focuses and presses Enter on) a row's `status-button`. The details panel
   (`details-panel`) opens with that row; the browser calls `GET /api/v1/pipeline/<job_id>`.
2. Clicking the Position link opens LinkedIn in a new tab and does not open the panel.
3. The panel has no "Status" select (`details-status` removed). It has the select
   "Progress stage" (`<label>Progress stage <select data-testid="details-progress">`): when the job
   has no stage, a first option "— not set —" (value `""`, disabled) is selected; then the options
   `applied`, `screening`, `interview`, `offer`, `hired`, `withdrawn`, `rejected` (text = value).
4. Choosing a stage sends `PATCH /api/v1/pipeline/<job_id> {"progress_stage": "<stage>"}`, then
   `GET /api/v1/pipeline/<job_id>`; the panel and the row's Status button show the new stage. On the
   Search page a row set to `rejected` stays until the next search (Assumption 5).
5. The panel closes with "Close details" (`details-close`) or Escape, as today.

### Flow 4: Pipeline page (FR-12, FR-10)
1. The user clicks "Pipeline". The browser calls `GET /api/v1/pipeline` (no query parameters).
2. The page shows the heading "Pipeline" and one table (same `JobTable`, no X buttons) of every
   job with a stage, rejected ones included (Status `rejected`). No sub-tab links ("In progress",
   "Applied", "Skipped", "Include rejected"), no "Review queue — ..." bar, no buttons
   "Confirm applied", "Confirm skipped", "Re-open URLs", "Mark rejected".
3. Old links such as `/pipeline?filter=in_progress` show the same single table.
4. Status click opens the panel as in Flow 3; after a stage change the list is fetched again
   (`["pipeline"]` query invalidated) and the panel is refreshed.

## API Contract

All paths under `/api/v1`. Error format stays the repo's: service errors
`{"detail": {"error": code, "message": text}}`; validation 422 is FastAPI's default
`{"detail": [{loc, msg, type}, ...]}`; unhandled 500
`{"error": "internal_error", "message": "An unexpected error occurred"}` (`backend/main.py:34-47`).
Health: the repo's `GET /api/v1/health` (and `/ready`), unchanged.

### Changed: `GET /pipeline` (FR-12) — `backend/api/routers/pipeline.py:18-25`
- Query parameters `lifecycle` and `include_rejected` removed (sent ones are ignored).
- 200: array of pipeline jobs (the `PipelineJob` JSON as today, without `lifecycle_status`), every
  job whose latest stage (invariant 33) is set, sorted by `position`. `[]` when none.

### Changed: `GET /pipeline/{job_id}` — `pipeline.py:43-55`
- 200: the job, `progress_stage` = latest stage (invariant 33), no `lifecycle_status`. 404
  `{"detail":{"error":"not_found","message":"Job not found"}}` as today.

### Changed: `PATCH /pipeline/{job_id}` (FR-2, FR-3) — `pipeline.py:58-73`
- Request: `{"progress_stage": "<stage>" | null}` (`PipelineUpdateRequest`, `models.py:59-63`,
  keeps only `progress_stage: ProgressStage | None`). Other keys are ignored.
- Effect, in order: `record_status(job_id, company, position, stage, now)` in `applications`,
  then the JSON record's `progress_stage` is set and saved. `null` or missing → no write.
- 200: the job as in `GET /pipeline/{job_id}`. 404 `not_found` (unknown id, nothing written).
  422 for a value outside the 7 stages. 503
  `{"detail":{"error":"storage_unavailable","message":"Storage is busy, try again"}}` when SQLite
  raises `sqlite3.OperationalError` (nothing written) (FM-17).

### Changed: `POST /search/` (FR-10, FR-3) — `backend/api/routers/search.py:23-45`, `backend/services/search_service.py:180-191`
- Request, status codes and NDJSON events unchanged.
- Row (`JobRow`, `models.py:24-43`): keys `lifecycle_status` and `dimmed` removed;
  `progress_stage` = latest stage (invariant 33).
- Rows whose latest stage is `rejected` are left out of the JSON array and of every NDJSON chunk;
  `start.total`, `processed` and `done.total` still count them (Assumption 6).

### Removed (FR-11, FR-12)
- `POST /apply` (`backend/api/routers/apply.py`, registered at `backend/main.py:9,53`) → 404.
- `POST /pipeline/confirm` (`pipeline.py:28-40`) → 405 (the path now only matches
  `/pipeline/{job_id}`, which has GET and PATCH).

### Unchanged
`GET /health`, `GET /ready`, `POST /session/ensure`, `GET /search/last`,
`POST /exclusions/companies`, `POST /exclusions/positions`, interview endpoints (their responses
lose `lifecycle_status` and return the latest stage like every other job response).

## Data Model

STORAGE: sqlite, plus the existing JSON file (requirements clarification 2). No new table, column
or index.

### SQLite `DATA_DIR/reverse_recruiter.db` — `backend/infrastructure/sqlite/store.py`
Only `applications` changes (`store.py:22-30`): its CHECK gains `rejected`.

```sql
CREATE TABLE IF NOT EXISTS applications (
  position_id       TEXT NOT NULL CHECK (position_id <> ''),
  company           TEXT NOT NULL,
  position_name     TEXT NOT NULL,
  status            TEXT NOT NULL CHECK (status IN
                      ('applied','screening','interview','offer','hired','withdrawn','rejected')),
  status_changed_at TEXT NOT NULL,   -- ISO-8601 UTC, datetime.isoformat()
  PRIMARY KEY (position_id, status)
);
```

Migration of an existing file (NFR-2, FM-1, FM-2), in `SqliteStore.__init__` after the schema
script (`store.py:62-66`). SQLite cannot alter a CHECK, so the table is rebuilt, in one
transaction:
1. Connect with `isolation_level=None`, run `BEGIN IMMEDIATE` (takes the write lock first, so two
   processes or threads never migrate at once).
2. `SELECT sql FROM sqlite_master WHERE type='table' AND name='applications'`; if the text
   contains `'rejected'`, `COMMIT` and stop (new file, or already migrated).
3. `CREATE TABLE applications_new (...new definition...)`;
   `INSERT INTO applications_new(position_id, company, position_name, status, status_changed_at) SELECT position_id, company, position_name, status, status_changed_at FROM applications ORDER BY rowid`;
   `DROP TABLE applications`; `ALTER TABLE applications_new RENAME TO applications`; `COMMIT`.
4. Any error → `ROLLBACK` and re-raise: the old table is untouched (all DDL above is
   transactional in SQLite).

New read (`SqliteStore`, async like the others, own connection, `?`-free constant SQL):

```python
async def latest_stages(self) -> dict[str, str]:
    """position_id -> status of its latest applications row (greatest status_changed_at, then rowid)."""
```
```sql
SELECT position_id, status FROM (
  SELECT position_id, status,
         ROW_NUMBER() OVER (PARTITION BY position_id
                            ORDER BY status_changed_at DESC, rowid DESC) AS rn
  FROM applications)
WHERE rn = 1
```
The whole table is read (no `IN (...)` list, so no SQLite variable limit); `applications` holds
only positions the user staged (<= 5,000 rows). `status_changed_at` strings are all
`datetime.now(timezone.utc).isoformat()` (`pipeline_service.py:37`), so text order = time order.
`record_status` and the other tables are unchanged.

Protocols (`backend/domain/repositories.py`): `IApplicationStore` (`:29-32`) and `ISearchStore`
(`:21-26`) both gain `async def latest_stages(self) -> dict[str, str]`.

### JSON `DATA_DIR/pipeline_jobs.json` — `backend/infrastructure/json/job_store.py`
- Record shape: the `PipelineJob` JSON minus `lifecycle_status` (`entities.py:79`). Old records
  that still carry `lifecycle_status` load (pydantic ignores unknown keys) and lose it the next
  time that record is written (FR-13). `progress_stage`, `submitted_at`, interviews stay.
- Removed: `_rename_submitted` and its rewrite in `_read_map` (`job_store.py:9-16, 27-28`);
  `merge_search_snapshot` no longer copies `lifecycle_status` (`:77`).
- `list_by_lifecycle` (`:40-61`, protocol `repositories.py:10-12`) is replaced by
  `async def list_with_stage(self, stage_ids: set[str]) -> list[PipelineJob]`: the stored jobs
  whose record has a non-null `progress_stage` or whose `job_id` is in `stage_ids`, sorted by
  `position`.
- Safety unchanged: one process, the store's `asyncio.Lock` around each read and write, atomic
  saves through `write_json_atomic` (`backend/infrastructure/json/atomic.py`).

### Domain (`backend/domain`)
- `enums.py`: `LifecycleState`, `LEGACY_SUBMITTED` deleted; `ProgressStage.REJECTED = "rejected"`
  added last.
- `entities.py`: `lifecycle_status` deleted from `Job` (`:59`) and `PipelineJob` (`:79`).

### Services
- `PipelineService` (`backend/services/pipeline_service.py`): `FINISHED_STATES`, `_CONFIRM`
  (`:7-18`), `mark_in_progress` (`:51-68`) and `confirm` (`:70-86`) deleted.
  `list_pipeline()` takes no arguments: `stages = latest_stages()`;
  `jobs = list_with_stage(set(stages))`; apply the stage rule; return those with a stage.
  `update(job_id, progress_stage=None)`: record first, then save JSON. Every `PipelineJob` the
  service returns (`get_details`, `update`, interview methods, `list_pipeline`) has
  `progress_stage` set by one helper: `stages.get(job_id)` → `ProgressStage(value)`, else keep the
  JSON value.
- `SearchService.iter_chunks` (`search_service.py:180-191`): after `merge_search_snapshot`, read
  `latest_stages()` once per chunk, apply the same stage rule to each merged job, and drop jobs
  whose stage is `rejected` before the yield.

In memory: nothing new; the existing `lru_cache` singletons only.

## Invariants

| Invariant | Enforced by |
|---|---|
| `applications.status` is one of the 7 stages (FR-2) | `CHECK (status IN (...))`; `PipelineService` only passes a `ProgressStage` |
| The migration keeps every row and runs once (NFR-2) | One `BEGIN IMMEDIATE` transaction; the "already has `'rejected'`" test is made inside it, after the lock is held (no check-then-act); `INSERT ... SELECT` copies every row; rollback on error |
| One row per (position, stage); re-setting a stage moves it to "latest" | composite PRIMARY KEY + `ON CONFLICT DO UPDATE SET status_changed_at` (`store.py:117-124`), unchanged |
| The shown stage is the latest `applications` stage, else the JSON one (invariant 33) | One helper in `PipelineService` and the same rule in `SearchService.iter_chunks`; both read `latest_stages()` (one SQL statement, deterministic tie-break on `rowid`) |
| JSON and `applications` do not diverge on a failed PATCH | `record_status` runs before the JSON save; an `OperationalError` aborts before the JSON write (FM-17) |
| A rejected position never appears in a search response (FR-10) | `iter_chunks` reads `latest_stages()` after fetching each chunk, so a stage set while the search runs still applies (FM-9) |
| No `lifecycle_status` in responses or new writes (FR-3, FR-13) | Field removed from `Job`, `PipelineJob`, `JobRow`; `model_dump` writes only declared fields |
| JSON writes are safe | Existing store lock + `write_json_atomic`; one backend process |

## Security

- Trust boundary unchanged: the browser (and anything reaching `localhost:8000`) sends untrusted
  JSON; no auth (single-user local tool); CORS origins unchanged (`backend/config.py`).
- Server-side validation: `PipelineUpdateRequest.progress_stage` is the `ProgressStage` enum →
  any other value is 422 (FM-12). The removed fields are ignored, never interpreted. `job_id` path
  values are only used as dictionary keys and `?` parameters.
- SQL: the new statements are constants; the migration has no user input; existing statements keep
  `?` parameters.
- Links (FR-6, NFR-5): the browser renders a Position link only for `^https?://` URLs, with
  `target="_blank"` and `rel="noreferrer"` (no `window.opener`, no referrer). `javascript:`,
  `data:` or empty URLs render as text (FM-13). Text stays React text nodes; no
  `dangerouslySetInnerHTML`.
- Favicon: a static SVG served from `public/` as an image (no script inside).
- Abuse cases: a script PATCHing many jobs to `rejected` only hides them from searches (same user,
  undoable, Assumption 4); a hand-edited `applications` row with a bad status is refused by the
  CHECK; a hand-edited JSON with `lifecycle_status` is ignored.
- Logging: unchanged (method, path, status; no bodies).

## Failure Modes

FM-1. Existing database with the old `applications` CHECK.
- Trigger: create `DATA_DIR/reverse_recruiter.db` with the pre-job schema (CHECK without `rejected`) and 3 rows (`9001` screening, `9002` withdrawn, `9003` withdrawn, fixed dates); construct `SqliteStore` on it (or start the app and `PATCH /pipeline/<id> {"progress_stage":"rejected"}` for a job present in `pipeline_jobs.json`).
- Expect: no exception; the 3 rows are byte-for-byte the same; `sqlite_master.sql` for `applications` contains `'rejected'`; no `applications_new` table left; a `rejected` insert succeeds (PATCH 200); constructing a second `SqliteStore` on the file changes nothing (row count 3, or 4 after the PATCH).

FM-2. Two stores migrate the same old file at once.
- Trigger: old-schema file with 3 rows; 4 threads construct `SqliteStore(path)` at the same moment (barrier).
- Expect: no exception in any thread; exactly 3 rows; the CHECK accepts `rejected`; no `applications_new` table.

FM-3. Old `pipeline_jobs.json` with lifecycle values.
- Trigger: write `pipeline_jobs.json` with 4 jobs: `lifecycle_status` `in_progress` (+ `progress_stage` `withdrawn`), `submitted`, `skipped`, `rejected` (no stage); then `GET /pipeline`, `GET /pipeline/<each id>`, and `PATCH` the first one `{"progress_stage":"screening"}`.
- Expect: all 200; `GET /pipeline` lists only the first job (stage `withdrawn`, then `screening` after the PATCH); no response has `lifecycle_status`; after the PATCH the file's record for that job has no `lifecycle_status` key; the other 3 records are not rewritten by a read.

FM-4. An earlier stage set again is not seen as the latest.
- Trigger: `PATCH /pipeline/1001` `screening`, `interview`, then `screening` (sleep 10 ms between).
- Expect: `GET /pipeline/1001`, the `GET /pipeline` entry and a search row for 1001 all say `screening`.

FM-5. Two stages with the same timestamp give a random latest stage.
- Trigger: `record_status("1001", ..., "applied", t)` then `record_status("1001", ..., "screening", t)` with the same `t`; call `latest_stages()` 10 times.
- Expect: `{"1001": "screening"}` every time.

FM-6. Legacy stage only in JSON, or JSON stage stale.
- Trigger: (a) `pipeline_jobs.json` with job 9001 `progress_stage` `withdrawn`, empty `applications`; (b) job 9002 with JSON `progress_stage` `screening` and an `applications` row `interview`.
- Expect: `GET /pipeline` lists 9001 `withdrawn` and 9002 `interview`; `GET /pipeline/9002` says `interview`.

FM-7. Rejected written to the JSON only or to SQLite only.
- Trigger: search; `PATCH /pipeline/1001 {"progress_stage":"rejected"}`.
- Expect: 200; `applications` has a `rejected` row for 1001; the JSON record's `progress_stage` is `rejected`; `GET /pipeline/1001` says `rejected`.

FM-8. A rejected position comes back in a later search.
- Trigger: search with all-five filters; `PATCH /pipeline/1001 {"progress_stage":"rejected"}`; the same search again as JSON and as NDJSON.
- Expect: no row 1001 in the JSON array or in any chunk; NDJSON `start.total` = 5; `GET /pipeline` lists 1001 `rejected`; `positions` still has the 1001 row.

FM-9. Rejected while a search is streaming.
- Trigger: `SearchService.iter_chunks(run, chunk_size=1)` over the five mock ids with a real `SqliteStore`; after the first chunk, `await store.record_status("1005", ..., "rejected", now)`.
- Expect: no later chunk contains 1005.

FM-10. A job moved out of `rejected` stays hidden.
- Trigger: `PATCH /pipeline/1001` `rejected`, then `screening`; search with all-five filters.
- Expect: the 1001 row is returned with `progress_stage` `screening`.

FM-11. Removed endpoints still reachable.
- Trigger: `POST /api/v1/apply {"job_ids":["1001"]}`; `POST /api/v1/pipeline/confirm {"job_ids":["1001"],"action":"applied"}`; `GET /api/v1/pipeline?lifecycle=applied&include_rejected=true`.
- Expect: 404; 405; 200 with the same list as `GET /api/v1/pipeline`; no `applications` row and no JSON change from the first two.

FM-12. Removed or invalid stage values accepted.
- Trigger: `PATCH /pipeline/1001` with `{"progress_stage":"in_progress"}`, `"submitted"`, `"skipped"`, `"Rejected"`, `""`; then `{"lifecycle_status":"applied"}` and `{"rejected":true}`.
- Expect: the first five 422; the last two 200 with the job unchanged; `SELECT COUNT(*) FROM applications WHERE position_id='1001'` = 0; no response has `lifecycle_status`.

FM-13. Hostile or missing URL turned into a link.
- Trigger: stubbed rows with `url` `javascript:alert(1)`, `""`, `data:text/html,x` and one with `https://www.linkedin.com/jobs/view/s1/`.
- Expect: the first three Position cells have no `a` element and show the position text; the last has `a[href="https://www.linkedin.com/jobs/view/s1/"][target="_blank"][rel="noreferrer"]`; no dialog fires.

FM-14. An old saved column order names removed columns.
- Trigger: `localStorage["rr.jobTable.columnOrder"]` = the pre-job order (`OLD_SAVED_ORDER` in `frontend/e2e/growth-column.test.ts`, with `lifecycle_status` and `url`); reload; search.
- Expect: no page error; no `col-url`, no `col-lifecycle_status`; `col-progress_stage` present; the other saved keys keep their saved order.

FM-15. First stage choice swallowed by the Progress dropdown.
- Trigger: stubbed stage-less job; open its panel; select `applied` in `details-progress`.
- Expect: before the choice the select's value is `""` ("— not set —"); exactly one `PATCH {"progress_stage":"applied"}`; afterwards the select and the row's Status button read `applied`.

FM-16. Status `N/A` not clickable, or Position text still opens the panel.
- Trigger: stubbed rows, one with no stage; click its `N/A` button; close the panel; click the Position link (LinkedIn routed to a stub).
- Expect: the panel opens for the `N/A` click; after the link click a new page opens at the job URL and `details-panel` has count 0.

FM-17. SQLite locked during a stage change.
- Trigger: monkeypatch `backend.infrastructure.sqlite.store.BUSY_TIMEOUT_S` to 0.2; job 1001 at `screening`; open a second `sqlite3` connection and `BEGIN EXCLUSIVE`; `PATCH /pipeline/1001 {"progress_stage":"interview"}`; release; `GET /pipeline/1001`.
- Expect: the PATCH returns 503 `{"detail":{"error":"storage_unavailable","message":"Storage is busy, try again"}}` within 2 s; the JSON record still says `screening`; after release `GET` says `screening`; a repeated PATCH then returns 200 `interview`.

FM-18. Favicon not served.
- Trigger: `GET http://localhost:5173/favicon.svg`; load `/` and `/pipeline`.
- Expect: 200, body contains `<svg` and `xmlns="http://www.w3.org/2000/svg"`; both pages have `link[rel="icon"][href="/favicon.svg"]`.

## Scaling

At the agreed load (one user, one process, <= 1,000 pipeline jobs, <= 5,000 `applications` rows):
- LinkedIn MCP saturates first by orders of magnitude (1-3 minutes per page). This job adds one
  `latest_stages()` read per chunk of 5 jobs (< 10 ms).
- `GET /pipeline` reads the whole JSON file (as every JSON store call already does) and validates
  only staged jobs; the JSON store saturates before SQLite. Fix if it grows: move pipeline jobs into
  SQLite (out of scope).
- `latest_stages()` scans the whole `applications` table; the PK `(position_id, status)` serves
  the partition. Fix if it grows past ~100k rows: a `WHERE position_id IN (...)` variant per chunk,
  or a `latest_stage` column kept by the write.
- Store calls are synchronous inside `async def` (repo style), so they block the event loop for
  milliseconds; lock contention up to `BUSY_TIMEOUT_S` surfaces as 503 (FM-17).
- More than one backend process is not supported (JSON store); the migration itself is safe across
  processes (`BEGIN IMMEDIATE`).
- Browser: 100-500 rows; the Status cell is one button per row; no extra request per row.

## Deployment

Unchanged commands (repo `CLAUDE.md`, `README.md`):
- backend, from the repo root: `uv sync --extra dev`; then
  `$env:MOCK_MCP="true"; $env:DATA_DIR="data"; uv run uvicorn backend.main:app --reload --port 8000`.
  Tests: `uv run pytest`.
- frontend, in `frontend/`: `npm install`, `npm run dev` (http://localhost:5173); `npm run build`
  (type check + bundle; `public/favicon.svg` is copied to `dist/`); `npx playwright install chromium`
  once; `npm test` (Playwright starts its own mock-mode servers; `reuseExistingServer: !process.env.CI`
  is already set in `frontend/playwright.config.ts`).
- The SQLite migration runs by itself the first time the backend touches the store after the
  upgrade; no manual step (FR-13). A backup copy of `data/` before the first run is advised in the
  README, not required.
- Docker: `docker compose up --build` unchanged; no Dockerfile or compose change (DEPLOY is local;
  the repo's compose file has no healthchecks and this job adds none: repo wins). No Kubernetes.
- Gate commands: `docs/progress-status-column/checks.json` (backend from the repo root, frontend
  from `frontend/`).
