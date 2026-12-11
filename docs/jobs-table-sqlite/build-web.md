STATUS: READY

## What was built
- `frontend/src/api/client.ts`: saved-search calls and type removed; added `getLastSearch`, `excludeCompany`, `excludePosition`, `LastSearch`.
- `frontend/src/components/JobTable.tsx`: Company size and Salary columns removed; filter row (`filter-row`, text "contains" inputs and min/max number inputs with the design's names and test ids); Score and Growth `hl-good`/`hl-bad` cell classes; X buttons in Company and Position cells (disabled while pending, only rendered when handlers are passed, so the Pipeline page has none); select-all acts on visible rows.
- `frontend/src/pages/SearchPage.tsx`: Save search button, success/error lines and "Saved:" list removed; form filled once from `GET /search/last` on mount; exclusion handlers remove rows and selection on success.
- `frontend/src/index.css`: highlight, filter and X styles; `.saved-list button` removed. `playwright.config.ts`: `reuseExistingServer: !process.env.CI`.

## Async states and error handling
- Last-search load: `SearchPage.tsx` useEffect, failure or `null` keeps the defaults silently (Flow 1).
- Exclusions: `excludeCompany` / `excludePosition` in `SearchPage.tsx`; failure sets the `.error` banner and keeps rows; `JobTable.tsx` `runExclude` disables the X button while the request runs.
- Server messages come through `errorFrom` in `client.ts`. All values render as text.

## Decisions and trade-offs
- Filter row is a second `<tr>` in `<thead>`, so filter input events never reach the sortable/draggable header cells.
- Number filters: empty or NaN bound ignored, null value fails a set bound, bounds inclusive.

## Local check results
- `npm run build`: pass.
- `npx playwright test e2e/jobs-table.test.ts`: 15 passed, 2 failed (scenario 14 and 15, X company / X position). They need `POST /exclusions/*`, which the parallel api builder owns; expected until the branches are merged.
