# Briefing: search filters

## Architecture I expect
- Existing layered FastAPI backend plus React/Vite page; no new service, no new storage (JSON files stay).
- One shared pydantic model `SearchFilters` validates the request and the saved-search filters (422 on bad values).
- `SearchService.run_search` asks MCP for a date bucket and max pages, scores every job and upserts it into the pipeline, then filters by age, min score and work type, and sorts by age (newest first) then score descending.
- Work type is filtered on the backend from the parsed job text, not sent to MCP (unconfirmed schema).
- The Search page has four new inputs; Search and Save search send the same filter object; saved searches carry it.
- Playwright tests run against mock mode; the mock gateway gets varied dates and work types so filters are observable.

## Riskiest failure modes
1. Defaults hide everything: mock jobs are all "Remote" and "2 days ago", so the new defaults (7 days, 60, on-site/hybrid) would empty existing fixtures. Handled by varied mock data and tests that pin it.
2. Age text parsing ("2 days ago", "1 week ago", unknown text): wrong parsing silently drops or keeps jobs. Handled by a pure parser with boundary tests; unparsable jobs are kept and sorted last.
3. Hostile or stale values: bad numbers in the API or a hand-edited saved search reaching MCP. Handled by validation on both paths (422 `invalid_filters`) and an allowlist of keys to the gateway.

## Needs the most scrutiny
- `search_service.py`: filter placement (after upsert, so hidden jobs stay stored), the sort key, `merge_search_snapshot` behavior with a filtered list.
- The router's change from `model_dump` pass-through to an allowlist, and the 422 vs 503 mapping for saved runs.
- Explicit `null` (no restriction) versus omitted (default) in both the UI payload and the API.
- Playwright config: two servers, fixed ports, browser install, and that `npm ci` and the Docker build still work.
