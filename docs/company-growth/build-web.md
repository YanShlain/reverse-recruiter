STATUS: READY

## What was built
- `frontend/src/api/client.ts`: `JobRow` gains `headcount_growth_pct`, `fast_growing`.
- `frontend/src/components/JobTable.tsx`: exported `formatGrowth`; optional `hint` on `Column`; "Growth" column after Employees (sortable, nulls last via existing compare), with "Fast growing" badge.
- `frontend/src/components/DetailsPanel.tsx`: `details-growth` line with the same badge.

## Async states and error handling
No new async actions. Null growth renders an empty cell (table) or "—" (details). Saved column order is handled by the unchanged `loadOrder`.

## Decisions and trade-offs
Formatter shared by exporting from `JobTable.tsx`, as the workplan says. No CSS added; existing `.badge` is reused.

## Out-of-workplan change
`frontend/src/pages/SearchPage.tsx:125-135` (`handlePositionClick`) now ignores a late `getJob` response when the selected job changed or the panel was closed. Reason: the Flow 3 e2e race, where closing job 1001 and opening 1003 could be overwritten by a late 1001 response. No other behavior changed.

## Local check results
`npm run build` passes. Playwright not run locally (runs at the gate; needs the api service's mock data).
