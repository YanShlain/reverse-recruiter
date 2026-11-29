SPEC: Search filters (text, location, published age, min match score, work type, max pages)

Existing repo, existing layout. Services stay where they are: `api` = repo root (`backend/`), `web` = `frontend/`. This design describes the change against the current code (path:line from the code as read).

## Contract

- **api** (`.`, `backend/`): `POST /api/v1/search/` and saved searches accept and validate the new filters, apply them after scoring (age, min score, work type), sort results (newest published first, then match score descending), and still store every scored job in the pipeline.
- **web** (`frontend/`): Search page gets inputs for published age (days), minimal match score, work type (two checkboxes: on-site, hybrid) and max pages (1-5). All of them are sent with Search, stored with "Save search", and thus applied on re-run of a saved search. Playwright specs for the page (added to `frontend/`).
- **tests** (`tests/`, `frontend/e2e/`): pytest unit and integration tests, Playwright UI tests against the mock-mode backend.

Out of scope: remote work type, job type / experience level / easy apply UI, user-selectable sort, the 25-job cap (`search_service.py:42`), scorer changes, storage migration, CI.

## Constraints

| Field | Type | Range | Default | Cleared (explicit `null`) |
|---|---|---|---|---|
| `keywords` | str | 1-200 chars (existing: required) | - | - |
| `location` | str or null | max 200 chars | null | null |
| `max_days_old` | int or null | >= 1 (and <= 365) | 7 | no age restriction |
| `min_match_score` | number or null | 0-100 | 60 | no score restriction |
| `work_type` | list of `"on-site"` / `"hybrid"` | only those two values, duplicates removed | both | `[]` = no work type restriction |
| `max_pages` | int | 1-5 | 1 | not nullable |
| `use_llm` | bool | - | false | - |

- A field omitted from the request body gets its default. A field sent as `null` means "no restriction". This difference is the contract for the UI (cleared input sends `null`).
- Load: single user, one search at a time. The MCP server handles one tool call at a time; a first 25-job search takes 1-3 min, and more pages mean longer. The 25-job cap stays.
- Assumption: `job_type`, `experience_level`, `easy_apply`, `sort_by` stay in `SearchRequest` unchanged and keep being forwarded as before (the UI does not send them). `date_posted` is removed from `SearchRequest` because it is now derived from `max_days_old`.
- Assumption: work type is never sent to the MCP tool. The MCP schema for it is unconfirmed and may accept one value only, so the backend post-filters on the job's parsed `work_type`. (Builder may verify with `scripts/mcp_list_search_tool.py`; user-visible behavior must not change.)
- Assumption: MCP `date_posted` values are `past_24_hours`, `past_week`, `past_month` (`scripts/test_search_request.json:4` uses `past_week`). Builder confirms against the live schema if available; the post-filter on parsed age makes the result correct regardless.

## Acceptance Scenarios

### Examples
1. Given mock mode, When `POST /api/v1/search/` with `{"keywords":"engineer"}`, Then 200 and the rows contain only jobs published within 7 days, scored >= 60, with work type on-site or hybrid (or unknown), ordered newest first then score descending.
2. Given `{"keywords":"engineer","max_days_old":3,"min_match_score":0,"work_type":["hybrid"]}`, Then every returned row is hybrid and published within 3 days.
3. Given `{"keywords":"engineer","max_pages":3}`, Then the gateway `search_jobs` receives `max_pages: 3`.
4. Given a search with `max_days_old: 7`, Then the gateway receives `date_posted: "past_week"`; `max_days_old: 1` gives `past_24_hours`; 2-7 `past_week`; 8-30 `past_month`; >30 no `date_posted`.
5. Given `POST /search/saved` with all new filters, Then `GET /search/saved` returns them and `POST /search/saved/{id}/run` applies them (same result as the direct search).
6. Given the Search page with defaults, Then inputs show 7, 60, both checkboxes on, max pages 1; clicking Search posts `{max_days_old:7, min_match_score:60, work_type:["on-site","hybrid"], max_pages:1, ...}`.
7. Given jobs A (3 days, score 70), B (1 day, score 65), C (3 days, score 90), Then order is B, C, A.

### Boundaries
8. "7 days ago" and "1 week ago" are kept for `max_days_old=7`; "8 days ago" and "2 weeks ago" are dropped.
9. Score exactly 60 is kept for `min_match_score=60`; 59.9 is dropped. `min_match_score` 0 and 100 are accepted; -1 and 100.1 give 422.
10. `max_pages` 1 and 5 accepted; 0 and 6 give 422. `max_days_old` 1 accepted; 0 and -3 give 422.
11. "just now", "5 minutes ago", "3 hours ago" count as 0 days old (kept for any N >= 1). "1 month ago" = 30 days; "1 year ago" = 365 days.
12. `work_type: []` and `work_type: null` apply no work type restriction (remote jobs included).

### Traps
13. `work_type: ["remote"]`, `["onsite"]`, `"hybrid"` (string, not list), `[1]` give 422; nothing reaches the gateway.
14. `max_pages: "5; rm"`, `max_days_old: 2.5`, `min_match_score: "abc"`, `keywords` of 201 chars give 422.
15. A job with an unparsable `published` ("", "Be an early applicant") is kept and sorted after every job with a known age.
16. A job whose `work_type` is empty is kept by the work type filter. "Remote" is dropped when work type filter is active. "Hybrid" and "On-site"/"Onsite"/"On site" match their filters case-insensitively. "Hybrid, Remote"-style text matches hybrid.
17. Saved search created before this change (`{"keywords":"x","location":null,"max_pages":1}`) runs with defaults for the new fields.
18. Saved search file hand-edited with `"max_pages": 99` runs as 422 `invalid_filters`, not forwarded and not a 500.
19. Jobs hidden by the filters are still present in the pipeline (`GET /pipeline` lists them) after the search.

### Invariants
20. Every returned row satisfies all active filters; no returned row is older than N days, below the min score, or of an unselected work type.
21. Result order is non-decreasing in age (known ages first, unknown last), and within equal age non-increasing in `match_score`.
22. Every scored job (before filtering) is upserted into the pipeline, so filter changes never lose data.
23. Only validated, typed values are passed to `gateway.search_jobs`.

## Performance SLA

- Mock mode (`MOCK_MCP=true`), 5 jobs: `POST /api/v1/search/` p95 < 300 ms on a dev machine; test budget 2 s.
- Filter, parse and sort of 1,000 in-memory jobs (pure functions): < 50 ms; test budget 1 s.
- Live LinkedIn: not an SLA. Expect 1-3 min for the first 25-job search, roughly proportional to pages up to the 25-job cap, repeat searches fast thanks to `_cached_details` (`search_service.py:54`).
- Playwright suite in mock mode: whole suite < 60 s.

## API Contract

Error format is the repo's: HTTP errors from routers are `{"detail": {"error": code, "message": ...}}`; FastAPI validation errors are the default 422 `{"detail": [ ... ]}`.

### `POST /api/v1/search/` (exists: `routers/search.py:42`)
Request (`SearchRequest`, `api/models.py:13`):
```json
{"keywords": "software engineer", "location": "Berlin" ,
 "max_days_old": 7, "min_match_score": 60,
 "work_type": ["on-site", "hybrid"], "max_pages": 1, "use_llm": false}
```
Response 200: `list[JobRow]` (unchanged shape), already filtered and sorted.
Errors: 422 (validation), 401 `session_expired`, 503 `mcp_unavailable` / `linkedin_blocked` (existing mapping, `routers/search.py:54`).

### `POST /api/v1/search/saved` (exists)
Body `{"name": str, "filters": {...}}`. The router validates `filters` through `SearchFilters` (below) and stores the validated dump (so defaults are filled in and bad values give 422). Response: the saved search as today.

### `GET /api/v1/search/saved` (exists, unchanged)

### `POST /api/v1/search/saved/{id}/run?use_llm=` (exists: `routers/search.py:78`)
Loads the saved filters, validates them through `SearchFilters` (missing keys get defaults), runs the search. Errors: 404 `not_found` (existing), 422 `invalid_filters` for stored values that fail validation, plus the existing 401/503. Router maps `SearchServiceError.code == "invalid_filters"` to 422 and `"not_found"` to 404 only if not already so (check current behavior at `routers/search.py:84`: it currently maps everything but `session_expired` to 503; the test at `tests/integration/test_api_saved_search.py:25` shows the expected missing-id behavior, keep it).

### New shared model: `backend/domain/search_filters.py`
`SearchFilters(BaseModel)` with the fields in Constraints (except `use_llm`), `work_type: list[Literal["on-site","hybrid"]]` with a validator that removes duplicates, `extra="ignore"`. `SearchRequest(SearchFilters)` adds `use_llm` and the pass-through fields (`job_type`, `experience_level`, `easy_apply`, `sort_by`). Both the router and `run_saved` use it, so API and saved searches share one validation.

### Service/gateway contract
- `SearchService.run_search(filters: dict, ...)` keeps its signature. Keys absent from the dict mean "no restriction" at service level (existing unit tests call `run_search({"keywords": "x"})` at `tests/unit/test_search_speed_and_errors.py:172`); the API layer and `run_saved` fill in defaults via `SearchFilters`.
- Gateway `search_jobs(filters)` (`gateway.py:328`) receives only: `keywords`, `location`, `date_posted` (derived), `max_pages`, plus the existing pass-through keys when not null. The service removes `max_days_old`, `min_match_score`, `work_type` before the call. The gateway keeps its own `None` stripping and `max_pages` default.
- Health: existing `GET /api/v1/health` (no `/healthz` in this repo).

## Data Model

Storage is the existing JSON files under `DATA_DIR` (`CLAUDE.md`: `pipeline_jobs.json`, `saved_searches.json`, `settings.json`), written atomically through `infrastructure/json/atomic.write_json_atomic`. No new file and no schema change.

- `saved_searches.json` entries: `filters` is a free dict already (`domain/entities.py:68`). New keys inside it: `max_days_old`, `min_match_score`, `work_type`, `max_pages`. Old entries lack them and are read with defaults (validated at run time, not migrated).
- `pipeline_jobs.json`: unchanged. Hidden jobs are still upserted (`pipeline.upsert_from_search`, `search_service.py:45`).

## Invariants

| Invariant | Mechanism |
|---|---|
| Invalid filter values never reach MCP | pydantic `SearchFilters` validation in the API layer (422), and again in `run_saved` for stored filters |
| Hidden jobs remain stored | upsert happens in the scoring loop before the filter step; filtering is applied to the returned list only |
| Order: age then score | single sort key `(age is None, age or 0, -(score or 0))` in `SearchService`, covered by unit tests |
| JSON file safe | existing single process, store-level lock and atomic write; no new writers |
| No check-then-act | the filter step is a pure function of the list; no state read between check and use |

## Security

- Trust boundary: browser to API (untrusted), API to MCP (trusted server, untrusted content in job text).
- Server-side validation (Constraints table) for every field; the UI limits are convenience only. Free-text `keywords` and `location` are length-limited and passed as a typed string argument in a JSON-RPC call (no shell, no URL building here).
- Abuse: huge `max_pages` (blocked: <= 5, the 25-job cap remains); wrong types or injected strings in numeric fields (422); unknown `work_type` values (422, never forwarded); hand-edited `saved_searches.json` with bad values (re-validated on run, 422); extra unknown keys in the body (ignored, never forwarded because the gateway receives only allowlisted keys from the service).
- Job text used for filtering (`published`, `work_type`) is only parsed by regex with bounded patterns; no eval.
- Allowlist: `SearchService` builds the gateway arguments from the validated model, not from the raw dict (this changes the current `body.model_dump` pass-through at `routers/search.py:47`).

## Failure Modes

- FM-1: Invalid values (`max_pages` 0/6, `max_days_old` 0, `min_match_score` 101, unknown or non-list `work_type`, over-long keywords). Expected: 422, gateway not called, no pipeline change.
- FM-2: Unparsable or empty `published` text. Expected: job kept, sorted after all jobs with a known age, no exception.
- FM-3: Old saved search without the new keys. Expected: runs with defaults 7 / 60 / both work types / max_pages from the entry.
- FM-4: Stored saved-search filters invalid (hand-edited file). Expected: 422 `invalid_filters`, gateway not called, no 500.
- FM-5: Every job filtered out. Expected: 200 with `[]`, all scored jobs still stored in the pipeline, UI shows an empty table (no error).
- FM-6: Explicit `null` vs omitted. Expected: omitted gets the default; `null` for `max_days_old` / `min_match_score` removes that restriction; cleared UI fields send `null`.
- FM-7: Scorer returns no score (`match_score` None). Expected: treated as 0 for the min score filter and for sorting; never raises.
- FM-8: Work type text variants ("On-site", "Onsite", "On site", "Hybrid", "Remote", "Hybrid, Remote", empty). Expected: normalized (lowercase, strip spaces/hyphens), substring match on `onsite` / `hybrid`; empty is kept; remote-only is dropped when a restriction is active.
- FM-9: Age text variants ("Reposted 2 days ago", "1 day ago", "2 weeks ago", "3 months ago", "just now", "30+ days ago", "Hace 2 días"). Expected: English patterns parsed (minute/hour/day/week/month/year, singular and plural, with or without a "Reposted" prefix); anything else is unparsable per FM-2.
- FM-10: MCP down, session expired or bot check during a multi-page search. Expected: existing error mapping unchanged (503 / 401 / `linkedin_blocked`); no partial results returned.
- FM-11: Slow search with 5 pages (minutes). Expected: UI shows "Searching…" and disables the Search button; the API does not time out earlier than the existing client allows; a failure shows the error banner.
- FM-12: Duplicate or reordered `work_type` values. Expected: deduplicated; same result as the unique list.
- FM-13: Two searches at nearly the same time (double click). Expected: UI disables the button while loading; on the server, store writes remain atomic and last-writer-wins on the snapshot (existing behavior).
- FM-14: Filtering changes which jobs the snapshot contains. Expected: `merge_search_snapshot` (`search_service.py:48`) receives the filtered list; builder verifies it does not drop or reset state of stored jobs that are not in the list (existing note: "Re-running a search merges rather than resets"). If it does, pass the full list to merge and filter afterwards.
- FM-15: Playwright cannot run (browsers not installed, port busy). Expected: the config starts its own servers on fixed ports with `reuseExistingServer: false`, and the gate has an explicit `npx playwright install chromium` step so failure is visible, not silent.

## Scaling

Single user, one search at a time. The component that saturates first is the MCP server (one tool call at a time, one shared browser); more pages scale linearly. Existing fix: caching of the profile (30 min) and stored job details. Filtering and sorting are in memory over at most 25 jobs and cost nothing. Not needed: replicas, queues. If searches ever need to be longer than a request timeout, the fix would be an async job with polling; out of scope.

## Deployment

Unchanged: the existing `docker-compose.yml` (backend :8000, frontend :5173, mock mode by default) and the existing Dockerfiles; no new service, no new env var. The frontend Dockerfile keeps running the app as before; Playwright and its browsers are dev-only and are not installed in the images (devDependency only; if the image runs `npm ci --omit=dev` nothing changes, otherwise the browser download is skipped by `PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1` in the Dockerfile only if the builder sees `npm ci` install it; check `frontend/Dockerfile`).

Local run (existing):
```
uv sync --extra dev
$env:MOCK_MCP="true"; $env:DATA_DIR="data"; uv run uvicorn backend.main:app --reload --port 8000
cd frontend; npm install; npm run dev
```
Tests:
```
uv run pytest
cd frontend; npm run build; npx playwright install chromium; npm test
```

### Layout conventions (existing repo wins)
- api: uv project at the repo root, code in `backend/`, entry `backend.main:app`, tests in `tests/unit` and `tests/integration`, health at `/api/v1/health`. No ruff/mypy are configured, so none are added to the gate.
- web: Vite + TypeScript in `frontend/`. `npm run build` is the type check. This job adds `@playwright/test` as devDependency, `frontend/playwright.config.ts`, `frontend/e2e/*.spec.ts`, and the script `"test": "playwright test"`. The Playwright config `webServer` array starts the backend (`uv run uvicorn backend.main:app --port 8000` from the repo root with `MOCK_MCP=true`, `DATA_DIR` a temp folder) and `npm run dev -- --port 5173`. No Vitest is added (not requested).

### Frontend details
- UI test ids (used by the Playwright specs): `search-keywords`, `search-location`, `max-days`, `min-score`, `work-onsite`, `work-hybrid`, `max-pages`, `search-button`, `save-search-button`, `results-table` (existing `JobTable` rows are found by role).
- Inputs: `max-days` and `min-score` are `type=number` (min 1 / 0-100), cleared means `null` is sent; `max-pages` is a number input or select 1-5 (always a value, default 1). Checkboxes `work-onsite` / `work-hybrid` map to `"on-site"` / `"hybrid"`; none checked sends `[]`.
- `api.search` / `api.saveSearch` in `frontend/src/api/client.ts` keep their `Record<string, unknown>` signatures; a typed `SearchFilters` interface is added next to them. `SearchPage.tsx:34` and `:66` build the body from the same state object so Search and Save send identical filter keys (the hard-coded `max_pages: 1` goes away).
- Saved search buttons keep running by id (`api.runSaved`); the server applies the stored filters. Optionally filling the form from a saved search is not required.
- Mock data: `MockLinkedInGateway` (`gateway.py:368`) must return jobs that make the filters observable in mock mode: varied `published` (e.g. "5 hours ago", "1 day ago", "2 days ago", "3 weeks ago") and `work_type` (On-site, Hybrid, Remote), and by default at least two jobs that pass the defaults (7 days, score >= 60, on-site/hybrid) so existing fixtures (`tests/conftest.py:31`, which takes two rows from a default search) keep working. Today all five mock jobs are "2 days ago" and "Remote" (`gateway.py:396-399`), which would filter everything out. `get_job_details` currently uses one fixed description; keep scores reachable above and below 60 (vary descriptions or rely on the scorer), the tests task decides the data and pins the expectations.
