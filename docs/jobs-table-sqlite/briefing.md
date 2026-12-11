# Briefing: Jobs table columns, filters, exclusions and SQLite storage

## Architecture
- Same two services: FastAPI backend (repo root, package `backend/`) and React/Vite frontend (`frontend/`). The browser only talks to `/api/v1`.
- New SQLite file `DATA_DIR/reverse_recruiter.db` (stdlib `sqlite3`, no new dependency) next to the existing JSON pipeline store, which stays as is.
- Five tables: `positions` (PK position_id), `applications` (PK position_id + status), `excluded_companies` (PK normalized company key), `excluded_positions` (PK position_id), `last_search` (single row, `CHECK id = 1`).
- Every write is one `INSERT ... ON CONFLICT` statement in its own committed transaction: idempotent, no check-then-act, durable before the response.
- `SearchService` drops excluded ids before fetching, upserts every fetched job into `positions` per chunk, then removes excluded companies/ids from what is shown. `PipelineService` writes an `applications` row when a progress stage is set.
- New endpoints: `POST /exclusions/companies`, `POST /exclusions/positions`, `GET /search/last`; the three saved-search endpoints are deleted.
- UI: two columns removed; a filter row under the headers (browser-only, on loaded rows); Score/Growth highlights; X buttons on Company and Position; the form reloads the last search.

## The three riskiest failure modes
1. **Double click / concurrent writes on the same key (FM-1, FM-4).** Two X clicks or two upserts race. Handled by primary keys plus `ON CONFLICT DO NOTHING/UPDATE`; `created` comes from `rowcount` of that same statement; a 5 s busy timeout absorbs SQLite lock contention, and a lock held longer returns 503 `storage_unavailable` instead of a 500 (FM-14).
2. **Excluded items leaking back into results (FM-2, FM-10, FM-11, FM-12).** Case/space variants of a company, an id excluded mid-stream, or a search already running. Handled by one `company_key()` normalizer used on both write and read, id filtering in `start` (never fetched), and re-reading both exclusion sets on every chunk before the yield.
3. **Status history semantics (FM-5, FM-6, FM-7).** Writing lifecycle states, duplicating a status, or writing `applied` when apply did not actually set it. Handled by the composite key and `DO UPDATE SET status_changed_at` only, a `CHECK` on the six progress stages, and calling `record_status` only where the service actually changed `progress_stage`.

## What needs the most scrutiny in the generated code
- Any SQL built with f-strings, or a `SELECT` before an `INSERT` (check-then-act).
- Connections not closed (Windows temp-dir cleanup) or `BUSY_TIMEOUT_S` bound as a default argument (breaks FM-14).
- `iter_chunks`: upsert happens for every fetched job, but filtering happens before `merge_search_snapshot` and the yield.
- Frontend null handling: `null < 50` is true in JavaScript (FM-16); numeric filter with empty/NaN input (FM-22); select-all and X must keep `selected` consistent with visible rows (FM-20).
- Test isolation in Playwright: the shared `DATA_DIR` means the last-search stub fixture must be used by every other spec.
