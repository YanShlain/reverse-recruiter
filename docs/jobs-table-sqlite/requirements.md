DECISION: ACCEPT
TITLE: Jobs table columns, filters, exclusions and SQLite storage
KIND: fullstack
DIFFICULTY: medium
CONFIDENCE: high
LANGUAGE: python
STACK: existing repo stack: Python 3.12 + FastAPI + pydantic with uv (repo root, package backend/), React 18 + Vite + TypeScript + TanStack Query (frontend/), Playwright e2e; new tables in SQLite (stdlib sqlite3)
SERVICES: api:python@., web:react@frontend
STORAGE: sqlite
DEPLOY: docker

## Original brief
See `brief.md` (8 requirements plus a screenshot of the "Saved:" list to remove).

## Clarifications

| # | Question | Answer | Source |
|---|---|---|---|
| 1 | Stack | Keep the repo's stack; no new frameworks | default (not asked) |
| 2 | Which RDBMS | SQLite | user |
| 3 | Deploy | Repo already ships `docker compose up --build`; keep it working, nothing new | default (not asked) |
| 4 | Company X: hide too? | Hide now and later: store in excluded table and filter out of current and future search results | user |
| 5 | Position X: hide too? | Hide by position id: remove from current table, skip that id in future searches | user |
| 6 | `applications` semantics | Row per status: key = position id + status; new status adds a row with its date; repeating a status updates its date | user |
| 7 | Filters: client or server | Shown rows only, in the browser | user |
| 8 | Most recent search | Reload into the form when the page opens; delete saved-search endpoints; ignore `saved_searches.json` | user |
| 9 | Status values | Progress stages only: applied, screening, interview, offer, hired, withdrawn | user |
| 10 | `positions.description` | The position name (e.g. "Backend developer"), not the posting text | user |
| 11 | Undo of exclusions | No, out of scope | user |
| 12 | Non-functional targets (durability, concurrency, performance, scale, security, observability, how it runs) | Accepted as proposed | user |
| 13 | Confirmation dialog on X | No dialog | user |
| 14 | Migrate existing `pipeline_jobs.json` into SQLite | No migration | user |
| 15 | Service layout | Python service is the repo root (`api:python@.`), frontend in `frontend/` | user |

## Requirements

### Functional
- FR-1: The results table has no "Company size" and no "Salary" column. Other columns (including Employees) stay.
- FR-2: Every column header has a filter control. Text columns: case-insensitive "contains". Numeric columns (Applicants, Employees, Growth, Score): minimum and maximum. Filters combine with AND and apply only to the rows already loaded, in the browser. Clearing a filter restores the rows.
- FR-3: A Growth value > 20 shows a light green background and bold dark green font. 20 and below: no highlight.
- FR-4: A Score value > 70 shows light green background and bold dark green font; a Score < 50 shows a light red background; 50 to 70 inclusive: no highlight. Scale is 0-100 as shown today.
- FR-5: The Company cell has an "X" button (no confirmation). Clicking it inserts the company into table `excluded_companies` (company unique; a second click creates no second row and returns no error), removes that company's rows from the current table, and the company's jobs are filtered out of every later search's results.
- FR-6: The Position cell has an "X" button (no confirmation). Clicking it inserts company, position and position id into `excluded_positions` (position id unique; repeat is not an error), removes that row from the current table, and that position id is skipped in later searches.
- FR-7: Every job a search retrieves is upserted into `positions` (`position_id` primary key, `company`, `position`, `description`), where `description` holds the position name. Re-seeing an id updates the row; no duplicate is created.
- FR-8: Table `applications` has `position_id`, `company`, `position_name`, `status`, `status_changed_at`, composite key (`position_id`, `status`). When a job's progress stage is set (applied, screening, interview, offer, hired, withdrawn; including the `applied` set by `POST /apply`), a row is inserted for that status with the date; if the row for that id and status exists, only its date is updated. Lifecycle states (in_progress, submitted, skipped, rejected) are not written.
- FR-9: The "Saved:" list, the save-search button, the saved-search endpoints (`GET|POST /search/saved`, `POST /search/saved/{id}/run`) and their UI are removed; `saved_searches.json` is ignored. Clicking Search stores the search just used as the single most recent search, replacing the previous one. Opening the page fills the form with it.

### Non-functional
- NFR-1: Persistence: the new tables survive a backend restart. Each write is committed before the HTTP response returns.
- NFR-2: Concurrency: two simultaneous writes of the same key (double click on X, a search upserting the same id) leave exactly one row and return no 5xx.
- NFR-3: Performance: X-click endpoints p95 under 200 ms; storing the jobs of a search adds under 1 s per 100 jobs (single user, local).
- NFR-4: Security: all SQL uses bound parameters; company and position text is stored as data and rendered escaped. No auth (single-user local tool, as today).
- NFR-5: Scale: single user, under 50,000 rows in `positions`; filtering stays under 100 ms at 500 loaded rows.
- NFR-6: Observability: new endpoints go through the existing request-logging middleware; `/api/v1/health` and `/ready` keep working.
- NFR-7: Existing tests stay green (saved-search tests are removed with the feature); new behavior has new unit, integration and Playwright tests.
- NFR-8: Docker: `docker compose up --build` still works and the SQLite file sits on the mounted `DATA_DIR` volume.

## Assumptions
- SQLite file `DATA_DIR/reverse_recruiter.db`; `pipeline_jobs.json` stays, nothing is migrated.
- Score and Growth are numbers on the displayed scale (0-100 / percent).
- Only the UI drops "Company size" and "Salary"; backend fields stay.
- The most recent search lives in a single-row SQLite table, exposed by a small GET/PUT-style endpoint (exact shape is a design detail).
- Excluded company matching is exact on the stored company text, case-insensitive.
- Source branch `dev`; job branch `feature/jobs-table-sqlite`.

## Change log
None (first version of this job; replaces the rejected run `jobs-table-storage`, whose answers still apply).

## Notes
- Brief and answer files contain no instructions addressed to an AI.
- Workspace CLAUDE.md lists a `jobs-table-storage` job as in progress with some of this design; this job supersedes it with the corrected layout.
- The repo earlier chose JSON over SQLite; this brief asks for an RDBMS and the user confirmed SQLite.
