## Solution: Progress stage as the Status column, position link, favicon

**Approach:** The old lifecycle state (`in_progress`, `applied`, `skipped`, ...) is gone from the backend and the API. The only status is `ProgressStage`, now with `rejected`. The stage a user sees is the latest row for that position in the SQLite `applications` table. The JSON `progress_stage` is only a fallback for older data. The Status column is a button that opens the details panel. Position is the LinkedIn link, the URL column is gone, and the Apply, Confirm and Review queue features are removed. A tab favicon (a suitcase) is added.

**Verification:** Gate round 3 passed (`rounds/3/checks.md`). Backend pytest: 328 passed, 2 warnings. Frontend `npm ci`, `build`, Playwright install and `npm test` passed, and the backend smoke boot passed. The review verdict in round 3 was PASS. Round 1 failed the gate and round 2 passed the gate with review CHANGES, so it took 3 rounds. The 18 failure-mode tests (FM-1..FM-18) are all locked tests, listed below. The perf tests (`test_perf_pipeline_list_600_jobs`, `test_perf_latest_stages_5000_rows`, Playwright `perf: 100 rows with Status buttons`) are part of those passing suites. `checks.md` does not record their timings, so I give no measured numbers; the budgets are p95 < 500 ms, < 50 ms and < 2 s. Browser tests were Playwright specs in mock mode with stubbed stage rows. No manual browser session was recorded. The package step was not run.

## Design decisions

| Decision | Chosen (`path:line`) | Alternatives | Trade-off and when it breaks |
|---|---|---|---|
| Source of the shown stage | The latest `applications` row per position (`backend/infrastructure/sqlite/store.py:161-171`). `PipelineService._with_stage` overlays it and keeps the JSON value as the fallback (`backend/services/pipeline_service.py:27-33`). | Only the JSON `progress_stage`; or migrate all of it to SQLite | The fallback keeps the 3 old stages visible without a migration (FR-13). The same overlay rule exists twice: `pipeline_service.py:27-33` and `search_service.py:194-198`. If the two copies drift, search rows and the pipeline would disagree. |
| "Latest" definition | `ROW_NUMBER() OVER (PARTITION BY position_id ORDER BY status_changed_at DESC, rowid DESC)` (`store.py:166-169`). | `MAX(status_changed_at)` alone; or a `latest_stage` column | The `rowid` tie-break makes equal timestamps deterministic (FM-5). `ON CONFLICT DO UPDATE` keeps the old `rowid` (`store.py:156`), so a re-set stage that ties with another stage's timestamp loses. That needs identical microsecond ISO strings, so it is effectively impossible. The query scans the whole table: fine at <= 5,000 rows, slow past about 100k (design Scaling). |
| Schema migration for `rejected` | Rebuild `applications` inside one `BEGIN IMMEDIATE` transaction. The "already has `'rejected'`?" test runs under the lock (`store.py:73-101`). | `ALTER TABLE` (cannot change a CHECK in SQLite); a manual script | SQLite DDL is transactional, so an error rolls back and the old table survives. The lock stops two starters from both rebuilding (FM-2). The rollback is guarded by `in_transaction` (`store.py:97`). It breaks only if two different tools write the file at the same time for longer than `BUSY_TIMEOUT_S` (5 s, `store.py:12`). |
| Write order on PATCH | SQLite first, then JSON (`pipeline_service.py:56-60`). | JSON first (the old order) | A busy SQLite aborts before the JSON write, so the two stores never diverge (FM-17). The router maps `sqlite3.OperationalError` to 503 `storage_unavailable` (`backend/api/routers/pipeline.py:54-59`). Small flaw: `_shown()` reads SQLite again after both writes (`pipeline_service.py:61`). A lock in that window gives a 503 although the stage was saved. A retry is idempotent. |
| Rejected is hidden from search, not deleted | `iter_chunks` reads `latest_stages()` once per chunk and drops `rejected` (`search_service.py:192-198`). | Skip fetching rejected jobs; or use the exclusion table | Reading per chunk means a rejection made mid-stream applies to the next chunk (FM-9). Rejected jobs are still fetched and stored, so `total` still counts them (design Assumption 6). Cost: 1 SQL read per 5 jobs. |
| Validation | `progress_stage` is the `ProgressStage` enum, so any other value is a 422 (`backend/api/models.py:44-46`). Removed fields (`lifecycle_status`, `rejected`) are ignored. | `extra="forbid"` | Ignoring old fields means old clients do not break, but they get a silent 200 with no change (FM-12). |
| Status codes | Removed `POST /apply` gives 404 (the router is not registered, `backend/main.py:49-54`). `POST /pipeline/confirm` gives 405 (it matches `/pipeline/{job_id}`). | Return 410 Gone | Simple. A client cannot tell "removed" from "never existed". There is no external client, so this is fine. |
| Position link | The `<a>` renders only for `/^https?:\/\//i`, with `target="_blank" rel="noreferrer"` (`frontend/src/components/JobTable.tsx:103-109`). | Always render a link | This blocks `javascript:` and `data:` URLs (FM-13). Anything else is plain text. |
| Status cell | A real `<button>`; `N/A` gets class `status-na` (`JobTable.tsx:221-233`). | A clickable `<td>` | It is keyboard reachable (NFR-4). The sort treats the empty value as last in both directions. |
| Frontend routing of the details panel | The Pipeline page passes `onStatusClick` and refetches the list after each change (`frontend/src/pages/PipelinePage.tsx:21-47`). | Separate pipeline sub-tabs | One table instead of three sub-tabs. The old `?filter=` links still show the same table. |

## What fails first at scale

Agreed load (`design.md`): one user, one backend process, <= 1,000 pipeline jobs, <= 5,000 `applications` rows, <= 125 jobs per search, <= 500 table rows.

1. **LinkedIn MCP.** One browser, one tool call at a time, 1-3 minutes per page of about 25 jobs. This job adds only one `latest_stages()` read per 5-job chunk (< 10 ms expected). Fix: it already caches the profile for 30 minutes and reuses stored job details. Nothing in this job changes it.
2. **The JSON pipeline store.** Every call reads the whole `pipeline_jobs.json` (559 jobs at the time of the design). `GET /pipeline` validates only the staged jobs, and the test budget is p95 < 500 ms at 600 jobs. It also only supports a single backend process. Fix: move pipeline jobs into SQLite (out of scope for this job).
3. **`latest_stages()` full-table scan.** It is fine at 5,000 rows (budget 50 ms). Past about 100k rows, switch to a `WHERE position_id IN (...)` read per chunk, or keep a `latest_stage` column updated on write.

Smaller point: the store calls are synchronous inside `async def` (the repo's style), so they block the event loop for milliseconds. Lock contention surfaces as a 503, not as a hang, after the 5 s busy timeout.

## Frontend review

- **Loading, errors and feedback.** The Pipeline page shows "Loading…" and the error text in `role="alert"` (`PipelinePage.tsx:35-36`). Stage change and interview add catch errors and show the server message in `role="alert"` (`frontend/src/components/DetailsPanel.tsx:38-53,113`). The interview input is kept on failure. The stage select shows a disabled "— not set —" option, so the first choice is not swallowed (`DetailsPanel.tsx:101`).
- **Overcomplicated or wrong.**
  - `DetailsPanel.tsx:17`: the `error` state survives a job switch, so a stage error on job A is still shown when job B opens.
  - The stage select has no pending state; it snaps back until the refetch lands.
  - `PipelinePage.tsx:26-28`: the `catch` sets the row that line 22 already set, so a failed `getJob` is swallowed silently.
- **What I would simplify.** Reset the error on job change (`key={job_id}` on the panel). Disable the select during the PATCH. Remove the no-op `catch` or show its error. The overlay rule (`_with_stage`) should live in one place instead of two.

## Risks covered by tests

| FM | Failure mode | Test | Enforced in code |
|---|---|---|---|
| FM-1 | Old DB without `rejected` in the CHECK | `tests/unit/test_sqlite_store.py::test_risk_fm1_old_check_migrated_rows_kept` | `store.py:73-101` |
| FM-2 | Two starters migrate at once | `test_sqlite_store.py::test_risk_fm2_concurrent_migration` | `store.py:81` (`BEGIN IMMEDIATE`) |
| FM-3 | Old JSON with lifecycle values | `tests/integration/test_api_pipeline.py::test_risk_fm3_old_json_lifecycle_ignored_and_dropped` | field removed from entities; `model_dump` writes only declared fields |
| FM-4 | Re-set earlier stage is not latest | `test_api_pipeline.py::test_risk_fm4_reset_stage_is_latest` | `store.py:152-158,166-169` |
| FM-5 | Equal timestamps give a random latest | `test_sqlite_store.py::test_risk_fm5_equal_timestamps_latest_is_last_inserted` | `store.py:168` (`rowid DESC`) |
| FM-6 | Legacy or stale JSON stage | `test_api_pipeline.py::test_risk_fm6_legacy_and_stale_json_stage` | `pipeline_service.py:27-33` |
| FM-7 | Rejected written to only one store | `test_api_pipeline.py::test_risk_fm7_rejected_written_to_both_stores` | `pipeline_service.py:56-60` |
| FM-8 | Rejected returns in a search | `tests/integration/test_api_search_pipeline.py::test_risk_fm8_rejected_never_in_search` | `search_service.py:198` |
| FM-9 | Rejected during streaming | `tests/unit/test_search_rejected.py::test_risk_fm9_rejected_during_stream` | `search_service.py:194` (read per chunk) |
| FM-10 | Un-rejected job stays hidden | `test_api_search_pipeline.py::test_risk_fm10_unrejected_job_returns` | latest stage rule, `search_service.py:194-198` |
| FM-11 | Removed endpoints still reachable | `test_api_pipeline.py::test_risk_fm11_removed_endpoints` | `backend/main.py:49-54` |
| FM-12 | Invalid or removed stage values accepted | `test_api_pipeline.py::test_risk_fm12_invalid_and_removed_fields` | `models.py:44-46` |
| FM-13 | Hostile URL becomes a link | `frontend/e2e/position-link.test.ts` `scenario 22 / FM-13` | `JobTable.tsx:103` |
| FM-14 | Old saved column order | `frontend/e2e/growth-column.test.ts` `FM-13 / FM-19 / FM-14` | `JobTable.tsx` `loadOrder` drops unknown keys |
| FM-15 | First stage choice swallowed | `frontend/e2e/status-column.test.ts` `FM-15` | `DetailsPanel.tsx:101` |
| FM-16 | N/A not clickable, or Position opens the panel | `status-column.test.ts` `scenario 10 / FM-16` | `JobTable.tsx:221-233` |
| FM-17 | SQLite locked during PATCH | `test_api_pipeline.py::test_risk_fm17_locked_db_patch_503` | `pipeline_service.py:56-60`, `routers/pipeline.py:54-59` |
| FM-18 | Favicon not served | `frontend/e2e/favicon.test.ts` `scenario 7 / FM-18` | `frontend/index.html:6`, `frontend/public/favicon.svg` |

## How to present it

- **Clarifying questions that mattered.** Should `LifecycleState` go from the API too, or only from the Status column? (Answer: remove it end to end.) What does a job with no stage show? ("N/A", bold, grey, clickable.) Is `rejected` final? (Never shown in search again, but undoable.) What happens to Apply and the Review queue? (Removed, with one Pipeline table.) What about existing data? (Drop the lifecycle field, keep the 3 stages.)
- **Approach and key insight.** Two status fields for one concept is the bug. Keep one, derive "current" from the history table (latest row wins), and let the old JSON value be only a fallback. Then every other change follows: the column, the filter, rejected hiding, and removing Apply.
- **Walk-through example.** The user opens the panel from job 1001's `N/A` button and picks `rejected`. The UI sends `PATCH /pipeline/1001 {"progress_stage":"rejected"}`. The service writes the `applications` row first, then the JSON, and returns 200. The row's button reads `rejected`. The next search fetches 1001 again but drops it from the response. `GET /pipeline` still lists it as `rejected`. Setting `screening` brings it back.
- **Edge cases to call out.** Equal timestamps (the `rowid` tie-break). A migration that runs while another process starts. A rejection made mid-stream. `javascript:` URLs. An old localStorage column order. A busy DB returning 503 with nothing half-written.

## Likely follow-up questions

1. **Why rebuild the table instead of `ALTER`?** SQLite cannot change a CHECK constraint. The rebuild runs in one `BEGIN IMMEDIATE` transaction: DDL is transactional, so any error rolls back and the old table is untouched.
2. **How do you define the latest stage?** The greatest `status_changed_at` per position, then the greatest `rowid`. The upsert refreshes the date when a stage is set again, so going back to an earlier stage makes it the latest.
3. **Why write SQLite before JSON?** If SQLite is busy, nothing has been written and the two stores cannot diverge. The reverse order could leave JSON saying one thing while the stage history says another.
4. **Why are rejected jobs fetched and then dropped, rather than skipped?** It keeps the code to one filter in `iter_chunks` and keeps `positions` and the JSON data fresh. The cost is wasted LinkedIn calls, which are the slowest part, so skipping them before fetch is the first optimisation.
5. **Why return 200 and ignore `lifecycle_status` in PATCH?** Old callers do not break. The cost is a silent no-op. With no external clients, `extra="forbid"` would also be reasonable.
6. **What would you change first for more data?** Move the pipeline jobs from JSON to SQLite. The JSON file is read whole on every call and only supports one process.
