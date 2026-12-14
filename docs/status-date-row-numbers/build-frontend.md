STATUS: READY
(Earlier dispute on results-table.test.ts was upheld; its `headers()` helper now skips "#".)

## What was built
- `client.ts`: `status_changed_at?: string | null` on `JobRow`.
- `index.css`: `.status-applied` (400, inherited color), `.status-rejected` (700, #495057).
- `JobTable.tsx`: status button classes per stage; `formatStatusDate` (fixed month array, local date, "—" for null/invalid); new `Date` column (sort by instant, nulls last, first click descending via `nextSort` 4th arg `firstDir`, menu labels "oldest → newest" / "newest → oldest", list filter on formatted date); `showDate` prop hides it by default; fixed first `#` column with `row-number` cells numbered from a `Map<job_id, index+1>` over `rows` (no sort, filter, drag).
- `PipelinePage.tsx`: passes `showDate`.

## Async states and error handling
No new async action. Unparsable dates render "—" and never throw (`JobTable.tsx` `formatStatusDate`).

## Decisions and trade-offs
- `firstDir` / `sortLabels` are optional `Column` fields rather than special-casing the date key.
- The `#` header has no `draggable`, so it is not a drag target (dropping on it does nothing).

## Local check results
- `npm run build`: passes.
- `npm test` (Playwright, merged backend): full run passed; `status-date-row-numbers.test.ts` 16/16 on a re-run.
