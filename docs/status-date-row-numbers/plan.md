# Plan: status date, Applied/Rejected look, row numbers

## Deliverable and layout
Changes inside the existing repo (no new services):
- Backend (`.`): `backend/infrastructure/sqlite/store.py` (new `latest_status_dates()` next to `latest_stages()`, same window query; existing method unchanged), `backend/domain/repositories.py`, `backend/domain/entities.py` and `backend/api/models.py` (`status_changed_at: str | None`), `backend/services/pipeline_service.py` and `search_service.py` (fill the field where the stage is filled).
- Frontend (`frontend/`): `src/api/client.ts` (type), `src/components/JobTable.tsx` (row-number column, optional Date column, status class per stage), `src/pages/PipelinePage.tsx` (enable Date), `src/index.css` (`.status-applied` normal text, `.status-rejected` bold `#495057`).

## Architecture
Same data flow as the Status column: SQLite `applications` latest row per position gives stage and date; the API adds `status_changed_at`; the table formats it as `14 Dec 2026` in browser local time. No schema change. Row numbers are assigned from the position in the server response array, before client sort/filter, so they stay with the job; a new fetch renumbers. On the Search page each new search renumbers 1..N (numbers derive from the stored results array, so tab switches keep them). When rejected jobs are dropped from the Search results on return, the array shrinks and the numbers close up to 1..N.

## Build order and tests
1. Backend: store method + service wiring, unit tests (latest row wins, null without a row, time order not insert order) and an API test on `GET /pipeline`.
2. Frontend: types, columns, CSS.
3. Playwright specs: Date only on Pipeline, "—" when empty, date sort/filter, Applied plain, Rejected dark grey, numbers in both tables unchanged after sort/filter, and a second search on the Search page renumbering from 1, and rejecting a job then returning to Search leaves 1..N without a gap.
Risk tests: stage re-set (latest row wins), JSON stage without `applications` row (no date), saved column order from `localStorage` still loads.

## How it runs
Unchanged: `uv run pytest`, `npm run build`, `npm test` (Playwright, mock mode), `uv run uvicorn backend.main:app`, `npm run dev`.

## Out of scope
Date history per job, editing the date, timezone settings, changing other stage colors, Date column in Search, Docker changes.

## Skipped
- Containers/Docker checks: nothing new to deploy; approved by the interviewer (non-functional defaults accepted, no corrections).
- Pagination, auth: not part of this change; approved by the interviewer (non-functional defaults accepted).
