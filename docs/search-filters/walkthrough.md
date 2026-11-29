## Solution: Search filters (text, location, published age, min match score, work type, max pages)

**Approach:** One pydantic model, `SearchFilters` (`backend/domain/search_filters.py:8`), validates the filters for both `POST /search/` and saved searches. `SearchService.run_search` sends only the age bucket, keywords, location and max pages to LinkedIn. It then scores and stores every job, and only after that filters (age, min score, work type) and sorts (newest first, then score) the list it returns (`backend/services/search_service.py:72-105`). The Search page keeps one `filters` object and uses it for both Search and Save search (`frontend/src/pages/SearchPage.tsx:35-42`).

**Verification:** Round 2 gate PASS (`docs/search-filters/rounds/2/checks.md`): `api: pytest` 153 passed in 9.68s, `web: build`, `playwright install` and `npm test` (11 Playwright specs: 9 in `search-filters.test.ts`, 2 in `saved-search.test.ts`) all passed, plus the API smoke boot. Risk tests cover FM-1 to FM-14 (table below); FM-15 has no test, and a failed Playwright start would fail the gate. Perf tests `test_perf_parse_age_days_1000_jobs` (budget 1 s) and `test_perf_mock_search_under_budget` (budget 2 s) are in the 153 and passed. No p95 was measured, only pass or fail against the budget. Two rounds: round 1 gate PASS but review CHANGES (a 422 showed only "Request failed", and a failed save was silent); round 2 fixed both in the frontend, review PASS. Package was not run.

## Design decisions

| Decision | Chosen (`path:line`) | Alternatives | Trade-off | When it breaks |
|---|---|---|---|---|
| Validation | One `SearchFilters` model, `SearchRequest` extends it (`backend/domain/search_filters.py:8`, `backend/api/models.py:15`). Saved searches are checked on save (`routers/search.py:79`) and again on run (`search_service.py:123`). | Separate rules per endpoint; check only on save | One source of truth, and a hand-edited `saved_searches.json` can't reach MCP (422 `invalid_filters`). Costs one extra validation per run. | Only if a new filter is added to the request model but not to `SearchFilters`. It would then be dropped on the saved path (`extra="ignore"`). |
| Omitted vs `null` | Omitted gets the default (7 / 60 / both types). `null` means no restriction, except `max_pages` (`search_filters.py:18-26`). | Treat `null` as default | The UI can send "cleared" as `null` and the API can tell it apart from "not sent". Slightly surprising for API callers. | A caller who sends `null` expecting the default gets an unrestricted search. |
| Post-filter vs MCP filter | Age, score and work type are filtered after scoring (`search_service.py:95-102`). Only `date_posted` goes to MCP, derived by `date_bucket` (`search_service.py:31`). | Send work type to MCP | Works whatever the MCP schema accepts (it was unconfirmed in design.md). The coarse LinkedIn bucket may return jobs the post-filter then drops. | If the 25-job cap (`job_ids[:25]`, line 89) is filled by jobs the filters then hide, the visible list is shorter than 25. Two or more filters at once can leave `[]`. |
| Hidden jobs are stored | Upsert happens in the scoring loop (`search_service.py:92`), before the filter. | Store only shown jobs | Changing a filter never loses data. The pipeline can hold jobs the user never saw on screen. | `pipeline_jobs.json` grows by up to 25 per search, whatever the filters. |
| Age parsing | Regex `(\d{1,4})\+?\s*(minute\|hour\|day\|week\|month\|year)s?\s+ago`, month = 30, year = 365, "just now" = 0 (`search_service.py:15-28`). Unparsable gives `None`: kept, sorted last. | Parse dates; keep or drop unknowns | Simple and bounded (no regex blow-up). Keeping unknowns avoids hiding jobs for a parsing gap. | Non-English text ("Hace 2 días") is unparsable, so it is kept and sorted last, never filtered. |
| Work type match | Strip spaces and hyphens, lowercase, substring match on `onsite` / `hybrid`. Empty text is kept (`search_service.py:42-47`). | Exact equality | Handles "On site", "Onsite", "Hybrid, Remote". | "Hybrid, Remote" matches hybrid. The check is by substring, so a new LinkedIn wording is not matched and the job is dropped. |
| Sort | One key `(age is None, age or 0, -(score or 0))` (`search_service.py:104`) | Sort in the UI; user-selectable sort | Server-side, so saved-search re-runs match direct searches. | Age resolution is whole days only. Jobs of "1 week ago" and "7 days ago" tie and fall back to score. |
| Mock data | Five mock jobs with varied published, work type and description (`gateway.py:395-398`). | Hardcode fixtures in tests | Filters are observable in mock mode and in Playwright. | Only 5 jobs, so tests do not exercise the 25-job cap. |
| Status codes | `invalid_filters` gives 422, `session_expired` 401, everything else 503 (`routers/search.py:23,95`). | 404 for a missing saved id (what design.md asked) | Keeps existing behavior pinned by `tests/integration/test_api_saved_search.py:25`. | A missing saved id returns 503, which is misleading. Flagged in review, not fixed. |
| Storage | Unchanged JSON files. Old saved searches are not migrated; defaults are filled at run time. | Migrate the file | No schema change. | Saved filters are rewritten with defaults only when saved again. |
| Frontend inputs | Number inputs with `min`/`max` and two checkboxes. Cleared text sends `null` through `numOrNull` (`SearchPage.tsx:34`). | Slider, select | Simple. Browser limits are convenience only; the server enforces them. | An invalid value shows the server message, e.g. "max_pages: ...", via `client.ts:12-15`. |
| Playwright | Config starts both servers with `reuseExistingServer: false` (`frontend/playwright.config.ts`). `frontend/.npmrc` sets `legacy-peer-deps=true` because `npm ci` already failed on the committed tree (`build-web.md`). | Vitest; pin a dependency | Isolated mock-mode runs. | `.npmrc` hides a real peer-version conflict (vite 8 vs `@vitejs/plugin-react` 4). Ports 8000 and 5173 must be free. |

## What fails first at scale

The agreed load (`requirements.md`): single user, one search at a time, no load target. "Scale" here means more pages and larger result sets.

1. **MCP server / LinkedIn browser.** It handles one tool call at a time (`CLAUDE.md`). A first 25-job search takes 1-3 minutes. `max_pages` up to 5 raises the number of `search_jobs` pages, but the work is capped at 25 detail calls, so the slow part stays the detail fetch. The HTTP request stays open for that whole time. Fix: the existing detail cache (`_cached_details`, `search_service.py:111`); if the request must outlive a client timeout, make the search an async job with polling (out of scope in design.md).
2. **JSON file writes.** Each scored job does one `upsert_from_search` (`search_service.py:92`), and each upsert rewrites the file. That is up to 25 writes plus one snapshot write per search. This is invisible for one user. It would show up with a larger pipeline or with several users. Fix: batch the upserts into one write, then move to SQLite or Postgres.
3. **Single-process, in-memory state.** The stores and the profile cache live in one process (`lru_cache` singletons in `api/dependencies.py`). Two backend replicas would race on `data/*.json`. Fix: a real database and a shared cache before running more than one process. Rate limiting on `/search/` is also missing, since each call drives a real LinkedIn browser (risk of a bot check, `linkedin_blocked`).

Filtering and sorting cost nothing (at most 25 jobs). The 1,000-job pure-function test has a 1 s budget and passes.

## Frontend review

- **Loading:** `loading` state disables the Search button and shows "Searching…" (`SearchPage.tsx:172-174`). Covered by the Playwright test for FM-11 and FM-13. The saved-search buttons set `loading` but do not disable themselves, so a double click can start two runs (`SearchPage.tsx:183-203`).
- **Errors:** a search failure fills the `.error` banner and keeps the inputs (`SearchPage.tsx:55-57,97`). `request()` now turns a FastAPI 422 `detail` list into "field: msg; ..." (`client.ts:11-15`) instead of "Request failed" (the round 1 fix). Messages render as React text, not HTML.
- **Feedback on save:** a failed save shows its error banner, success shows "Saved" (`data-testid="save-search-success"`), and the Save button is disabled while pending (`SearchPage.tsx:98-99,175`). The banners stay until the next save, and the saved-run handler never clears `error` first, so an old error can linger (review nit).
- **Empty result:** an empty table with no error (FM-5, covered by a Playwright test).
- **Got wrong or overcomplicated:** the round 1 version swallowed 422 messages and save errors. `client.ts` `listMsg` is dense. `checked={useLlm || settingsQuery.data?.use_llm_scoring}` can be `undefined`, so that checkbox is uncontrolled (pre-existing). The form does not show which filters a saved search holds, since design.md made that optional.
- **Simplify:** keep the string state for number inputs (needed to tell "cleared" from 0) but move the 8 `useState` calls into one object; add `disabled={loading}` to the saved buttons; clear `error` at the start of the saved run.

## Risks covered by tests

| FM | Failure mode | Test | Enforced in code |
|---|---|---|---|
| FM-1 | Invalid values (pages 0/6, days 0, score 101, bad work type, long keywords) | `test_risk_fm1_invalid_values_rejected_nothing_stored` (`tests/integration/test_api_search_filters.py:123`) | `backend/domain/search_filters.py:16-21`, 422 before the service is called |
| FM-2 | Unparsable `published` | `test_risk_fm2_unparsable_published_kept_and_last` (`tests/unit/test_search_filtering.py:138`) | `search_service.py:100,104` |
| FM-3 | Old saved search without new keys | `test_risk_fm3_old_saved_search_runs_with_defaults` (integration `:206`) | `search_service.py:123` fills defaults |
| FM-4 | Hand-edited bad saved filters | `test_risk_fm4_corrupt_saved_filters_give_422` (integration `:217`) | `search_service.py:124-127`, `routers/search.py:23,95` |
| FM-5 | Everything filtered out | `test_risk_fm5_everything_filtered_out_still_stored` (integration `:226`), Playwright empty-table test | upsert at `search_service.py:92` before filter at `:96` |
| FM-6 | Omitted vs `null` | `test_risk_fm6_omitted_default_vs_null_unrestricted` (integration `:238`) | `search_filters.py:18-26`, `search_service.py:79-81,99-101` |
| FM-7 | Missing score | `test_risk_fm7_missing_score_treated_as_zero` (unit `:150`) | `(j.match_score or 0)` at `search_service.py:99,104` |
| FM-8 | Work type variants | `test_risk_fm8_work_type_variants` (unit `:175`) | `matches_work_type`, `search_service.py:42-47` |
| FM-9 | Age text variants | `test_risk_fm9_unparsable_age_is_none` (unit `:89`), `test_edge_parse_age_days` | `parse_age_days`, `search_service.py:21-28` |
| FM-10 | MCP errors during search | `test_risk_fm10_mcp_errors_keep_existing_mapping` (integration `:250`) | `search_service.py:106-109`, `routers/search.py:58` |
| FM-11 | Slow search / failure in UI | Playwright "Search is disabled and says Searching while loading", "an API failure shows the error banner" | `SearchPage.tsx:97,172-174` |
| FM-12 | Duplicate work types | `test_risk_fm12_duplicate_and_reordered_work_types_equivalent` (integration `:262`) | `_dedupe`, `search_filters.py:28-31` |
| FM-13 | Two searches at once | `test_risk_fm13_concurrent_searches_keep_store_consistent` (integration `:269`) | disabled button `SearchPage.tsx:172`; existing atomic store writes |
| FM-14 | Filtered search must not reset stored state | `test_risk_fm14_hidden_job_state_survives_a_filtered_search` (integration `:279`) | merge receives only shown jobs and only updates them (`search_service.py:105`) |
| FM-15 | Playwright cannot start | no test; the gate's `playwright install` and `npm test` steps fail visibly | `frontend/playwright.config.ts` (`reuseExistingServer: false`) |

## How to present it

- **Questions that mattered:** how "published age in days" maps to LinkedIn (answer: default 7, "past week", plus a post-filter on the parsed text); whether the min score hides jobs or stops them being stored (hidden from results only); which work types (on-site and hybrid, multi-select); sort order (newest first, then score).
- **Approach and insight:** filter after scoring but upsert before filtering. This keeps the pipeline complete, and filters become cheap view changes. One validated model serves the API and saved searches, so a hand-edited file cannot reach MCP. Omitted gives the default and `null` means "no limit", so the UI can express a cleared field.
- **Walk-through:** the default search in mock mode. The body gets `max_days_old=7`, `min_match_score=60`, both work types. The service derives `date_posted="past_week"`, gets 5 job ids, scores and stores all 5, and drops 1002 (score < 60), 1004 (3 weeks, Remote) and 1005 (Remote). It sorts the rest and returns `[1001, 1003]` (5 hours ago, then 2 days ago), as pinned in `tests.md`.
- **Edge cases to call out:** boundaries (7 days kept, 8 dropped; score 60 kept, 59.9 dropped); unparsable age kept and sorted last; empty `work_type` list means no restriction; hostile values give 422 before any MCP call; old saved searches get defaults.

## Likely follow-up questions

1. **Why filter after scoring instead of in the MCP call?** The MCP schema for work type was not confirmed and may allow one value only. Post-filtering gives the same result whatever the schema accepts. Only the date bucket is sent, because it reduces the candidates.
2. **Why store jobs that are hidden?** So a filter change never loses data, and a job you hid yesterday can still be found in the pipeline. The cost is up to 25 writes per search.
3. **How do you tell "cleared" from "not sent"?** Omitted means default; `null` means no restriction. The UI sends `null` for a cleared field. `max_pages` can't be null.
4. **What happens with a corrupt saved search?** It is re-validated on run and returns 422 `invalid_filters`. The gateway is not called, and there is no 500.
5. **Why does a missing saved id return 503?** The existing router maps unknown codes to 503 and an existing test pins it. design.md wanted 404, so it is a known gap and a one-line fix in `_STATUS` plus the test.
6. **What if the user wants 5 pages?** More `search_jobs` pages, but the 25-job cap stays. A first search can take minutes, the button stays disabled and shows "Searching…". An async job with polling is the next step, and is out of scope.
