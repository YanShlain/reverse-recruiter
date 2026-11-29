STATUS: READY

## What was built
- `frontend/src/api/client.ts`: `SearchFilters` interface (`api.search`/`api.saveSearch` signatures unchanged).
- `frontend/src/pages/SearchPage.tsx`: inputs for max age (days, default 7), min match score (60), on-site / hybrid checkboxes (both on), pages (1-5, default 1), with the design's test ids. One `filters` object feeds both Search and Save search. Cleared age/score send `null`; work type is a list (`[]` when both are off). Results are wrapped in `data-testid="results-table"`.
- `frontend/playwright.config.ts`: chromium only, one worker, two `webServer` entries (backend `uv run uvicorn` on 8000 with `MOCK_MCP=true` and a temp `DATA_DIR`; Vite on 5173), `reuseExistingServer: false`. `npm test` = `playwright test`.
- `@playwright/test` devDependency, `frontend/.gitignore` (node_modules, dist, test-results, playwright-report, tsbuildinfo), `frontend/.npmrc` (`legacy-peer-deps=true`).

## Async states and error handling
- `SearchPage.tsx` `runSearch`: `loading` state, button disabled and "Searching…" while loading, `error` banner on failure, inputs kept. Existing behavior, reused. Server messages come from `request()` in `client.ts`.
- Values render as React text; number input min/max is convenience only, the server validates.

## Decisions and trade-offs
- `.npmrc legacy-peer-deps=true`: `npm ci` already failed on the committed tree (vite 8 vs `@vitejs/plugin-react` 4 peer range). This makes `npm ci` and the Docker `npm install` resolve; no dependency upgrades.
- The worktree started on `main` (README only); I reset the branch to `feature/search-filters` to get the spec and tests.
- Did not touch `JobTable`, `Dockerfile` or CSS (toolbar already wraps).
- Saved search sends `filters` without `use_llm` (as before).

## Local check results
- `npm ci`, `npm run build`, `npx playwright install chromium`: pass. `npm test` starts both servers and runs the specs.
- Ports 8000/5173 were held by the user's own dev servers, so I ran the suite through a temporary copy of the config on ports 8190/8080 (8080 is in the backend CORS list; the copy was deleted).
- Against this worktree's backend (no new filters yet): 7 pass, 4 fail. The 4 fail only because the backend lacks filtering and varied mock data (row counts): `saved-search` scenario 5, `default search shows only the matching jobs`, `clearing every restriction shows all five mock jobs`, `a score no job reaches ... (FM-5)`.
- Passing: defaults sent, every edited filter sent, cleared age/score null, both boxes off `[]`, Searching/disabled state, API failure banner, cleared fields saved as null.

## Round 2
- `frontend/src/api/client.ts` `request()`: FastAPI 422 `detail` lists now become "field: msg; ..." messages instead of "Request failed".
- `frontend/src/pages/SearchPage.tsx`: failed save shows its error in an `.error` banner, success shows "Saved" (`save-search-success`), and the Save button is disabled while saving.
- Local check: `npm run build` passes.
