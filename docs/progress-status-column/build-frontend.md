STATUS: READY

## What was built
- `frontend/public/favicon.svg` (suitcase) and the icon link in `frontend/index.html`.
- `client.ts`: `JobRow` without `lifecycle_status`/`dimmed`; `apply` and `confirm` removed; `listPipeline()` takes no arguments.
- `JobTable.tsx`: Status column (key `progress_stage`, `status-button`, `N/A` + `status-na`), Position link (`^https?://`, else text), URL column and all checkboxes/selection/dimmed removed, `onPositionClick` renamed `onStatusClick`.
- `DetailsPanel.tsx`: Status select removed; Progress select (`details-progress`) with `rejected` and a disabled "— not set —" option.
- `SearchPage.tsx`: Apply button/mutation/selection removed; `openDetails` copies only `progress_stage` to the row.
- `PipelinePage.tsx`: one table, query key `["pipeline"]`. `App.tsx`: "Review queue" link removed. `applyBatch.ts` deleted. `index.css`: `.status-btn`, `.status-na` added; `.dimmed`, `.subnav`, `.review` removed (no other users).

## Async states and error handling
Unchanged from the existing app: the search stream keeps loading/error/stopped state in `SearchPage.tsx`; `api/client.ts` `errorFrom` turns error responses into messages. Opening details (`openDetails`) falls back to the row data if `GET /pipeline/<id>` fails on the Search page. All values render as React text; the position URL is only used as `href` when it matches `^https?://`.

## Decisions and trade-offs
- Pipeline page `openDetails` does not catch a failed `getJob` (as before); kept surgical.
- Playwright not run: the worktree has the old backend; ports not checked since `npm test` was not run.

## Local check results
`npm run build` (tsc -b + vite build) passes.
