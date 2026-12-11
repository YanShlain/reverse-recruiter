SPEC: Jobs table columns, filters, exclusions and SQLite storage

Existing repo (ReverseRecruiter). This design describes the change against the current code on
`feature/jobs-table-sqlite` (cut from `dev`, HEAD 75badcb). Requirement ids are from
`requirements.md` (FR-1..FR-9, NFR-1..NFR-8). It supersedes the rejected run
`docs/jobs-table-storage/` (same answers; that run had the Python service at the wrong folder).

## Contract

Two existing services. Both stay where they are. No new service, framework or dependency (SQLite
is the Python stdlib `sqlite3`).

| Service | Folder | Responsibility in this job |
|---|---|---|
| api (python) | repo root `.` (uv project: `pyproject.toml`, `uv.lock`; package `backend/`; tests in `tests/unit`, `tests/integration`) | New SQLite store `DATA_DIR/reverse_recruiter.db` with tables `positions`, `applications`, `excluded_companies`, `excluded_positions`, `last_search`. New endpoints for the two X buttons and the last search. Search upserts `positions` and drops excluded companies and position ids. A progress-stage change writes `applications`. Saved-search endpoints, service, store and entity are removed. |
| web (react) | `frontend/` | `JobTable.tsx`: drop "Company size" and "Salary", add a filter row under the headers, Growth and Score highlights, X buttons in Company and Position cells. `SearchPage.tsx`: remove the save button and the "Saved:" list, fill the form with the last search on open. `api/client.ts`: new calls, saved-search calls removed. Playwright specs in `frontend/e2e/`. |

What exists and stays:
- The JSON pipeline store `backend/infrastructure/json/job_store.py` (`pipeline_jobs.json`) keeps
  all pipeline state. Nothing is migrated into SQLite (requirements Assumptions).
- The request-logging middleware (`backend/main.py:32`), the unhandled-error handler
  (`backend/main.py:34-47`), `GET /api/v1/health` and `GET /api/v1/ready` are unchanged (NFR-6);
  the new router is registered next to the others (`backend/main.py:49-54`) so its requests are
  logged by the same middleware.
- Existing tests stay green (NFR-7): only the saved-search tests are removed with the feature, and
  tests that call the changed constructors are updated (listed in `workplan.md`, Task: tests).

Layout rules the builders and the gate rely on (repo conventions win over factory defaults):
- The api service is the repo root. Python code lives in the `backend` package (`backend/api`,
  `backend/domain`, `backend/services`, `backend/infrastructure`), entry point `backend.main:app`,
  tests in `tests/unit` and `tests/integration` (one integration file per router). Every api gate
  command runs from the repo root (`uv run pytest`). No Python linter or type checker is configured;
  none is added. `tests/builder/` is a builder scratch folder; leave it alone.
- The new adapter goes in `backend/infrastructure/sqlite/` (next to `json/`, `linkedin_mcp/`,
  `scoring/`).
- Composition root: `backend/api/dependencies.py`. Every new `lru_cache` dependency is cleared in
  `reset_dependencies()` (repo rule).
- The frontend calls the backend only through `frontend/src/api/client.ts` (the only `fetch`),
  base URL `VITE_API_URL` (default `http://localhost:8000/api/v1`).
- Every file the backend stores lives under `settings.data_dir` (`DATA_DIR`, default `data/`).
- UI tests are Playwright specs `frontend/e2e/*.test.ts`, run by `npm test` against mock-mode
  servers started by `frontend/playwright.config.ts`. There is no Vitest; none is added.

### Assumptions (non-blocking choices made here)
1. `GET /search/last` lives in `backend/api/routers/search.py` (its path is under `/search`); the X
   endpoints live in the new `backend/api/routers/exclusions.py`.
2. The server stores the last search inside `POST /search/` (JSON and NDJSON modes), right after
   body validation and before LinkedIn is called. No separate PUT endpoint. A 422 body is never
   stored. A search that later fails (401, 503) is still the last search used.
3. Highlights compare the raw numeric value, not the rounded text (70.04 shows "70.0" and is green).
4. An excluded position id is dropped from the job id list in `SearchService.start`: not fetched,
   not scored, not stored in the pipeline, not upserted into `positions`. `iter_chunks` also drops
   ids excluded while the search runs.
5. A job of an excluded company is still fetched, stored in the pipeline and upserted into
   `positions` (FR-7: every retrieved job), but never returned to the client.
6. A numeric column filter hides rows whose value is null as soon as either bound is set. Bounds
   are inclusive. Text filters are a literal, case-insensitive substring test (no regex).
7. Filter values are `JobTable` UI state: kept across searches on the same page, lost on reload.
8. The header select-all checkbox acts on the visible (filtered) rows only.
9. X buttons appear on the Search page only. The Pipeline page uses the same `JobTable`, so it also
   loses the two columns and gains the filters, but shows no X buttons.
10. No foreign keys between the new tables: pipeline jobs stored before this job are not in
    `positions`, and an `applications` row must still be written for them.
11. `status_changed_at` and `excluded_at` are ISO-8601 UTC strings with microseconds
    (`datetime.now(timezone.utc).isoformat()`).
12. A repeated `applications` row keeps its first `company` and `position_name`; only the date changes.
13. No read endpoints for positions, applications or exclusions (none requested); tests read the
    SQLite file directly.
14. Playwright isolation: every spec except `last-search.test.ts` stubs `GET /api/v1/search/last`
    to return `null` through a shared fixture (Trap 36), so a search in one spec never pre-fills
    the form in another.

## Constraints

| Item | Value | Source |
|---|---|---|
| Removed UI columns | `company_size` ("Company size"), `salary` ("Salary"); backend fields stay | FR-1 |
| Remaining columns, default order | Company, Position, Published, Applicants, Employees, Growth, Score, Location, Work type, Status, URL | FR-1, `JobTable.tsx:55-161` minus 2 |
| Text-filter columns | company, position, published, location, work_type, lifecycle_status, url | FR-2 |
| Numeric-filter columns (min, max) | applicant_count (first number in the text, "47 applicants" = 47), employees_on_linkedin, headcount_growth_pct, match_score | FR-2 |
| Growth highlight | value > 20: class `hl-good`; <= 20 or null: none | FR-3 |
| Score highlight | value > 70: `hl-good`; value < 50: `hl-bad`; 50..70 inclusive or null: none; scale 0-100 | FR-4 |
| `hl-good` style | background `#d4edda` = `rgb(212, 237, 218)`, color `#155724` = `rgb(21, 87, 36)`, `font-weight: 700` | FR-3, FR-4 |
| `hl-bad` style | background `#f8d7da` = `rgb(248, 215, 218)`, font unchanged | FR-4 |
| Statuses written to `applications` | applied, screening, interview, offer, hired, withdrawn (`ProgressStage`, `backend/domain/enums.py`) | FR-8 |
| Never written to `applications` | in_progress, submitted, skipped, rejected (`LifecycleState`) | FR-8 |
| Company key | `company.strip().lower()` (Python) = `company.trim().toLowerCase()` (TS) | FR-5, requirements Assumptions |
| `company` on company X | string, trimmed, 1..200 characters | Security |
| `position_id` on position X | `^[A-Za-z0-9_-]{1,64}$` | Security |
| `company` / `position` on position X | trimmed, 0..200 / 0..300 characters | Security |
| SQLite file | `DATA_DIR/reverse_recruiter.db`, rollback journal (default), busy timeout 5 s (`BUSY_TIMEOUT_S`) | NFR-1, NFR-8 |
| Load | one user, one backend process, < 50,000 `positions` rows, <= 500 rows loaded in the table, up to 5 pages x ~25 = 125 jobs per search | NFR-5 |
| X endpoint latency | p95 < 200 ms | NFR-3 |
| Positions storage cost | < 1 s per 100 jobs | NFR-3 |
| Browser filtering | < 100 ms at 500 rows | NFR-5 |

## Acceptance Scenarios

Mock mode (`MOCK_MCP=true`): job ids 1001-1005, companies Acme Corp, TechStart, BigCo, StartupXYZ,
CloudNine, positions "Engineer — Role <id>" (`MockLinkedInGateway`,
`backend/infrastructure/linkedin_mcp/gateway.py`). With default filters the search shows 1001 and
1003; with `max_days_old` null, `min_match_score` null and `work_type` [] ("all-five filters") it
shows all five.

### Examples
1. Given an empty data dir, When `POST /api/v1/search/ {"keywords":"engineer","max_days_old":null,"min_match_score":null,"work_type":[]}`, Then `positions` holds 5 rows, e.g. (`1001`, `Acme Corp`, `Engineer — Role 1001`, `Engineer — Role 1001`) (FR-7).
2. Given that search, When `POST /api/v1/exclusions/companies {"company":"BigCo"}`, Then 200 `{"company":"BigCo","created":true}` and `excluded_companies` has one row with `company_key` `bigco` (FR-5).
3. Given BigCo excluded, When the same search runs again (JSON and NDJSON), Then no row has company BigCo, and `positions` still has the 1003 row (FR-5, Assumption 5).
4. Given a search, When `POST /api/v1/exclusions/positions {"position_id":"1001","company":"Acme Corp","position":"Engineer — Role 1001"}`, Then 200 `{"position_id":"1001","created":true}`, one `excluded_positions` row holding company and position; the next search has no 1001 row and `get_job_details` is never called with 1001 (FR-6).
5. Given a search, When `POST /api/v1/apply {"job_ids":["1001"]}`, Then `applications` has one row (`1001`, `Acme Corp`, `Engineer — Role 1001`, `applied`, <ISO date>) (FR-8).
6. Given 1001 applied, When `PATCH /api/v1/pipeline/1001 {"progress_stage":"screening"}`, Then `applications` has two rows for 1001: `applied` and `screening` (FR-8).
7. Given no search was ever run, When `GET /api/v1/search/last`, Then 200 with body `null` (FR-9).
8. Given `POST /api/v1/search/ {"keywords":"data engineer","location":"Berlin","max_days_old":3,"min_match_score":25,"work_type":["hybrid"],"max_pages":4}`, When `GET /api/v1/search/last`, Then 200 with those values plus defaults (`job_type` null, `experience_level` null, `easy_apply` false, `sort_by` null) (FR-9).
9. UI: Given the Search page, When it loads, Then there is no button "Save search" and no "Saved:" text (FR-9).
10. UI: Given a default search, When the table renders, Then its headers are exactly Company, Position, Published, Applicants, Employees, Growth, Score, Location, Work type, Status, URL (FR-1).
11. UI: Given all five mock rows, When the user types `acme` in "Filter Company", Then only the 1001 row is shown; When the field is cleared, Then five rows are shown again (FR-2).
12. UI: Given all five mock rows, When "Min Growth" is 20, Then only rows with growth >= 20 are shown; rows with no growth are hidden (FR-2, Assumption 6).
13. UI: Given "Filter Work type" `hybrid` and "Min Score" 1, Then only rows matching both are shown (FR-2: AND).
14. UI: Given a search, When the user clicks "Exclude company <company>", Then every row with that company disappears from the current table and "Total results" drops accordingly (FR-5).
15. UI: Given a search, When the user clicks "Exclude position <position>", Then only that row disappears (FR-6).
16. UI: Given the user searched with keywords `last-search-e2e`, max age 3, min score 25, only Hybrid, pages 2, When the page is reloaded, Then the form shows exactly those values (FR-9).

### Boundaries
17. Score 70 → no highlight; 70.1 → `hl-good`; 50 → none; 49.9 → `hl-bad`; 0 → `hl-bad`; 100 → `hl-good` (FR-4).
18. Growth 20 → none; 20.1 → `hl-good`; -5 → none; null → none (FR-3).
19. Numeric filter bounds are inclusive: "Min Score" 70 keeps a row with score 70; "Max Score" 70 keeps it too (FR-2).
20. `company` of 200 characters → 200; 201 → 422; `"   "` → 422; `""` → 422 (Security).
21. `position_id` of 64 characters `[A-Za-z0-9_-]` → 200; 65 → 422; `"10 01"`, `"../1"`, `""` → 422 (Security).
22. A search with 0 shown jobs (`min_match_score` 100) returns `[]`; the retrieved jobs are still upserted into `positions`; a gateway returning no ids upserts nothing (FR-7).
23. `GET /search/last` after two searches returns the second; `last_search` has exactly one row (FR-9).

### Traps
24. Double click on company X: two `POST /exclusions/companies {"company":"Acme Corp"}` at once → both 200, exactly one row, `created` true in exactly one response (NFR-2, FM-1).
25. Case and spaces: `"Acme Corp"` then `"  ACME corp "` → second returns `created:false`, one row; a later job with company `"acme corp"` is hidden (FM-2).
26. A job seen in two searches, or twice in one search's pages → one `positions` row holding the latest company/position (FR-7, FM-3).
27. A repeated status (`PATCH progress_stage=screening` twice) → one `screening` row whose `status_changed_at` is later than before (FR-8, FM-5).
28. `POST /apply` on a job whose stage is already `screening` → no `applied` row is added (apply sets `applied` only when no stage is set, `pipeline_service.py:45-46`) (FM-7).
29. Lifecycle changes (`POST /pipeline/confirm` submitted/skipped, `PATCH {"rejected":true}`, `PATCH {"lifecycle_status":"in_progress"}`) write no `applications` row (FR-8, FM-6).
30. A null Score renders "—" with no `hl-bad` (JavaScript `null < 50` is true; the code checks null first) (FM-16).
31. A text filter `C++` or `(` matches literally and throws nothing (FM-22).
32. A saved column order in `localStorage` (`rr.jobTable.columnOrder`) that still contains `company_size` and `salary` loads without error and those columns are not shown (FM-19).
33. Select a row, then X its company: the row leaves the selection; the Apply button reads "Apply (0)" (FM-20).
34. Filter rows, then click the header select-all checkbox: only visible rows are selected (FM-20).
35. `saved_searches.json` left in `DATA_DIR` is ignored; the app starts and `GET|POST /api/v1/search/saved` and `POST /api/v1/search/saved/x/run` return 404 (FR-9, FM-18).
36. Playwright isolation: the backend keeps one `DATA_DIR` for the whole `npm test` run, so a search in one spec would pre-fill the next. Every spec except `last-search.test.ts` imports `test`/`expect` from `frontend/e2e/fixtures.ts`, which stubs `GET /api/v1/search/last` → `null`. Exclusion specs only X companies and ids from their own stubbed rows (never a mock company), so they never change what later specs see.

### Invariants
37. At most one `excluded_companies` row per company key, one `excluded_positions` row per position id, one `positions` row per position id, one `applications` row per (position id, status), one `last_search` row.
38. After a successful X response, no later search response or stream chunk contains that company (by key) or position id.
39. Every write is committed before its HTTP response is sent and is visible after a backend restart (NFR-1).
40. `applications.status` is always one of the six progress stages (CHECK constraint).

## Performance SLA

Load: one user, one backend process (NFR-5). LinkedIn fetching (seconds per job) dominates search
time; the targets cover only what this job adds.

| Target | Agreed | Perf test input | Test budget | Expected on a correct solution |
|---|---|---|---|---|
| X endpoints p95 | < 200 ms (NFR-3) | after pre-loading 1,000 rows into each exclusion table: 50 sequential `POST /api/v1/exclusions/companies` (distinct names) and 50 `POST /exclusions/positions` through `TestClient` | p95 < 200 ms each | < 20 ms |
| Positions storage | < 1 s per 100 jobs (NFR-3) | `positions` pre-filled with 50,000 rows; then 20 `upsert_positions` calls of 5 jobs each (the chunk size, `search_service.py:65`) | total < 1.0 s | < 300 ms (one transaction per chunk) |
| Exclusion lookups in a search | inside the above | 2 `SELECT`s per chunk over the exclusion tables | included above | < 5 ms per chunk |
| Browser filtering | < 100 ms at 500 rows (NFR-5) | Playwright: stubbed NDJSON search with 500 rows; fill "Filter Company" with a value matching 1 row | row count settles < 500 ms after `fill()` returns (margin for Playwright round trips; the filter itself is one `useMemo` pass) | < 100 ms |

Perf test names: `test_perf_exclusion_endpoints_p95` (integration),
`test_perf_upsert_100_positions_into_50k` (unit), Playwright `perf: filtering 500 rows`.

## User Flows

Accessible names below are exact; builders use them verbatim, tests find elements by them (or by
the listed `data-testid`).

### Flow 1: open the Search page (FR-9)
1. The user opens `/`. The browser calls `GET /api/v1/search/last`.
2. If the body is not `null`, the form is filled once with it: Keywords (`search-keywords`) =
   `keywords`; Location (`search-location`) = `location ?? ""`; Max age (days) (`max-days`) =
   `max_days_old ?? ""`; Min match score (`min-score`) = `min_match_score ?? ""`; Pages
   (`max-pages`) = `max_pages`; On-site (`work-onsite`) checked = `work_type` includes `on-site`;
   Hybrid (`work-hybrid`) checked = `work_type` includes `hybrid`. If `null` or the call fails, the
   defaults stay and no error is shown.
3. The page shows the button "Search" (`search-button`) and the button "Apply (N)". There is no
   button "Save search" (`save-search-button` removed) and no "Saved:" list.

### Flow 2: search and read the table (FR-1, FR-3, FR-4, FR-7, FR-9)
1. The user clicks "Search". `POST /api/v1/search/` (NDJSON) is sent; the server stores it as the
   last search, then streams rows. Rows of excluded companies and ids never arrive.
2. The table (`results-table`) has two header rows:
   - Row 1: the existing column headers (`data-testid="col-<key>"`, click to sort, drag to move),
     without "Company size" and "Salary".
   - Row 2 (`data-testid="filter-row"`): one cell per column, under its header; the checkbox column
     cell is empty.
3. Score cells: value > 70 have class `hl-good`; value < 50 have class `hl-bad`. Growth cells: value
   > 20 have class `hl-good`. The class is on the `<td>`.
4. "Total results: N" (`results-count`) shows the number of rows in the current result set (before
   column filters).

### Flow 3: filter the table (FR-2)
1. Text columns (Company, Position, Published, Location, Work type, Status, URL): one
   `<input type="search">` with accessible name `Filter <Label>` (e.g. "Filter Company",
   "Filter Work type"), placeholder `contains`, `data-testid="filter-<key>"`.
2. Numeric columns (Applicants, Employees, Growth, Score): two `<input type="number">` with
   accessible names `Min <Label>` and `Max <Label>` (e.g. "Min Score", "Max Growth"), placeholders
   `min` / `max`, `data-testid="filter-<key>-min"` / `"filter-<key>-max"`.
3. Typing updates the visible rows immediately (no button). A row is shown only if it passes every
   non-empty filter. Clicking or typing in a filter does not sort or start a column drag.
4. Clearing a field restores the rows it hid. Sorting applies to the filtered rows.
5. The header select-all checkbox selects/deselects the visible rows only.

### Flow 4: exclude a company (FR-5)
1. Each Company cell shows the company name and a button with text "X", accessible name
   `Exclude company <company>` (e.g. "Exclude company Acme Corp"), `data-testid="exclude-company"`,
   title "Hide this company now and in future searches". No confirmation dialog.
2. Click → `POST /api/v1/exclusions/companies {"company": "<row company>"}`. The button is disabled
   while the request runs.
3. On 200: every row whose company key equals the clicked one is removed from the table and from
   the selection. Later chunks of a running search are filtered by the server (FM-12).
4. On an error: the rows stay; the existing error banner (`.error`) shows the server message; the
   button is enabled again.

### Flow 5: exclude a position (FR-6)
1. Each Position cell shows the position link button (`.link-btn`, unchanged), its tags, then a
   button with text "X", accessible name `Exclude position <position>` (e.g. "Exclude position
   Engineer — Role 1001"), `data-testid="exclude-position"`, title "Hide this job now and in future
   searches". No confirmation dialog.
2. Click → `POST /api/v1/exclusions/positions {"position_id": job_id, "company", "position"}`.
3. On 200: that row (by `job_id`) is removed from the table and the selection. On an error: as
   Flow 4 step 4.

### Flow 6: Pipeline page (unchanged except the table)
The Pipeline page table loses "Company size" and "Salary" and gains the filter row; no X buttons
(Assumption 9).

## API Contract

All paths under `/api/v1`. Error format stays the repo's: service errors
`{"detail": {"error": code, "message": text}}`; validation 422 is FastAPI's default
`{"detail": [{loc, msg, type}, ...]}`; unhandled errors 500
`{"error": "internal_error", "message": "An unexpected error occurred"}` (`backend/main.py:34-47`).
Health: the repo's `GET /api/v1/health` (and `/ready`), unchanged.

### New: `POST /exclusions/companies` (FR-5) — `backend/api/routers/exclusions.py`
- Request: `{"company": string}`; trimmed, 1..200 characters after trimming; extra keys ignored.
- 200: `{"company": "<trimmed value>", "created": true}` on first insert; `"created": false` when
  the key already exists. Never 409.
- 422: missing, empty, blank or too long `company`; non-JSON body.
- 503: `{"detail":{"error":"storage_unavailable","message":"Storage is busy, try again"}}` when
  SQLite raises `sqlite3.OperationalError` (locked past the busy timeout, disk full) (FM-14). Same
  for `POST /exclusions/positions`.
- Storage: `INSERT INTO excluded_companies ... ON CONFLICT(company_key) DO NOTHING`;
  `created = cursor.rowcount == 1`. Committed before the response (NFR-1).

### New: `POST /exclusions/positions` (FR-6)
- Request: `{"position_id": string, "company": string = "", "position": string = ""}`;
  `position_id` matches `^[A-Za-z0-9_-]{1,64}$`; `company` trimmed <= 200; `position` trimmed <= 300.
- 200: `{"position_id": "...", "created": true|false}`.
- 422: validation failures as above. 503 as above.
- Storage: `INSERT INTO excluded_positions ... ON CONFLICT(position_id) DO NOTHING`.

### New: `GET /search/last` (FR-9) — `backend/api/routers/search.py`
- 200: the last search as `SearchRequest` JSON
  `{"keywords", "location", "max_days_old", "min_match_score", "work_type", "max_pages", "job_type", "experience_level", "easy_apply", "sort_by"}`,
  or `null` when none is stored or the stored value no longer validates (FM-15).

### Changed: `POST /search/` (FR-5, FR-6, FR-7, FR-9) — `search.py:99-110`
- Request, responses, NDJSON events and status codes unchanged.
- New side effects, in order: (1) after body validation,
  `save_last_search(body.model_dump(mode="json"))`; (2) `SearchService.start` drops excluded
  position ids, so the NDJSON `start.total` excludes them; (3) per chunk, every fetched job is
  upserted into `positions` in one transaction, then jobs whose company key or id is excluded are
  removed from the chunk (and from the plain JSON list) before `merge_search_snapshot`.

### Changed: `POST /apply` and `PATCH /pipeline/{job_id}` (FR-8)
- Request and response unchanged.
- `POST /apply`: for each job where `mark_in_progress` sets `progress_stage = applied`
  (`pipeline_service.py:45-46`), an `applications` row (`applied`) is upserted after the JSON store
  write.
- `PATCH /pipeline/{job_id}` with `progress_stage`: an `applications` row for that stage is upserted
  after the JSON store write (also when the stage equals the current one: the date is refreshed).
- `lifecycle_status`, `rejected`, `POST /pipeline/confirm`, interview endpoints: no `applications`
  write.

### Removed (FR-9)
- `GET /search/saved`, `POST /search/saved`, `POST /search/saved/{saved_id}/run`
  (`search.py:113-147`) → 404. `saved_searches.json` is never read or written.

### Unchanged
`GET /health`, `GET /ready`, `POST /session/ensure`, `GET /pipeline`, `POST /pipeline/confirm`,
`GET /pipeline/{job_id}`, interview endpoints.

## Data Model

STORAGE: sqlite. File `settings.data_dir / "reverse_recruiter.db"` (constant `DB_FILE` in
`backend/infrastructure/sqlite/store.py`). The schema is created with `CREATE TABLE IF NOT EXISTS`
when `SqliteStore` is constructed (first `get_sqlite_store()` call). Default rollback journal (no
WAL: the Docker data volume is a Windows bind mount, NFR-8). Each operation opens its own connection
(`sqlite3.connect(path, timeout=BUSY_TIMEOUT_S)`, read from the module global at call time), runs
one transaction (`with conn:` commits or rolls back) and closes it (`contextlib.closing`). All SQL
uses `?` parameters (NFR-4).

```sql
CREATE TABLE IF NOT EXISTS positions (
  position_id TEXT NOT NULL PRIMARY KEY CHECK (position_id <> ''),
  company     TEXT NOT NULL,
  position    TEXT NOT NULL,
  description TEXT NOT NULL          -- the position name (requirements clarification 10)
);

CREATE TABLE IF NOT EXISTS applications (
  position_id       TEXT NOT NULL CHECK (position_id <> ''),
  company           TEXT NOT NULL,
  position_name     TEXT NOT NULL,
  status            TEXT NOT NULL CHECK (status IN
                      ('applied','screening','interview','offer','hired','withdrawn')),
  status_changed_at TEXT NOT NULL,   -- ISO-8601 UTC
  PRIMARY KEY (position_id, status)
);

CREATE TABLE IF NOT EXISTS excluded_companies (
  company_key TEXT NOT NULL PRIMARY KEY CHECK (company_key <> ''),  -- company.strip().lower()
  company     TEXT NOT NULL,         -- as first clicked (trimmed)
  excluded_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS excluded_positions (
  position_id TEXT NOT NULL PRIMARY KEY CHECK (position_id <> ''),
  company     TEXT NOT NULL,
  position    TEXT NOT NULL,
  excluded_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS last_search (
  id       INTEGER PRIMARY KEY CHECK (id = 1),
  filters  TEXT NOT NULL,            -- JSON of SearchRequest
  saved_at TEXT NOT NULL
);
```

Writes:
- positions: `INSERT ... ON CONFLICT(position_id) DO UPDATE SET company=excluded.company, position=excluded.position, description=excluded.description` (`executemany`, one transaction per chunk).
- applications: `INSERT ... ON CONFLICT(position_id, status) DO UPDATE SET status_changed_at=excluded.status_changed_at`.
- excluded_*: `INSERT ... ON CONFLICT DO NOTHING`.
- last_search: `INSERT INTO last_search(id, filters, saved_at) VALUES (1, ?, ?) ON CONFLICT(id) DO UPDATE SET filters=excluded.filters, saved_at=excluded.saved_at`.

Indexes: the primary keys only (lookups are by key, or full scans of the two small exclusion
tables once per chunk).

`SqliteStore` (one class, `backend/infrastructure/sqlite/store.py`); methods are `async def` with
synchronous `sqlite3` calls inside (no `await` between statements; matches the async style of the
existing stores):

```python
DB_FILE = "reverse_recruiter.db"
BUSY_TIMEOUT_S = 5.0

class SqliteStore:
    def __init__(self, path: Path) -> None: ...            # creates the schema
    async def upsert_positions(self, jobs: list[Job]) -> None: ...
    async def excluded_company_keys(self) -> set[str]: ...
    async def excluded_position_ids(self) -> set[str]: ...
    async def exclude_company(self, company: str) -> bool: ...                 # True = created
    async def exclude_position(self, position_id: str, company: str, position: str) -> bool: ...
    async def record_status(self, position_id: str, company: str, position_name: str,
                            status: str, changed_at: datetime) -> None: ...
    async def save_last_search(self, filters: dict) -> None: ...
    async def get_last_search(self) -> dict | None: ...                        # raw JSON, unvalidated
```

`company_key(company: str) -> str` lives in `backend/domain/exclusions.py`, used by the store and by
`SearchService`. Protocols in `backend/domain/repositories.py`: `ISearchStore` (`upsert_positions`,
`excluded_company_keys`, `excluded_position_ids`) and `IApplicationStore` (`record_status`).
`ISavedSearchStore` (`repositories.py:20-25`) and `SavedSearch` (`entities.py:95`) are deleted.

In memory: nothing new beyond the existing `lru_cache` singletons. The JSON pipeline store is
unchanged and stays single-process.

## Invariants

| Invariant | Enforced by |
|---|---|
| One excluded company per key, case/space-insensitive (FR-5) | `excluded_companies.company_key` PRIMARY KEY + `ON CONFLICT DO NOTHING`; key computed by `company_key()` in one place |
| One excluded position per id (FR-6) | `excluded_positions.position_id` PRIMARY KEY + `ON CONFLICT DO NOTHING` |
| One `positions` row per id, latest values (FR-7) | PRIMARY KEY + `ON CONFLICT DO UPDATE` |
| One `applications` row per (id, status); a repeat changes only the date (FR-8) | composite PRIMARY KEY + `ON CONFLICT DO UPDATE SET status_changed_at` |
| Only progress stages in `applications` (FR-8) | `CHECK (status IN (...))`; `PipelineService` calls `record_status` only with a `ProgressStage` |
| Exactly one last search (FR-9) | `last_search.id` PRIMARY KEY `CHECK (id = 1)` + upsert |
| Excluded companies and ids never returned after the X response (FR-5, FR-6) | `SearchService.start` filters ids; `iter_chunks` reads both exclusion sets per chunk after fetching and filters before `merge_search_snapshot` and the yield |
| Writes durable before the response (NFR-1) | `with conn:` commits inside the awaited store call, before the router returns |
| No check-then-act (NFR-2) | No `SELECT` before `INSERT`; the database decides conflicts; `created` comes from `rowcount` of the same statement |

## Security

- Trust boundary: the browser (and anything that can reach `localhost:8000`) sends untrusted JSON.
  No auth, as today (single-user local tool); CORS origins unchanged (`backend/config.py:11`) (NFR-4).
- Server-side validation (pydantic models in `backend/api/models.py`): `ExcludeCompanyRequest`
  (`company` stripped, 1..200), `ExcludePositionRequest` (`position_id` regex
  `^[A-Za-z0-9_-]{1,64}$`, `company` <= 200, `position` <= 300, both stripped). Search bodies keep
  `SearchRequest` validation; only validated bodies are stored as the last search.
- SQL injection: every statement uses `?` placeholders; no f-strings or `%` in SQL; table and column
  names are constants (NFR-4).
- Stored text is data: company and position strings are stored verbatim and rendered as React text
  nodes and attributes (escaped). No `dangerouslySetInnerHTML`.
- Abuse cases: oversized strings → 422 (FM-9); a blank company (would hide every job without a
  company) → 422; a hand-edited `last_search` row → validated on read, `null` on failure (FM-15); a
  flood of distinct X requests from a local script only grows tables (single user, local;
  accepted); the `position_id` regex blocks control characters and path-like ids.
- Logging: the existing middleware logs method, path and status; request bodies are not logged.

## Failure Modes

FM-1. Double click on the company X (concurrent duplicate insert).
- Trigger: two `POST /api/v1/exclusions/companies {"company":"Acme Corp"}` sent at the same time from two threads (repeat 10 times on a fresh name each round).
- Expect: every response 200; exactly one of each pair has `"created": true`; one row per name; no 5xx.

FM-2. Same company in different case or with spaces.
- Trigger: `POST /exclusions/companies {"company":"Acme Corp"}` then `{"company":"  ACME corp "}`; then a search whose gateway returns a job with company `"acme corp"`.
- Expect: second response 200 `"created": false`; one row (`company_key` = `acme corp`); the search response has no row with that company.

FM-3. Same position id retrieved twice (two searches, or repeated across pages).
- Trigger: run the mock search twice; and a gateway whose `search_jobs` returns `["1001","1001"]` with `get_job_details("1001")` returning company "Old Co" on the first search and "New Co" on the second (no reusable stored description).
- Expect: `positions` has exactly one row for 1001, company "New Co"; no IntegrityError, no 5xx.

FM-4. Concurrent upserts of the same key from separate connections (real SQLite lock contention).
- Trigger: 8 threads each calling `asyncio.run(store.upsert_positions([Job(job_id="1001", company=f"C{i}", ...)]))` and `asyncio.run(store.exclude_position("1001", ...))` 25 times on one `SqliteStore` file.
- Expect: no exception in any thread (the busy timeout absorbs the lock); `positions` and `excluded_positions` each have one row for 1001; the `positions` company is one of `C0..C7`.

FM-5. A repeated status updates only its date.
- Trigger: search; `POST /apply ["1001"]`; `PATCH /pipeline/1001 {"progress_stage":"screening"}`; sleep 10 ms; same PATCH again.
- Expect: `applications` rows for 1001 = {`applied`, `screening`}; `screening.status_changed_at` after the second PATCH > after the first; the `applied` date unchanged.

FM-6. Lifecycle states written to `applications`.
- Trigger: on job 1003 (never applied): `POST /pipeline/confirm {"job_ids":["1003"],"action":"skipped"}`, `PATCH /pipeline/1003 {"lifecycle_status":"submitted"}`, `PATCH /pipeline/1003 {"rejected":true}`.
- Expect: all 200; `SELECT COUNT(*) FROM applications WHERE position_id='1003'` = 0.

FM-7. Apply on a job that already has a stage.
- Trigger: `POST /apply ["1001"]`, `PATCH /pipeline/1001 {"progress_stage":"interview"}`, record the `applied` row date, then `POST /apply ["1001"]` again.
- Expect: 200; rows {`applied`, `interview`}; the `applied` date unchanged.

FM-8. Hostile or SQL-like text.
- Trigger: `POST /exclusions/companies {"company":"Robert'); DROP TABLE positions;--"}` and `POST /exclusions/positions {"position_id":"2001","company":"<img src=x onerror=alert(1)>","position":"O'Brien \"Lead\""}`; in the UI, a stubbed row with company `<img src=x onerror=alert(1)>`.
- Expect: 200; values stored byte-for-byte; `positions` still exists and a later search still upserts; the UI cell shows the literal text, the table contains no `img` element and no dialog fires.

FM-9. Invalid or oversized input.
- Trigger: `{"company":""}`, `{"company":"   "}`, `{"company": "a"*201}`, `{}`, body `not json`; `{"position_id":"../1"}`, `{"position_id":"1"*65}`, `{"position_id":"1","position":"p"*301}`.
- Expect: 422 each; no row added to either exclusion table.

FM-10. An excluded position id comes back in a later search.
- Trigger: `POST /exclusions/positions {"position_id":"1001",...}`, then `POST /search/` with all-five filters (NDJSON and JSON) with a counting wrapper on `MockLinkedInGateway.get_job_details`.
- Expect: no row 1001 in either response; `get_job_details` never called with 1001; NDJSON `start.total` = 4.

FM-11. An excluded company's jobs come back in a later search.
- Trigger: exclude `"StartupXYZ"`, then search with all-five filters.
- Expect: no row with company StartupXYZ (1004) in the response or any chunk; `positions` still has the 1004 row; `GET /pipeline/1004` still 200.

FM-12. Company excluded while a search is streaming.
- Trigger: `SearchService.iter_chunks(run, chunk_size=1)` over the five mock ids; after the first chunk is received, `await store.exclude_company("BigCo")`.
- Expect: no later chunk contains job 1003 (BigCo); the 1003 row is still upserted into `positions`.

FM-13. Restart loses data (no commit or wrong path).
- Trigger: `POST /exclusions/companies {"company":"Acme Corp"}`, `POST /search/` with a body, `POST /apply ["1003"]`; then `reset_dependencies()` and a new `TestClient(app)` on the same `DATA_DIR`.
- Expect: the exclusion, the `applications` row and `GET /search/last` all still present; the next search hides Acme Corp; the file is `DATA_DIR/reverse_recruiter.db`.

FM-14. The database is locked by another connection longer than the busy timeout.
- Trigger: monkeypatch `backend.infrastructure.sqlite.store.BUSY_TIMEOUT_S` to 0.2; open a second `sqlite3` connection to the file and run `BEGIN EXCLUSIVE`; `POST /exclusions/companies {"company":"Acme Corp"}`; release the lock and repeat the POST.
- Expect: first response 503 `{"detail":{"error":"storage_unavailable","message":"Storage is busy, try again"}}` within 2 s and no row; after release, 200 `"created": true` and one row. UI side is FM-21.

FM-15. Stored last search no longer validates.
- Trigger: `UPDATE last_search SET filters='not json'` (and separately `'{"keywords":"x","max_pages":99}'`) written directly into the file, then `GET /api/v1/search/last`.
- Expect: 200 with body `null` both times, no 500; a following valid `POST /search/` replaces the row and `GET /search/last` returns it.

FM-16. Null score or growth highlighted by JavaScript coercion.
- Trigger: stubbed rows with `match_score: null` and `headcount_growth_pct: null`.
- Expect: Score cell text "—", Growth cell empty, neither has class `hl-good` or `hl-bad`.

FM-17. Highlight boundaries off by one, or wrong colors.
- Trigger: stubbed rows with scores 70, 70.1, 50, 49.9 and growth 20, 20.1.
- Expect: score 70 none, 70.1 `hl-good`, 50 none, 49.9 `hl-bad`; growth 20 none, 20.1 `hl-good`; `hl-good` cells have computed background `rgb(212, 237, 218)`, color `rgb(21, 87, 36)`, font-weight `700`; `hl-bad` background `rgb(248, 215, 218)`.

FM-18. The removed saved-search feature is still reachable or still read.
- Trigger: write `[{"id":"old-1","name":"x","filters":{"keywords":"x"},"profile_snapshot":{},"created_at":"2026-01-01T00:00:00Z"}]` to `DATA_DIR/saved_searches.json`; start the app; `GET /search/saved`, `POST /search/saved {"name":"s","filters":{"keywords":"x"}}`, `POST /search/saved/old-1/run`.
- Expect: `GET /api/v1/health` 200; the three calls return 404; the file is unchanged.

FM-19. An old saved column order names removed columns.
- Trigger: `localStorage["rr.jobTable.columnOrder"]` = the pre-job order including `company_size` and `salary` (`OLD_SAVED_ORDER` in `frontend/e2e/growth-column.test.ts`); reload; search.
- Expect: no page error; no "Company size" / "Salary" headers; the remaining saved order is kept (Growth inserted at its default spot).

FM-20. Hidden or removed rows stay selected and get applied.
- Trigger: (a) select a row, click its "Exclude company ..." button; (b) type a company that matches one row in "Filter Company", click the header select-all checkbox.
- Expect: (a) "Apply (0)"; (b) "Apply (1)" (only the visible row).

FM-21. The X request fails.
- Trigger: Playwright routes `POST **/api/v1/exclusions/companies` to 503 `{"detail":{"error":"storage_unavailable","message":"DB down"}}`; click an X.
- Expect: the row stays; the `.error` banner shows "DB down"; the X button is enabled again.

FM-22. Filter input treated as a pattern, or empty values crash numeric filters.
- Trigger: "Filter Position" = `(` and then `C++`; "Min Applicants" = 10 with a row whose `applicant_count` is null; "Min Score" = `abc` typed into the number input.
- Expect: no page error; `(` / `C++` match only rows containing that literal text; the null-applicants row is hidden while the bound is set and shown when cleared; the non-number leaves the filter inactive.

FM-23. A stage set on a pipeline job that is not in `positions` (stored before this job).
- Trigger: write a `pipeline_jobs.json` with job `9001` (company "Legacy Co") directly into `DATA_DIR`, no search; `PATCH /pipeline/9001 {"progress_stage":"applied"}`.
- Expect: 200; `applications` has (`9001`, `Legacy Co`, ..., `applied`); no foreign-key error.

## Scaling

At the agreed load (one user, one process, < 50,000 positions, <= 125 jobs per search):
- LinkedIn MCP saturates first by orders of magnitude (1-3 minutes per page). SQLite adds < 5 ms
  per chunk of 5 jobs.
- Within our storage, the existing JSON pipeline store (whole-file rewrite per job) saturates before
  SQLite. Out of scope here.
- SQLite: primary-key upserts are O(log n); 50,000 rows is ~10 MB. The exclusion tables are read in
  full once per chunk; at thousands of exclusions this stays < 5 ms. Fix if they grow large: query
  `WHERE company_key IN (...)` for the chunk's companies only.
- Store calls are synchronous inside `async def`, so they block the event loop for milliseconds;
  only lock contention from another process can block up to `BUSY_TIMEOUT_S` (FM-14). Fix if
  needed: `asyncio.to_thread`.
- More than one backend process is not supported (the JSON store is single-process); SQLite itself
  would serialize writers through its file lock.
- Browser: filtering is one pass over <= 500 rows per keystroke inside `useMemo`; sorting runs on
  the filtered rows (NFR-5).

## Deployment

Unchanged commands (repo CLAUDE.md, README):
- api, from the repo root: `uv sync --extra dev`; then
  `$env:MOCK_MCP="true"; $env:DATA_DIR="data"; uv run uvicorn backend.main:app --reload --port 8000`.
  Tests: `uv run pytest`.
- web, in `frontend/`: `npm install`, `npm run dev` (http://localhost:5173); `npm run build`
  (type check + bundle); `npx playwright install chromium` once; `npm test` (Playwright, starts its
  own mock-mode servers).
- Docker: `docker compose up --build`. No Dockerfile or compose change: the backend's `DATA_DIR` is
  `/app/data`, bind-mounted from `./data` (`docker-compose.yml:20-26`), so `reverse_recruiter.db`
  and its rollback journal land on the volume (NFR-8). `sqlite3` ships with `python:3.12-slim`. The
  repo's compose file has no healthchecks today; this job does not add any (repo wins).
- `frontend/playwright.config.ts`: both `webServer` entries change `reuseExistingServer: false` to
  `reuseExistingServer: !process.env.CI` (the gate runs with `CI=1`, so it always starts fresh
  servers); nothing else changes there.
- No Kubernetes (DEPLOY is docker).
- Gate commands: `docs/jobs-table-sqlite/checks.json` (api from the repo root, web from `frontend/`).
