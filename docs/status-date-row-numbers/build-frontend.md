STATUS: BLOCKED
DISPUTE: frontend/e2e/results-table.test.ts (tests "Employees column shows the LinkedIn count..." and "dragging a header reorders...") - its `headers()` helper keeps every non-empty `th` text, so the design's fixed first header "#" (design.md User Flows 1: "`#` is always first"; FR-6) shows up in the list. The first test then does `cols.indexOf("Employees") + 1`, which is off by one because the list already contains "#"; the second expects `before.slice(0, 2)` to equal ["Company", "Position"] but gets ["#", "Company"]. Both tests need the helper to skip "#" (for example `.filter((t) => t && t !== "#")`) and the first test's `+ 1` to stay; they are not in the frontend's files, so I did not touch them.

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
- `npx playwright test` (81 passed, 2 failed): the two failures are the disputed `results-table.test.ts` tests above. `status-date-row-numbers.test.ts` and `status-column.test.ts` pass. Backend field `status_changed_at` not needed for those (stubbed).
