STATUS: READY

## What was built
Round 3 fixes for review findings. `DetailsPanel.tsx`: `updateStage` and `addInterview` are wrapped in try/catch and show the server message in `<p role="alert" data-testid="details-error">`, cleared on the next success. `PipelinePage.tsx`: shows "Loading…" and an error alert (`query.error.message`) above the table, and `openDetails` falls back to the row data when `getJob` fails (same as SearchPage).

## Async states and error handling
- DetailsPanel.tsx `addInterview` / `updateStage`: try/catch, `error` state, input kept on failure.
- PipelinePage.tsx: `query.isLoading` and `query.isError` rendered; `openDetails` catch.

## Decisions and trade-offs
No new components or dependencies. The panel error is not reset when another job is selected (minor).

## Local check results
`npm run build` passes. Playwright not run in this round (the gate runs it).
