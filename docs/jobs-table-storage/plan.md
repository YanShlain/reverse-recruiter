# Plan: jobs-table-storage

## Deliverable and layout
Changes in existing folders only: `backend/` and `frontend/src`.
- Add `backend/infrastructure/sqlite/` (connection, schema creation, stores for `positions`, `applications`, `excluded_companies`, `excluded_positions`, last search).
- Add store interfaces in `backend/domain/repositories.py`; wire in `backend/api/dependencies.py` and `reset_dependencies()`.
- Add router `backend/api/routers/exclusions.py` (company and position X, last search); register in `backend/main.py`. Remove saved-search endpoints from `routers/search.py`, plus `SavedSearchService` and the JSON saved-search store.
- Edit `SearchService`: upsert positions, drop excluded companies and position ids. Edit `PipelineService`: write `applications` rows when a progress stage is set.
- Edit `frontend/src/components/JobTable.tsx` (drop two columns, header filters, highlights, X buttons), `pages/SearchPage.tsx` (remove Saved list and save button, load last search), `api/client.ts`.
- Docs: update `CLAUDE.md` and `README.md` endpoint lists.

## Architecture
Browser calls `/api/v1` only. New SQLite file `DATA_DIR/reverse_recruiter.db` holds the four tables plus a single-row last-search table; existing JSON pipeline store stays. SQLite: confirmed by the user, no server needed, fits single user. Writes use `INSERT ... ON CONFLICT` so repeats are idempotent. Filters run in the browser on loaded rows.

## Build order and tests
1. SQLite stores + unit tests (upsert, uniqueness, composite key, restart persistence).
2. Hook into search and progress changes; integration tests per endpoint; remove saved-search code and tests.
3. UI: columns, filters, highlights (boundaries 20, 50, 70), X buttons, last search; Playwright tests.
Risk tests: duplicate X click, same job in two searches, concurrent writes, quotes/apostrophes in names, boundary values, excluded items absent from later searches, repeated status updates only the date.

## How it runs
Local: `uv run uvicorn backend.main:app`, `npm run dev`. Docker: `docker compose up --build`, DB on the data volume. Gate: `uv run pytest`, `npm run build`, `npm test`.

## Out of scope
Undo of exclusions, migration of JSON data to SQL, server-side filtering, auth, new columns, lifecycle states in `applications`.

## Skipped
- Undo of exclusions: approved by the interviewer.
- Migration of existing JSON data into SQLite: proposed: ask the interviewer (nothing in the brief needs it).
- Confirmation dialog on X: proposed: ask the interviewer.
