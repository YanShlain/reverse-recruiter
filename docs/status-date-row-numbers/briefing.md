# Briefing: status date, Applied/Rejected look, row numbers

## Architecture
- Existing FastAPI + SQLite + JSON-file backend and React/Vite frontend; no new service, table or endpoint.
- The date is `applications.status_changed_at` of the position's latest row. A new store method `latest_status_dates()` uses the same window query and ordering as `latest_stages()`, so stage and date always come from the same row.
- `status_changed_at` (nullable string) is added to the entities and `JobRow`; it is overwritten from SQLite on every read, never trusted from the JSON file.
- The frontend formats it as `14 Dec 2026` in browser local time with a fixed month array, in a new sortable, filterable "Date" column shown on Pipeline only (`showDate` prop on `JobTable`).
- Row numbers are a fixed first column outside the reorderable column list, taken from each row's index in the `rows` prop before sort and filter, so they stick to the job. New search, refetch or the rejected drop rebuild them.
- Applied gets a plain style, Rejected bold `#495057`, through two CSS classes.

## Riskiest failure modes
1. Stage and date from different rows (FM-1): both queries share the same ordering (date, then rowid); a unit test inserts rows out of date order.
2. Numbers follow the display order instead of the job (FM-6): numbers come from a `Map<job_id, index+1>` built from the unsorted `rows`; Playwright sorts and filters and checks they stay.
3. Wrong or broken dates (FM-2, FM-4, FM-5): JSON-only stages get null (shown "—"), bad strings render "—" without crashing, and the local-date off-by-one near midnight is tested with a non-UTC time zone.

## Needs the most scrutiny
- `JobTable.tsx`: the `nextSort` change (newest first must not alter other columns), the `showDate` filtering of columns versus the saved order, and that the `#` column is outside drag, sort and filter.
- `_with_stage` / search override: the date must be assigned unconditionally, including null.
- Existing `status-column.test.ts` color assertion for Applied must change for the right reason only.
