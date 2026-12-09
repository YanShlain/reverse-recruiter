SPEC: Company headcount growth (Fast growing) from LinkedIn Premium insights

Existing repo. Every section below says what exists (path:line) and what this job adds or changes.
No new service, store, endpoint, env var besides the threshold, container or network dependency.
SyncGTM is dropped (requirements.md, answers-1.md); nothing from the brief's SyncGTM part is built.

## Contract

| Service | Folder | Responsibility in this job |
|---|---|---|
| api (python) | repo root: `backend/`, `tests/`, `pyproject.toml` | Parse "Company-wide / 2 year growth" from the job text already returned by mcp-server-linkedin; expose `headcount_growth_pct` and `fast_growing` on `Job`, `PipelineJob`, `JobRow`; refetch stored jobs that lack the Premium insights block (FR-12); mock data; docs (README, CLAUDE.md). |
| web (react) | `frontend/` | Sortable "Growth" column with a "Fast growing" tag in `JobTable.tsx`; growth line in `DetailsPanel.tsx`; types in `client.ts`. |

Layout conventions (repo wins over the factory defaults):
- The repo is the project. The api service is the repo root (`backend/` package, entry point `backend.main:app`, tests in `tests/unit` and `tests/integration`, uv project in `pyproject.toml`). The web service is `frontend/` (Vite + React 18 + TS; `npm run build` is the type check; `npm test` runs Playwright in `frontend/e2e/`, mock mode, own servers on :8000/:5173). `docs/`, `factory/`, `data/` are never service folders.
- Backend layering stays: pure parsing in `backend/domain/`, use cases in `backend/services/`, adapters in `backend/infrastructure/`, HTTP in `backend/api/`.
- No new env var other than `FAST_GROWING_THRESHOLD_PCT`. Data stays under `DATA_DIR` (`pipeline_jobs.json`).
- Browser tests for this repo live in `frontend/e2e/*.test.ts` (Playwright), not a root `e2e/` folder: the repo already has that convention (`frontend/playwright.config.ts:9`).

What is delivered, file by file:
- NEW `backend/domain/company_growth.py`: `parse_company_growth(text: str) -> float | None`, `has_premium_insights(text: str) -> bool`, `is_fast_growing(pct: float | None, threshold: float) -> bool` (FR-1, FR-2, FR-3, FR-12, NFR-4).
- `backend/domain/entities.py:18-29` (`_CompanySizeMixin`): add field `headcount_growth_pct: float | None = None`, filled from `description` when None (independently of the company-size fill, which only runs when both size fields are None), and a pydantic `@computed_field` `fast_growing: bool` = `is_fast_growing(headcount_growth_pct, settings.fast_growing_threshold_pct)`, read at access time (FR-4, FR-5).
- `backend/config.py:7-16`: `fast_growing_threshold_pct: float = 30.0` (read by pydantic-settings from `FAST_GROWING_THRESHOLD_PCT`) (FR-5).
- `backend/services/search_service.py:173-178` (`_cached_details`): also return None when `has_premium_insights(stored.description)` is false (FR-12).
- `backend/services/pipeline_service.py:143-150` (`upsert_from_search`, existing-record branch): also copy `description` when the new one is non-empty and `headcount_growth_pct` when not None, so a refetched page is persisted (FR-6, FR-12; FM-8, FM-9).
- `backend/api/models.py:23-39` (`JobRow`): add `headcount_growth_pct: float | None = None`, `fast_growing: bool = False`. `backend/api/routers/search.py:24-43` (`_to_row`): map both (FR-6).
- `backend/infrastructure/linkedin_mcp/gateway.py:368-415` (`MockLinkedInGateway.get_job_details`): append a Premium insights block (or the upsell text) to each mock description (FR-7; values in Constraints).
- `frontend/src/api/client.ts:74-91` (`JobRow`): add `headcount_growth_pct?: number | null; fast_growing?: boolean`.
- `frontend/src/components/JobTable.tsx:46-117` (`COLUMNS`): new column `headcount_growth_pct` placed right after `employees_on_linkedin` (FR-8, FR-9).
- `frontend/src/components/DetailsPanel.tsx:59-61`: a growth line under the location/score line (FR-10).
- `README.md:129-137` env table and a sentence on the Growth column; `CLAUDE.md` "Company size" paragraph and the "Where to find things" table (FR-11).
- Tests (see workplan): new `tests/unit/test_company_growth.py`, new `tests/unit/test_growth_refetch.py`, new `tests/integration/test_api_search.py`, new `frontend/e2e/growth-column.test.ts`; one existing test updated (Traps, scenario 22).

## Constraints

| Item | Value | Source |
|---|---|---|
| Growth block (exact shape) | a line `<N>%`, then a line `Company-wide`, then a line `2 year growth`, any whitespace (incl. blank lines) between them | FR-1, answers-1.md |
| Accepted number | optional sign `-` (U+002D), `−` (U+2212) or `+`; 1 to 5 digits; optional `.` and 1-2 decimals; must start the line (only spaces/tabs before it) | FR-1, FR-3, NFR-4 |
| Accepted range | -100 <= N <= 10000, else None | NFR-4 |
| Values never taken | function growth (`Engineering`, `Information Technology`, ...), free-text percents in the "Hiring & headcount" paragraph (`63% employee percentage difference`), total employees, tenure | FR-1, requirements #6 |
| Premium insights marker (FR-12) | `has_premium_insights(text)` is true when `"Exclusive Job Seeker Insights"` is in the text OR `parse_company_growth(text)` is not None | FR-12 |
| Threshold | `FAST_GROWING_THRESHOLD_PCT`, float, default `30` (our guess: 15 %/year over 2 years, 1.15^2 ~ 1.32); compared with `>=`; global, not a search filter | FR-4, FR-5 |
| Threshold is applied at read time | changing it changes `fast_growing` of new and stored jobs at the next request after restart | FR-5 |
| Regex | linear: no nested quantifiers, no `\s*` next to `\n`; bounded `\d{1,5}` | NFR-4 |
| Parse cost | under 1 ms per job (job text ~2-8 KB) | NFR-1 |
| Extra network calls | only FR-12 refetches: one `get_job_details` per stored job (returned by the search) whose description has no Premium insights block; none for jobs that have it | NFR-1, answers-4.md ("Every search") |
| Load | single user, one search at a time, up to 5 pages (~125 jobs) per search; ~221 stored jobs today | CLAUDE.md, requirements #9 |

Mock data contract (FR-7), `MockLinkedInGateway.get_job_details`, description = existing text + the block below:

| job_id | description addition | headcount_growth_pct | fast_growing (threshold 30) | shown with default filters |
|---|---|---|---|---|
| 1001 | full block, "Hiring & headcount" paragraph containing `63% employee percentage difference`, then `88%` / `Company-wide` / `2 year growth`, then `69%` / `Engineering` / `2 year growth` | 88.0 | true | yes |
| 1002 | block with `10%` / `Company-wide` / `2 year growth` | 10.0 | false | no |
| 1003 | no block; the upsell text `Job search faster with Premium | Access company insights like strategic priorities, headcount growth and more` | null | false | yes |
| 1004 | block with `−12%` (U+2212) / `Company-wide` / `2 year growth` | -12.0 | false | no |
| 1005 | block with `30%` / `Company-wide` / `2 year growth` | 30.0 | true (boundary) | no |

Every block starts with `Exclusive Job Seeker Insights about <company>` and contains no word from the mock profile skills (Python, FastAPI, React, TypeScript), so match scores and the default-filter result (1001, 1003) are unchanged.

## Acceptance Scenarios

### Examples
1. Given the 1001 mock text, When `parse_company_growth` runs, Then it returns 88.0 (FR-1).
2. Given a live-shaped text `"Total employees\n\n88%\n\nCompany-wide\n\n2 year growth\n\n69%\n\nEngineering\n\n2 year growth\n\nMedian employee tenure: 1.5 years"`, When parsed, Then 88.0 (FR-1).
3. Given `Job(job_id="1", description=<1001 text>)`, When built, Then `headcount_growth_pct == 88.0` and `fast_growing is True` (FR-4).
4. Given MOCK_MCP=true and an empty DATA_DIR, When `POST /api/v1/search/` with `{"keywords": "engineer"}`, Then row 1001 has `headcount_growth_pct: 88.0, fast_growing: true` and row 1003 has `headcount_growth_pct: null, fast_growing: false` (FR-6, FR-7).
5. Given the same search sent with `Accept: application/x-ndjson`, When the chunk events are read, Then the rows carry the same two fields with the same values (FR-6, NDJSON unchanged).
6. Given a mock search ran, When `GET /api/v1/pipeline/1001`, Then the response has `headcount_growth_pct: 88.0, fast_growing: true`; same after `POST /api/v1/apply` with `["1001"]` (FR-6).
7. Given the UI after a default mock search, When the results table renders, Then the column header "Growth" exists, the 1001 row's Growth cell reads "+88%" and contains the tag "Fast growing", and the 1003 row's Growth cell is empty (FR-8).
8. Given the 1001 row, When the user clicks its position, Then the details panel shows "2-year growth: +88%" and the "Fast growing" tag (FR-10).

### Boundaries
9. Given growth exactly 30 and threshold 30, Then `fast_growing` is true; given 29.99, Then false (FR-4).
10. Given `"0%\n\nCompany-wide\n\n2 year growth"`, Then 0.0, not None; `fast_growing` false; UI shows "0%" (FR-1, FR-8).
11. Given `"-100%\n\n..."`, Then -100.0; given `"10000%\n\n..."`, Then 10000.0; given `"-101%"`, `"10001%"`, `"123456%"`, Then None (NFR-4).
12. Given `"12.5%\n\nCompany-wide\n\n2 year growth"`, Then 12.5; UI rounds to "+13%" (Math.round) (FR-8).
13. Given threshold set to 90 (monkeypatch `settings.fast_growing_threshold_pct = 90`), When a stored job with 88% is read through `GET /api/v1/pipeline/{id}`, Then `fast_growing` is false; set back to 30, Then true, without rewriting the file (FR-5).
14. Given an empty description or `""`, Then None and `has_premium_insights("")` is false (FR-2).
15. Given all five mock jobs shown (filters `min_match_score: null, max_days_old: null, work_type: []`), When the user sorts Growth ascending, Then the order is 1004 (-12), 1002 (10), 1005 (30), 1001 (88), 1003 (empty); descending: 1001, 1005, 1002, 1004, 1003 (FR-8, nulls last both ways).

### Traps
16. Given text where `"63% employee percentage difference"` appears before the block, Then 88.0, never 63.0 (FR-1; FM-1).
17. Given only `"69%\n\nEngineering\n\n2 year growth"`, Then None (FR-1; FM-2).
18. Given `"−12%\n\nCompany-wide\n\n2 year growth"` (U+2212) and `"-12%..."`, Then -12.0 in both cases, never +12.0, `fast_growing` false (FR-3; FM-6).
19. Given the Premium upsell text only, Then None, `fast_growing` false, `has_premium_insights` false (FR-2; FM-3).
20. Given a stored record JSON with no `headcount_growth_pct` / `fast_growing` keys (written before this job), When loaded, Then it validates and the values are derived from its description; given a stored `"fast_growing": true` with a 10% block, Then the response says false (FR-4, FR-5; FM-7).
21. Given a full `job_posting` section text (top card, "About the job", job body, the insights block, "About the company ... 201-500 employees · 208 on LinkedIn") passed through `McpLinkedInGateway`'s `_job_from_raw`/`_parse_job_posting_section`, Then the resulting `Job` has `headcount_growth_pct == 88.0` and `company_size == "201-500"` (the block must land in `description`; FM-12).
22. Given the existing unit test `tests/unit/test_search_speed_and_errors.py::test_search_reuses_stored_job_details`, Then it is updated so the stored "old" description contains a Premium insights block (it still asserts that only "new" is fetched). This keeps its intent (reuse of stored details) under FR-12; it is not weakened.

### Invariants
23. For every `Job`/`PipelineJob`: `fast_growing == (headcount_growth_pct is not None and headcount_growth_pct >= settings.fast_growing_threshold_pct)` (FR-4).
24. For every non-null `headcount_growth_pct`: -100 <= value <= 10000 (NFR-4).
25. A stored job whose description has the Premium insights block is never refetched; one without it is refetched once per search that returns it (FR-12, NFR-1).
26. A refetch never changes `lifecycle_status`, `progress_stage`, `submitted_at` or `interviews` of the stored record (FR-12).
27. A parse problem never changes the HTTP status of a search or pipeline read (NFR-3).

## Performance SLA

- Parser: `parse_company_growth` over 1000 texts of ~6 KB each (the 1001 mock block plus filler) completes in under 1.0 s total (budget 1 ms/job, NFR-1; a correct implementation takes ~20-50 ms).
- Hostile input: each of three 200,000-character strings (`"9" * 200_000`, `" " * 100_000 + "%" + "\n" * 99_999`, `"1%\n" * 66_666`) returns within 0.1 s (NFR-4, linear regex).
- Entity load: `PipelineJob.model_validate` on 1000 stored dicts with ~6 KB descriptions completes in under 1.0 s (company size + growth parse per record).
- Network: a second mock search over the same five jobs calls `get_job_details` exactly once (1003, no block); the first search calls it five times (NFR-1, FR-12). Live: each stored job without the block costs one extra details fetch (~3-8 s, the same as a new job); jobs with the block cost nothing extra.
- NDJSON chunking unchanged: `CHUNK_SIZE = 5` (`search_service.py:63`), chunk events still yielded every 5 jobs.

## User Flows

Controls and messages are named by role and exact text; the repo's `data-testid` convention is kept and listed too. Builders use these verbatim.

### Flow 1: see growth in search results (main flow)
1. User opens `/`. Clicks button "Search" (`data-testid="search-button"`) with default filters.
2. The results table (`data-testid="results-table"`) shows two rows (1001, 1003).
3. The header row contains a `columnheader` whose text starts with "Growth" (`data-testid="col-headcount_growth_pct"`), placed right after "Employees" in the default order. Its `title` is exactly "Company-wide headcount growth over 2 years (LinkedIn Premium). Click to sort, drag to move".
4. Row 1001's Growth cell shows text "+88%" followed by a tag with text "Fast growing" (`<span className="badge" data-testid="fast-growing-tag">Fast growing</span>`; text label, not color only, NFR-6).
5. Row 1003's Growth cell is empty (no text, no tag).
Format: positive `+N%`, zero `0%`, negative `-N%` (ASCII hyphen), N = `Math.round(value)`.

### Flow 2: sort by growth
1. User sets filters so all five mock jobs show: clears the "Min score" field (`data-testid="min-score"`), clears the "Max days" field (`data-testid="max-days"`), unchecks "On-site" (`work-onsite`) and "Hybrid" (`work-hybrid`), clicks "Search".
2. Clicks the "Growth" header once: `aria-sort="ascending"`, rows 1004, 1002, 1005, 1001, 1003.
3. Clicks again: `aria-sort="descending"`, rows 1001, 1005, 1002, 1004, 1003 (empty last in both directions).
4. Clicks again: original server order. Rows 1001 and 1005 both show the "Fast growing" tag.

### Flow 3: details panel
1. User clicks the position button of row 1001.
2. The details panel (`data-testid="details-panel"`) shows a paragraph `data-testid="details-growth"` with text "2-year growth: +88%" and the tag "Fast growing".
3. For row 1003 the same paragraph reads "2-year growth: —" with no tag.

### Flow 4: saved column order from before this job
1. localStorage `rr.jobTable.columnOrder` holds an order without `headcount_growth_pct`, e.g. the old default with "Score" moved first: `["match_score","company","position","published","applicant_count","company_size","employees_on_linkedin","location","work_type","salary","lifecycle_status","url"]`.
2. User reloads and searches. The "Growth" header is shown (inserted at its default index by the existing `loadOrder`, `JobTable.tsx:123-136`), "Score" is still first, and the other saved columns keep their relative order.
3. User drags "Growth" onto "Company": Growth moves there, and after a reload and search it is still there (order saved). "Reset column order" restores the default order including Growth.

## API Contract

No new endpoint, no changed status code, same error format `{"detail": {"error": code, "message": ...}}`, same `/api/v1` prefix and health endpoints `GET /api/v1/health`, `GET /api/v1/ready` (NFR-5).

Field additions (FR-6):

| Endpoint | Body shape | Added fields |
|---|---|---|
| `POST /api/v1/search/` (JSON) | `list[JobRow]` | `headcount_growth_pct: number \| null`, `fast_growing: boolean` |
| `POST /api/v1/search/` with `Accept: application/x-ndjson` | `{"type":"chunk","jobs":[JobRow...],...}` | same, inside each row |
| `POST /api/v1/search/saved/{id}/run` (JSON and NDJSON) | as above | same |
| `GET /api/v1/pipeline`, `GET|PATCH /api/v1/pipeline/{job_id}`, `POST /api/v1/pipeline/confirm`, `POST|PATCH|DELETE /api/v1/pipeline/{job_id}/interviews[/{event_id}]`, `POST /api/v1/apply` | `PipelineJob.model_dump(mode="json")` | same two keys appear automatically (`fast_growing` is a computed field, included in `model_dump`) |

Example row: `{"job_id":"1001", ..., "employees_on_linkedin":73, "headcount_growth_pct":88.0, "fast_growing":true, "match_score":..., ...}`.
No request body changes; nothing in a request can set these fields (they come only from page text).

## Data Model

Storage is the existing JSON file `DATA_DIR/pipeline_jobs.json` (`backend/infrastructure/json/job_store.py:11`): an object `{job_id: PipelineJob dump}`. No new file (no `company_growth.json`, no TTL cache; requirements #3).
- Each record gains `"headcount_growth_pct": number | null` and `"fast_growing": bool`.
- `headcount_growth_pct` in the file is the last derived value; when it is null on load, the mixin re-derives it from `description`.
- `fast_growing` in the file is informational only: it is a computed field, ignored on load (pydantic ignores unknown input keys, `extra` is the default `ignore`), and recomputed from the current threshold on every access (FR-5).
- Old records without the keys load unchanged (FM-7).
- Writes keep going through `write_json_atomic` (`atomic.py`; temp file then replace) under the store's `asyncio.Lock` (`job_store.py:12-20`). One process (single uvicorn worker), as today (NFR-2).
- Existing behavior, not changed by this job: the store takes the lock separately for the read and for the write, not around a whole read-modify-write. Within one search all writes are sequential, and this job adds no concurrent writer.

## Invariants

| Invariant | Enforced by |
|---|---|
| `fast_growing` always matches the stored growth and the current threshold (scenario 23) | `@computed_field` on the mixin: never stored as input, computed on access; no code path sets it |
| Growth is null or within -100..10000 (scenario 24) | `parse_company_growth` returns None outside the range; it is the only producer of the value |
| Growth comes only from the company-wide block (FR-1) | the line-anchored regex requires the literal `Company-wide` then `2 year growth` lines after the percent |
| A refetch keeps pipeline state (scenario 26) | `upsert_from_search` existing-record branch (`pipeline_service.py:145-150`) only copies the listed job fields (now plus `description` when non-empty and `headcount_growth_pct` when not None); status, stage, interviews and `submitted_at` are never in that list; `merge_search_snapshot` (`job_store.py:52-68`) copies status back onto the row |
| A Premium job is not refetched (scenario 25) | `_cached_details` returns the stored job when `has_premium_insights(description)` |
| Stored files stay valid JSON | `write_json_atomic` (unchanged) |

## Security

- Trust boundary: the job text from mcp-server-linkedin (LinkedIn page text) is untrusted. It reaches only the parser and is returned as plain text; React escapes it (no `dangerouslySetInnerHTML` added).
- Input validation on the server: the parser accepts only the bounded number format in Constraints; out-of-range or malformed values become null (NFR-4). No client input sets the new fields (they are not in any request model).
- Abuse cases:
  - Catastrophic backtracking on a huge or crafted description: blocked by a regex without nested or adjacent unbounded quantifiers, and with `\d{1,5}` bounded (FM-5, SLA hostile-input test).
  - Absurd numbers (`99999%`, `1e9`) shown as growth: range check -100..10000 (FM-4).
  - Spoofed growth via free text in the posting body (`"Grew 500%"` written by the employer): only the exact line-anchored `%` / `Company-wide` / `2 year growth` structure is read (FM-1). Accepted residual risk: an employer could paste that exact three-line structure into the job body; it would then be read. LinkedIn places its own block after the body, and we take the first match, so this is only possible for jobs without a real block. Recorded under Assumptions.
- No new secrets, tokens or env vars besides `FAST_GROWING_THRESHOLD_PCT` (NFR-4). An invalid value (e.g. `abc`) makes `Settings()` raise at startup, which is the existing pydantic-settings behavior (fails loudly, no silent default).

## Failure Modes

FM-1. Free-text percent read as growth.
- Trigger: `parse_company_growth("Hiring & headcount\nThe company grew with 63% employee percentage difference\n… more\n\nThe latest hiring trend\n\n489\n\nTotal employees\n\n88%\n\nCompany-wide\n\n2 year growth")`.
- Expect: returns 88.0 (never 63.0).

FM-2. Function growth read as company growth.
- Trigger: `parse_company_growth("341\n\nTotal employees\n\n23%\n\nInformation Technology\n\n2 year growth\n\nMedian employee tenure: 3.9 years")` and the same with `Engineering`.
- Expect: None for both; the entity built from that text has `fast_growing` false.

FM-3. Non-Premium page breaks the search or shows a fake value.
- Trigger: the mock gateway's 1003 text (upsell only) through `POST /api/v1/search/` `{"keywords":"engineer"}`.
- Expect: 200; row 1003 has `headcount_growth_pct: null`, `fast_growing: false`.

FM-4. Out-of-range or malformed number accepted.
- Trigger: texts `"10001%\n\nCompany-wide\n\n2 year growth"`, `"-101%\n\n..."`, `"123456%\n\n..."`, `"%\n\nCompany-wide\n\n2 year growth"`, `"1.2.3%\n\n..."`, `"abc%\n\n..."`.
- Expect: None for each; no exception.

FM-5. Regex backtracking on hostile text stalls the search.
- Trigger: `parse_company_growth` and `has_premium_insights` on `"9" * 200_000`, `" " * 100_000 + "%" + "\n" * 99_999`, and `"1%\n" * 66_666`.
- Expect: each call returns (None, False) within 0.1 s.

FM-6. Negative growth parsed as positive (sign dropped, Unicode minus not handled).
- Trigger: `"−12%\n\nCompany-wide\n\n2 year growth"` (U+2212) and `"-12%\n\nCompany-wide\n\n2 year growth"`; and the mock 1004 job via a search with `min_match_score: null, max_days_old: null, work_type: []`.
- Expect: -12.0 in all three; row 1004 `fast_growing: false`.

FM-7. Old or stale stored records break loading or keep a wrong flag.
- Trigger: write `pipeline_jobs.json` in DATA_DIR directly with `{"x1": {"job_id":"x1","position":"P","description":"<block 88%>","lifecycle_status":"in_progress","fast_growing":false}, "x2": {"job_id":"x2","description":"<block 10%>","lifecycle_status":"in_progress","fast_growing":true}}` (no `headcount_growth_pct` keys), then `GET /api/v1/pipeline/x1`, `GET /api/v1/pipeline/x2`, `GET /api/v1/pipeline`.
- Expect: 200 each; x1 `headcount_growth_pct: 88.0, fast_growing: true`; x2 `10.0, false`.

FM-8. Refetched description not persisted, so growth is lost from the pipeline and the job is refetched forever.
- Trigger: `pipeline_jobs.json` holds 1001 with `description: "Looking for an engineer."` (no block) and `lifecycle_status: "in_progress"`; run `POST /api/v1/search/` `{"keywords":"engineer"}` twice, counting `MockLinkedInGateway.get_job_details` calls per id.
- Expect: first search calls it for 1001 and its row shows 88.0; then `GET /api/v1/pipeline/1001` returns `headcount_growth_pct: 88.0`, `fast_growing: true`, `lifecycle_status: "in_progress"`; the second search does not call `get_job_details` for 1001.

FM-9. A refetch that returns an empty job wipes stored data or pipeline state.
- Trigger: stored 1001 with `description: "old text"` (no block), `lifecycle_status: "submitted"`, `progress_stage: "interview"`, one interview; the gateway's `get_job_details("1001")` returns `Job(job_id="1001")` (empty, as the live string-instead-of-dict case does); run a search.
- Expect: search 200; stored 1001 still has `description: "old text"`, the same status, stage and interview; its growth null.

FM-10. Refetch skipped or overdone (cache check wrong).
- Trigger (unit, fake gateway counting calls): store "a" with a description containing the 1001 block, "b" with `"plain text"`, "c" with `""`; `search_jobs` returns `["a","b","c"]`; run `run_search`.
- Expect: `get_job_details` called for exactly `["b","c"]`, not "a".

FM-11. Nulls sort first in one direction.
- Trigger: UI, all five mock jobs shown (Flow 2), click the "Growth" header twice.
- Expect: 1003 (empty growth) is the last row after the first click and after the second click.

FM-12. The insights block falls outside `description` (cut by the "About the job" split, `gateway.py:83-87`).
- Trigger: a raw `get_job_details` dict `{"sections": {"job_posting": "<company>\n<title>\n<location> · 2 days ago · 30 applicants\nAbout the job\n<body>\n\nExclusive Job Seeker Insights about Buildots\n...\n88%\n\nCompany-wide\n\n2 year growth\n...\nAbout the company\n...201-500 employees · 208 on LinkedIn"}}` through the real gateway's parsing (`_job_from_raw`).
- Expect: `Job.headcount_growth_pct == 88.0`, `fast_growing` true, `company_size == "201-500"`.

FM-13. Saved column order from before this job hides the Growth column or crashes the table.
- Trigger: UI, `localStorage["rr.jobTable.columnOrder"]` set to the Flow 4 array (no `headcount_growth_pct`), reload, click "Search"; also with the value `"not json"`.
- Expect: the "Growth" header is visible in both cases; with the array, "Score" is still the first header; no console error page.

FM-14. Threshold change not applied to stored jobs.
- Trigger: after a mock search, set `settings.fast_growing_threshold_pct = 90`, `GET /api/v1/pipeline/1001`; then set it to 88, `GET` again.
- Expect: `fast_growing: false` at 90, `true` at 88 (>=), `headcount_growth_pct: 88.0` both times, file not rewritten in between.

## Scaling

Single user, one search at a time (agreed load). The first component to saturate is unchanged: the LinkedIn MCP server, which serves one tool call at a time (one shared browser, 3-8 s per job page). This job adds work there only through FR-12: the ~221 stored jobs without the block are refetched lazily, only when a search returns them, so a search over N previously stored non-Premium jobs costs N extra details fetches, the same as N new jobs. Once a job is stored with the block, it is never fetched again. If the account is not Premium, or a closed posting shows no block, that job is refetched on every search (accepted, requirements Assumptions and answers-4.md). Fix if it ever hurts: remember a "fetched with Premium at" timestamp per job and skip refetch for a period; not built now (out of scope).
CPU: two regex scans per record per load; 1000 records under 1 s (SLA), the pipeline today holds ~221.

## Deployment

Unchanged: local run as in `CLAUDE.md` "Commands" (`uv sync --extra dev`; `$env:MOCK_MCP="true"; $env:DATA_DIR="data"; uv run uvicorn backend.main:app --reload --port 8000`; in `frontend/`: `npm run dev`). Tests: `uv run pytest`; in `frontend/`: `npm run build`, `npm test` (Playwright starts its own mock-mode servers, `reuseExistingServer: false`, so the gate always gets fresh servers). Docker files and `docker-compose.yml` untouched (plan "Skipped"); the threshold can be passed as `FAST_GROWING_THRESHOLD_PCT` like any env var. No Kubernetes (DEPLOY local).
New optional env var: `FAST_GROWING_THRESHOLD_PCT` (default 30). No SyncGTM variables.
Gate commands: `docs/company-growth/checks.json`.

## Assumptions

- The Premium insights block sits inside the `job_posting` section after "About the job" and before "About the company" (answers-1.md order), so it is inside `description` (`gateway.py:83-87`), like the company-size text. FM-12 tests this with a realistic section. If a live page shows otherwise, the api builder extends `description` to include it; no other change.
- `fast_growing` is a pydantic computed field reading `backend.config.settings` at access time. The domain module importing config is new for `backend/domain/` but is the only way to satisfy FR-5 ("changes fast_growing for stored jobs") without rewriting stored files.
- FR-9 says the new column is "appended". The existing `loadOrder` (`JobTable.tsx:123-136`) inserts a missing column at its default index instead. Both meet the requirement's purpose (an old saved order still renders the column and keeps the saved positions), so `loadOrder` is not changed. Tests check presence and the saved relative order, not the exact index.
- NFR-6 "keyboard and click sortable like the others": the Growth header behaves exactly like the existing headers (`<th onClick>`); no new keyboard handling is added to one column only.
- Null growth renders an empty table cell (FR-8) and "—" in the details panel.
- Percent display rounds to an integer; the API returns the parsed float.
- answers-4.md ("Every search") confirms that a stored job still lacking the block is refetched on every search that returns it.
- The residual spoofing risk in Security (an employer pasting the exact three-line structure) is accepted.
- `upsert_from_search` is extended to copy `description` and `headcount_growth_pct`; `company_size`/`employees_on_linkedin` of existing records are not refreshed (out of scope, unchanged behavior).
