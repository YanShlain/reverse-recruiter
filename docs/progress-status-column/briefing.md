# Briefing: Progress stage as the Status column, position link, favicon

## Architecture (existing repo, two services, no new ones)
- backend (FastAPI, repo root, `backend/`): `PipelineService` owns stage changes; every stage
  change writes a row to SQLite `applications` (`DATA_DIR/reverse_recruiter.db`) first, then the
  JSON pipeline record (`pipeline_jobs.json`).
- The Status the API returns = the position's latest `applications` row (greatest
  `status_changed_at`, `rowid` breaks ties), falling back to the JSON stage for jobs staged before
  the history existed. One helper applies this rule to every returned job.
- `ProgressStage` gains `rejected`; the whole lifecycle concept (`LifecycleState`, Apply, Confirm,
  Skip, dimming, the `submitted` alias) is deleted end to end.
- Search drops positions whose latest stage is `rejected`, per chunk, after fetching, so a reject
  made while a search streams still applies. `GET /pipeline` = every job with a stage.
- frontend (React/Vite): the Status cell is a button (stage or bold grey "N/A") that opens the
  details panel; Position is an `http(s)`-only `target=_blank rel=noreferrer` link; URL column,
  checkboxes, Apply, Review queue and sub-tabs are gone; `public/favicon.svg` suitcase.

## Three riskiest failure modes
1. **Migrating the live database (FM-1, FM-2).** SQLite cannot alter a CHECK, so `applications`
   is rebuilt (create new, copy, drop, rename) inside one `BEGIN IMMEDIATE` transaction; the
   "already migrated?" test runs after the lock is held, so two starts never double-migrate, and
   any error rolls back to the untouched old table. Tested on an old-schema file and with 4
   concurrent constructors: rows identical, CHECK accepts `rejected`.
2. **Wrong "latest" stage (FM-4, FM-5, FM-6).** The `(position_id, status)` key means re-setting
   an earlier stage refreshes its date instead of adding a row; equal timestamps would be random;
   legacy stages live only in JSON. Handled by one `ROW_NUMBER()` query ordered by date then
   `rowid`, and one overlay rule (SQLite wins, JSON fallback) used by both services.
3. **Rejected jobs leaking back into search, or the two stores diverging (FM-8, FM-9, FM-17).**
   The rejected filter reads stages per chunk; PATCH writes SQLite before JSON and maps a locked
   database to 503 with nothing written, so the shown status never disagrees with the history.

## What needs the most scrutiny in the generated code
- The migration: transaction boundaries with Python `sqlite3` (`isolation_level=None`, explicit
  `BEGIN IMMEDIATE`/`COMMIT`/`ROLLBACK`), the column list in `INSERT ... SELECT`, and that every
  connection is closed (Windows temp folders).
- That every code path returning a job (search rows, list, get, PATCH, interviews) goes through the
  same stage rule; no leftover `lifecycle_status` anywhere (`grep`).
- Tests that "updated" removed behavior: they must keep their intent (state survives a refetch, an
  unknown value is 422), not be deleted wholesale.
- UI: the `^https?://` guard on links, the Progress dropdown's "— not set —" option (the old
  `|| "applied"` default swallowed the first choice), and Playwright specs never staging mock jobs
  on the shared backend.
