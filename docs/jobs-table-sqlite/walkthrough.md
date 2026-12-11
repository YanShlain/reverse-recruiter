## Solution: Jobs table columns, filters, exclusions and SQLite storage

**Approach:** A new stdlib-`sqlite3` store (`backend/infrastructure/sqlite/store.py`) holds five tables: `positions`, `applications`, `excluded_companies`, `excluded_positions`, `last_search`. Every uniqueness rule is a PRIMARY KEY plus `ON CONFLICT`, so the database decides conflicts and there is no check-then-act. `SearchService` upserts every fetched job into `positions`, then drops excluded company keys and position ids before the response. The React table filters in the browser, highlights Score and Growth, and has "X" buttons that call two new endpoints. The JSON pipeline store is unchanged, and saved searches are replaced by a single "last search" row.

**Verification:** Round 1 gate PASS (`rounds/1/checks.md`): 302 pytest tests passed, `npm run build`, Playwright `npm test` (mock mode) and the API smoke boot all passed. The 302 count includes the repo's earlier tests, and 135 Python tests are new or changed for this job (`progress.md`). Review VERDICT: PASS. Every failure mode FM-1..FM-23 has a test (table below). Perf budgets are covered by `test_perf_exclusion_endpoints_p95` (p95 < 200 ms), `test_perf_upsert_100_positions_into_50k` (20 chunks < 1.0 s) and Playwright `perf: filtering 500 rows` (< 500 ms); they passed with the suite, and the gate output holds no measured timings. No package run, no browser screenshots (the review read the code and the specs).

## Design decisions

| Decision | Chosen (`path:line`) | Alternatives | Trade-off | When it breaks |
|---|---|---|---|---|
| Storage | stdlib `sqlite3`, file `DATA_DIR/reverse_recruiter.db` (`store.py:11`, wired in `dependencies.py:26-27`) | Postgres, extend the JSON files | Zero new dependency or service; sits on the Docker data volume. JSON stays for the pipeline (nothing migrated) | More than one backend process: SQLite serializes writers on a file lock, and the JSON store is single-process anyway. Needs > ~50,000 `positions` rows plus many users to matter (design load: < 50,000 rows, ~10 MB) |
| Connection model | One short-lived connection per call, `with closing(...) as conn, conn` commits before returning (`store.py:76,96,117`) | One shared connection, a pool | Safe across threads and requests, durable before the HTTP response (NFR-1) | A connection per call costs about a file open each; fine at one user, wasteful at hundreds of writes per second |
| Journal mode | Default rollback journal, no WAL (`store.py:70`) | WAL | The Docker data dir is a Windows bind mount, where WAL's shared memory file is unreliable | Writers block readers during a commit; irrelevant at this load |
| Concurrency control | `INSERT ... ON CONFLICT DO NOTHING` and `created = cursor.rowcount == 1` from the same statement (`store.py:93-111`) | `SELECT` then `INSERT`, app-level lock | No race window: two double-click requests give exactly one `created:true` | Never "breaks" for correctness; only throughput is limited by the file lock |
| Lock handling | `timeout=BUSY_TIMEOUT_S` = 5 s, read at connect time (`store.py:12,70`); `OperationalError` becomes 503 `storage_unavailable` (`routers/exclusions.py:13-39`) | Retry loop, WAL | Short waits are absorbed; a longer lock gives a clear error | A lock held over 5 s. Also `save_last_search` and `record_status` errors become a 500, not a 503 (review nit) |
| Company identity | `company_key = strip().lower()` in one place (`backend/domain/exclusions.py:1-3`), `excluded_companies.company_key` PRIMARY KEY | Exact text, fuzzy match | "Acme Corp" and "  ACME corp " are one company; no regex | "Acme Corp Inc" and "Acme Corp" are different companies (exact-key match by design) |
| Position identity | LinkedIn job id as PRIMARY KEY; request regex `^[A-Za-z0-9_-]{1,64}$` (`api/models.py:78-85`) | Title text | Ids are stable and unique | LinkedIn reposting a job under a new id comes back |
| `applications` key | Composite `(position_id, status)`, status CHECK of the six progress stages (`store.py:22-30`); a repeat only updates `status_changed_at` (`store.py:118-123`) | One row per job with a status column, a history log | One row per stage reached, with its date, as the user asked | A stage repeated N times loses the earlier dates (only the latest is kept) |
| Writing `applications` | After the JSON write, only for `applied` set by apply and any `progress_stage` in PATCH (`pipeline_service.py:52-57,99-100`) | One transaction across both stores | Simple | Two stores, no shared transaction: if SQLite fails after the JSON write, the stage is saved but the row is missing and the client gets a 500 |
| No foreign keys | Tables are independent (`store.py:15-47`) | FK `applications` to `positions` | Jobs stored before this job are not in `positions`, and still get an `applications` row (FM-23) | Orphan rows can exist; harmless for a single user |
| Excluded filtering | Ids dropped before fetch (`search_service.py:146-152`); company and id sets re-read per chunk after fetching (`search_service.py:180-189`) | Filter only at the end of the search, or only in the browser | A company X clicked during a long search (1-3 min per page) still applies to later chunks | Two small `SELECT` full scans per chunk of 5 jobs; thousands of exclusions are still < 5 ms. Fix if huge: `WHERE company_key IN (...)` |
| Excluded company still stored | Jobs of an excluded company are still fetched, upserted into `positions` and the pipeline, never returned (`search_service.py:180-190`) | Skip fetching them | Meets "every retrieved job is stored"; the company key is only known after the details fetch | Wastes 1 LinkedIn page load per excluded job (seconds each) |
| Last search | Single row, `CHECK (id = 1)`, upsert (`store.py:42-46,126-133`); saved by `POST /search/` before LinkedIn is called (`routers/search.py:103`); `GET /search/last` re-validates and returns `null` on failure (`search.py:113-122`) | Separate PUT endpoint, `localStorage` | Server truth, survives a different browser, no extra call to keep in sync | A locked DB at line 103 fails the whole search with 500 |
| Validation | pydantic request models, 422 (FastAPI default); all SQL uses `?` (`models.py:78-85`, `store.py`) | Manual checks | Bad bodies never reach SQL; hostile text is stored verbatim and rendered as text nodes | None known |
| Table filters | Filtering in the browser in one `useMemo`; text filters are literal `includes`, numeric bounds inclusive and a null value fails a set bound (`JobTable.tsx:271,303-324`) | Server-side filters, regex | Filters only the loaded rows (the user asked for this); no regex injection | Roughly 500 rows loaded is the design limit (NFR-5); tens of thousands of rows would need virtualization or server filtering |
| Highlights | Score: null first, then `> 70` good, `< 50` bad (`JobTable.tsx:196-197`); Growth `> 20` good (`JobTable.tsx:188`) | Rounded text compare | Raw number compare: 70.04 shows "70.0" and is green | None |

## What fails first at scale

Agreed load (requirements NFR-5): one user, one backend process, < 50,000 `positions` rows, <= 500 loaded table rows, up to 5 pages x ~25 = 125 jobs per search.

1. LinkedIn MCP. 1-3 minutes per page of ~25 jobs, one tool call at a time (CLAUDE.md), so a 125-job search takes minutes. SQLite adds < 5 ms per 5-job chunk (design Scaling). Fix: keep the existing reuse of stored job details (`SearchService._reusable`) and skip excluded ids before fetch (already done); do not parallelize, the server has one shared browser.
2. The JSON pipeline store. It rewrites the whole file for each job (`upsert_from_search` is called per job, `search_service.py:178`), so cost grows with pipeline size, and it is single-process. It is out of scope here. Fix: move the pipeline into SQLite, with batching per chunk.
3. SQLite's file lock and the event loop. Store calls are synchronous inside `async def`, so each blocks the event loop for milliseconds, and a lock held by another process blocks up to 5 s. Writers are serialized on the file lock, so many concurrent writers would queue. Fix: `asyncio.to_thread`, WAL on a local (non-bind-mount) volume, or Postgres with a connection pool if it ever becomes multi-user. The exclusion `SELECT`s (2 per chunk, full scan) are the next to grow; fix with `IN (...)` lookups.

The browser comes after these: filtering is one O(n) pass per keystroke (< 100 ms target at 500 rows).

## Frontend review

- Loading: the last-search fetch fills the form once; on failure the defaults stay and no error shows (`SearchPage.tsx:62-81`). Search results stream in chunks, as before.
- Errors and feedback: an X click calls `api.excludeCompany` / `api.excludePosition` (`SearchPage.tsx:146-163`). On error the rows stay, the existing `.error` banner shows the server message and the button is enabled again. The X button is disabled while its request runs (`JobTable.tsx:79-90,118-129`). After success, the rows leave the table and the selection (`SearchPage.tsx:140-144`).
- Filters: a separate second header row (`JobTable.tsx:450-483`), so typing in a filter never sorts or starts a column drag. Select-all acts on visible rows only (`JobTable.tsx:377-383`). Old saved column orders that name `company_size` / `salary` are cleaned (`JobTable.tsx:241-253`).
- Overcomplicated or wrong:
  - `runStreamed(start, failure)` in `SearchPage.tsx:94-117` is generic but now has a single caller; inline it.
  - The Score `cellClass` is a nested ternary (`JobTable.tsx:196-197`): dense but correct.
  - A successful X does not clear an earlier X error banner.
  - A late `GET /search/last` response overwrites what the user already typed (unlikely on localhost).
  - A row that arrives from a stream chunk while an X request runs, and gets selected in that window, stays in the selection (very narrow).
  - The review had no screenshots, so the visual layout was not checked.
- Simplify: add a clear-on-success for the error banner; drop the leftover `profile` parameter in `SearchService.run_search`/`start` and `_stream` (`search_service.py:124,132`, `search.py:62,70`) and `"invalid_filters"` in `_STATUS` (`search.py:19`), both orphaned by the saved-search removal.

## Risks covered by tests

| FM | Failure mode | Test | Enforced in code |
|---|---|---|---|
| FM-1 | Double click on company X, concurrent duplicate insert | `test_risk_fm1_double_click_company_x` | `store.py:93-102` (ON CONFLICT DO NOTHING, rowcount) |
| FM-2 | Same company in a different case or with spaces | `test_risk_fm2_case_and_spaces` | `exclusions.py:1-3`, `store.py:95-100` |
| FM-3 | Same position id seen twice | `test_risk_fm3_same_id_twice_one_row` | `store.py:76-83`, `search_service.py:152` |
| FM-4 | Concurrent upserts from separate connections | `test_risk_fm4_concurrent_upserts_same_key` | `store.py:12,70` (busy timeout), PRIMARY KEYs |
| FM-5 | A repeated status updates only its date | `test_risk_fm5_repeat_status_updates_date` | `store.py:118-123` |
| FM-6 | Lifecycle states written to `applications` | `test_risk_fm6_lifecycle_not_written` | `pipeline_service.py:52-57,99-100` (`confirm` has no call), CHECK `store.py:26-27` |
| FM-7 | Apply on a job that already has a stage | `test_risk_fm7_apply_with_existing_stage_writes_nothing` | `pipeline_service.py:52-57` (only when the stage is newly set) |
| FM-8 | Hostile or SQL-like text | `test_risk_fm8_hostile_text_via_api` (and Playwright `FM-8 (UI)`) | `?` parameters in `store.py`; text nodes in `JobTable.tsx` |
| FM-9 | Invalid or oversized input | `test_risk_fm9_invalid_input_422` | `models.py:78-85` |
| FM-10 | Excluded position id comes back | `test_risk_fm10_excluded_id_never_fetched` | `search_service.py:146-152` |
| FM-11 | Excluded company's jobs come back | `test_risk_fm11_excluded_company_hidden_but_stored` | `search_service.py:180-189` |
| FM-12 | Company excluded while a search streams | `test_risk_fm12_exclusion_during_stream` | `search_service.py:181-183` (sets read after fetching) |
| FM-13 | Restart loses data | `test_risk_fm13_restart_keeps_everything` | `with conn` commit in `store.py`; file path `dependencies.py:26-27` |
| FM-14 | DB locked longer than the busy timeout | `test_risk_fm14_locked_db_503` | `exclusions.py:13-16,24-27`, `store.py:70` |
| FM-15 | Stored last search no longer validates | `test_risk_fm15_corrupt_last_search_is_null` | `store.py:135-145`, `search.py:116-122` |
| FM-16 | Null score or growth highlighted by JS coercion | Playwright `scenario 30 / FM-16` | `JobTable.tsx:188,196-197` (null checked first) |
| FM-17 | Highlight boundaries off by one, wrong colors | Playwright `scenarios 17, 18 / FM-17` | `JobTable.tsx:188,196-197`, `index.css` `.hl-good` / `.hl-bad` |
| FM-18 | Saved-search feature still reachable | `test_risk_fm18_saved_search_endpoints_gone` | routes removed from `routers/search.py` |
| FM-19 | Old saved column order names removed columns | Playwright `FM-13 / FM-19` (`growth-column.test.ts`) | `JobTable.tsx:241-253` (`loadOrder` drops old keys) |
| FM-20 | Hidden or removed rows stay selected | Playwright `scenario 14 / scenario 33 / FM-20a`, `scenario 34 / FM-20b` | `SearchPage.tsx:140-144`, `JobTable.tsx:377-383` |
| FM-21 | The X request fails | Playwright `FM-21` | `SearchPage.tsx:146-163`, `JobTable.tsx:79-90` |
| FM-22 | Filter input treated as a pattern, or null breaks numeric filters | Playwright `scenario 31 / FM-22` | `JobTable.tsx:271,303-324` (`includes`, `bound()`) |
| FM-23 | Stage on a pipeline job that is not in `positions` | `test_risk_fm23_legacy_pipeline_job_gets_application_row` | no foreign keys, `store.py:22-30` |

## How to present it

- Questions that mattered: Should X also hide in later searches (yes, now and later)? What does `applications` mean (one row per job and progress stage, a repeat updates the date)? Do filters run in the browser (yes, only the loaded rows)? Which RDBMS (SQLite)? Is `positions.description` the posting text (no, the position name)? Migrate the JSON pipeline (no)?
- Approach and key insight: let the database enforce the rules. Primary keys plus `ON CONFLICT` make double clicks, repeated ids and repeated statuses safe without locks or a prior `SELECT`. The one place that needs care is ordering: read the exclusion sets after fetching each chunk, so an X clicked mid-search still applies.
- Walk-through: search "engineer" in mock mode with all filters off. The five jobs are fetched, upserted into `positions` (5 rows), and shown. Click "Exclude company BigCo": `POST /exclusions/companies` returns `{"company":"BigCo","created":true}`, the row 1003 leaves the table, and `excluded_companies` has the key `bigco`. Search again: 1003 is fetched and stored, but never returned. Click Apply on 1001: `applications` gets (`1001`, `applied`, date). PATCH `screening`: a second row. Reload the page: the form shows the last search.
- Edge cases to call out: a repeat X returns 200 `created:false`, not 409; a blank or 201-character company is a 422; null Score shows "—" with no red; a numeric filter hides rows with a null value; `C++` and `(` filter as literal text; a lifecycle change never writes `applications`; a locked DB gives 503 on X.

## Likely follow-up questions

1. Why SQLite and not Postgres? Single user, local, one process, stdlib, and the file sits on the Docker data volume. It breaks with several processes or users; the next step is Postgres with a pool. The store is behind small protocols (`ISearchStore`, `IApplicationStore`), so the swap is local.
2. How do you prevent two rows when a user double-clicks X? `INSERT ... ON CONFLICT DO NOTHING` on a PRIMARY KEY; `created` comes from `rowcount` of that statement. There is no check-then-act. `test_risk_fm1_double_click_company_x` runs 2 threads x 10 rounds.
3. Why is the DB split from the JSON pipeline store, and what is the risk? The user chose no migration. The cost is two stores with no shared transaction: a failure between them leaves a saved stage without an `applications` row. The fix is to move the pipeline into SQLite and write both in one transaction.
4. What if a company is excluded while a search is running? Chunks are filtered after fetching, with the exclusion sets read fresh per chunk (`search_service.py:180-189`), so later chunks drop it. `test_risk_fm12_exclusion_during_stream` covers it.
5. Why filter in the browser? The user asked for filters on the shown rows only. It is one O(n) pass inside `useMemo`; at 500 rows the target is < 100 ms. Beyond a few thousand rows you would filter server-side or virtualize.
6. Why does the "last search" save before LinkedIn is called? So a failed search (401, 503) is still what you retyped next time. The cost: a locked DB at that point fails the search with a 500, where the X endpoints return 503.
