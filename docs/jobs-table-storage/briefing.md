# Briefing: Jobs table columns, filters, exclusions and SQLite storage

## Architecture
- Same two services: FastAPI backend in `backend/`, React + Vite UI in `frontend/`. The browser talks only to `/api/v1`.
- New SQLite file `DATA_DIR/reverse_recruiter.db` (stdlib `sqlite3`) with `positions`, `applications`, `excluded_companies`, `excluded_positions` and a one-row `last_search`. The JSON pipeline store stays as it is.
- One `SqliteStore` in `backend/infrastructure/sqlite/`: one short connection and one transaction per call, bound parameters only, every write an `INSERT ... ON CONFLICT`, so repeats are idempotent and the database settles races.
- `SearchService` drops excluded position ids before fetching, upserts every fetched job into `positions` once per chunk of 5, and removes excluded companies (compared by `strip().lower()`) before it returns the chunk.
- `PipelineService` writes an `applications` row (key: position id + status) whenever a progress stage is set, including the `applied` that `POST /apply` sets. Lifecycle states are never written.
- New endpoints: `POST /exclusions/companies`, `POST /exclusions/positions`, `GET /search/last`. `POST /search/` saves its own body as the last search. The saved-search endpoints are deleted.
- UI: two columns removed, a filter row under the headers (text "contains", numeric min/max; filters only the loaded rows, in the browser), green/red highlight classes on Score and Growth, X buttons in the Company and Position cells, and the form filled from the last search.

## Three riskiest failure modes
1. **Double click and concurrent writes (FM-1, FM-4).** Two X clicks, or a search writing the same id from two places, could create duplicates or a 500. Handled by primary keys plus `ON CONFLICT`, with no select before the insert. `created` comes from the same statement's `rowcount`, and a 5 s busy timeout covers lock contention. Tests: concurrent POSTs and threaded upserts end with exactly one row and no exception.
2. **Exclusions leaking back into results (FM-10, FM-11, FM-12, FM-2).** Case and space variants, an X clicked during a streaming search, or the plain-JSON path skipping the filter. Handled by one `company_key()` used on both write and read, ids filtered in `start()` before any fetch, and the company set re-read for every chunk before `merge_search_snapshot` and the yield.
3. **Applications history semantics (FM-5, FM-6, FM-7, FM-23).** Lifecycle states slipping in, a repeated status adding a row, `POST /apply` writing `applied` for a job that already had a stage, or a foreign key failing for pipeline jobs stored before this job. Handled by a composite primary key with an update of the date only, a CHECK on the six stages, writes only where the code actually sets a stage, and no foreign keys.

## What needs the most scrutiny in the generated code
- No SQL is built with f-strings, every connection is closed, and the busy timeout is read at call time.
- `iter_chunks`: positions are upserted for every fetched job, including excluded companies, but excluded companies never reach `merge_search_snapshot` or the response.
- JS highlight code: `null < 50` is true in JavaScript, and the boundaries are strict (70 and 20 are not highlighted, 50 is not red).
- Filter and selection interplay: select-all covers only the visible rows, and X removes rows from the selection, so Apply never opens tabs for hidden jobs.
- Playwright isolation: one shared `DATA_DIR` per run, so specs must stub `GET /search/last` and only X their own stubbed companies.
- Removing saved searches cleanly: routes, service, store, entity, client calls, CSS and tests, with no orphans left behind.
