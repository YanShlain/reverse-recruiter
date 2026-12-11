VERDICT: PASS

Round 1, fullstack, existing repo (api at the repo root, web in `frontend/`). The gate passed (302 pytest tests, build, Playwright, smoke boot). checks.md lists no browser screenshots, so the UI was checked by reading the code and the Playwright specs only.

## Checklist

1. **Contract**: matches design.md. `POST /exclusions/companies|positions` return 200 `{company|position_id, created}` and 503 `storage_unavailable` on `sqlite3.OperationalError` (`backend/api/routers/exclusions.py:13-39`). 422 is FastAPI's default. `GET /search/last` returns the model or `null` (`backend/api/routers/search.py:113-122`). The saved-search routes are deleted, so they return 404.
2. **Hot path**: X request = 1 connection, 1 `INSERT ... ON CONFLICT`, 1 commit. Search = 1 `SELECT` of excluded ids in `start`, then per 5-job chunk 1 `executemany` upsert transaction plus 2 full `SELECT`s of the small exclusion tables (`search_service.py:146,180-183`). Well inside NFR-3 (< 200 ms p95, < 1 s per 100 jobs). The perf tests cover both numbers.
3. **Invariants under concurrency**: every uniqueness rule is a PRIMARY KEY with `ON CONFLICT`. `created` comes from the same statement's `rowcount` (`store.py:93-111`). There is no check-then-act. The CHECK constraints cover `status` and `id = 1`. Each operation uses its own connection with a busy timeout. SQLite is in requirements.md (user's choice), and the JSON pipeline store is unchanged.
4. **Trust boundaries**: pydantic validates on the server: company stripped, 1..200; `position_id` regex `^[A-Za-z0-9_-]{1,64}$`; company/position stripped, <= 200/300 (`backend/api/models.py:78-85`). All SQL uses `?` parameters. React renders everything as text nodes, with no `dangerouslySetInnerHTML`. The last search is re-validated when read.
5. **Protocol semantics**: a repeat X returns 200 with `created:false` (never 409); locked DB returns 503; removed routes return 404; `null` body for no last search. No caching headers are needed.
6. **UI states**: each X button is disabled while its request runs (`JobTable.tsx:333-342`). On error the rows stay, the `.error` banner shows the server message and the button is enabled again (`SearchPage.tsx:146-163`). If loading the last search fails, the form silently keeps its defaults. No input is lost. No screenshots were listed to check visually.
7. **No test gaming**: no hard-coded outputs and no branches on test inputs. The only test-facing choice is reading `BUSY_TIMEOUT_S` at connect time, which design.md asks for. All failure modes are reachable by locked tests; the `## Skipped` items (undo, migration, confirm dialog) are approved.
8. **Failure modes covered**: every FM has a test. FM-1..15 and FM-23 have `test_risk_fm*` in `tests/unit` and `tests/integration`; FM-8 UI and FM-16, 17, 19, 20, 21, 22 have Playwright tests in `frontend/e2e/jobs-table.test.ts` and `growth-column.test.ts`. I read FM-1, 2, 10, 12, 14 and 21 against the code: each would fail if its protection were removed. No disputes.
9. **Simplicity (karpathy)**: one store class, one tiny domain helper, one router. No new dependencies. Each builder stayed in its workplan files (`git show --stat aa74a6d c69e061`). Three small orphans are left from the saved-search removal (see Nits).
10. **Readability for an interview**: clear names, and short comments at the invariants (`store.py:14`, `search_service.py:146,180`, `JobTable.tsx:318,377`). The Score `cellClass` nested ternary is dense but readable. No test run is listed as over the time budget.

## Independent check

| What the brief or an answer asks | In requirements.md? | Met by the code? (path:line) |
|---|---|---|
| 1. Remove "Company size" and "Salary" columns | FR-1 | Yes: `frontend/src/components/JobTable.tsx:72-234` (not in COLUMNS; `loadOrder` drops old keys, :241-253) |
| 2. A filter on each column | FR-2 | Yes: `JobTable.tsx:303-324` (filtering), `:450-483` (filter row, text and min/max inputs) |
| 3. Growth > 20%: light green background, bold dark green font | FR-3 | Yes: `JobTable.tsx:188`, `frontend/src/index.css` `.job-table td.hl-good` |
| 4. Score > 70 green; < 50 light red | FR-4 | Yes: `JobTable.tsx:196-197` (null checked first), `index.css` `.hl-bad` |
| 5. Company "X" stores the company in the excluded-companies table | FR-5 | Yes: `backend/api/routers/exclusions.py:20-28`, `backend/infrastructure/sqlite/store.py:93-102`, UI `JobTable.tsx:79-90`, `SearchPage.tsx:146-154` |
| 6. Position "X" stores company and position in a dedicated table | FR-6 | Yes: `exclusions.py:31-39`, `store.py:104-111`, UI `JobTable.tsx:118-129` |
| 7. `positions` table (Position Id primary key, company, description) | FR-7 | Yes: `store.py:16-21,72-83`; called per chunk in `search_service.py:180` |
| 7. `applications` table (id, company, name, status, date; key id + status) | FR-8 | Yes: `store.py:22-30,113-124`; `pipeline_service.py:21-25,52-57,99-100` |
| 8. Remove saved searches; save the most recent search on Search | FR-9 | Yes: routes, service and store deleted; `search.py:103` saves; `SearchPage.tsx:62-81` fills the form |
| A1 Company X hides now and in later searches | FR-5 | Yes: `SearchPage.tsx:149-151` (now), `search_service.py:181-189` (later) |
| A2 Position X hides by id now and later | FR-6 | Yes: `SearchPage.tsx:156-160`, `search_service.py:146-152` and `:183-189` |
| A3 One row per status; a repeat updates the date | FR-8 | Yes: `store.py:118-123` (`DO UPDATE SET status_changed_at`) |
| A4 Filters apply only to shown rows, in the browser | FR-2 | Yes: `JobTable.tsx:303-324` |
| A5 Reload the last search into the form; drop saved endpoints; ignore `saved_searches.json` | FR-9 | Yes: `SearchPage.tsx:62-81`; no code reads the file |
| A6 Statuses = progress stages only | FR-8 | Yes: CHECK `store.py:26-27`; `_record` takes only a `ProgressStage` |
| A7 `positions.description` = position name | FR-7 | Yes: `store.py:75` (`j.position` twice) |
| A8 No undo | Out of scope | n/a |
| N2 SQLite | STORAGE | Yes: stdlib `sqlite3`, `DATA_DIR/reverse_recruiter.db` (`dependencies.py:26-27`) |
| Durability: committed before the response | NFR-1 | Yes: `with closing(...) as conn, conn:` in every write (`store.py`) |
| Concurrency: one row per key | NFR-2 | Yes: PK plus `ON CONFLICT` on all tables |
| Performance: X p95 < 200 ms, storage < 1 s per 100 jobs | NFR-3 | Yes: one statement per X; one transaction per chunk |
| Bound SQL parameters, no auth | NFR-4 | Yes: `?` placeholders only |
| Logging + health/ready | NFR-6 | Yes: router registered with the others (`backend/main.py:55`) |
| Docker, DB on the data volume | NFR-8 | Yes: no compose change; the file sits under `DATA_DIR` |
| No confirmation dialog on X | Clarification 13 | Yes: direct click handler |
| No JSON migration | Clarification 14 | Yes: none |

## Builder claims

| Claim in a build file | True? (path:line) |
|---|---|
| FM-1/2/4/8: `ON CONFLICT DO NOTHING` + `rowcount`, `company_key` in one place, `?` params | True: `store.py:93-111`, `backend/domain/exclusions.py:1-3` |
| FM-3: positions upsert `DO UPDATE`; ids deduped in `start` | True: `store.py:76-83`, `search_service.py:152` |
| FM-5/6/7/23: `_record` called only from `mark_in_progress` (when the stage is newly set) and `update` (when `progress_stage` is given); no FKs | True: `pipeline_service.py:52-57`, `:99-100`; `confirm` has no call; the schema has no FKs |
| FM-9: request models validate | True: `models.py:78-85` |
| FM-10/11/12: ids dropped in `start`; exclusion sets read per chunk after fetching | True: `search_service.py:146-152`, `:180-189` |
| FM-13: commit before return; file `DATA_DIR/reverse_recruiter.db` | True: `store.py` `with conn`; `dependencies.py:26-27` |
| FM-14: `OperationalError` mapped to 503; timeout read at connect time | True: `exclusions.py:13-16,24-27`; `store.py:68-70` |
| FM-15: invalid stored value returns null | True: `store.py:135-145`, `search.py:116-122` |
| FM-18: saved-search routes deleted | True: `search.py` has only `POST /` and `GET /last` |
| Web: X disabled while pending, rendered only when handlers are passed (none on the Pipeline page) | True: `JobTable.tsx:79,118,85,124`; `PipelinePage.tsx` unchanged |
| Web: the filter row is a separate `<tr>`, so its events never sort or drag | True: `JobTable.tsx:450`; the inputs are not inside the draggable/clickable `<th>` |
| Web: select-all acts on visible rows | True: `JobTable.tsx:377-383` |
| "`_stream`'s unused `profile` parameter was left in place (surgical change)" | True, but the reason doesn't hold: the job's own removal of `run_saved` orphaned it, so karpathy rule 3 says remove it (Nit) |

## Critical logic to audit

1. `backend/services/search_service.py:180-189`: per chunk, upserts every fetched job into `positions`, then re-reads both exclusion sets and filters `shown` by `company_key` and id before `merge_search_snapshot`. Check: this enforces invariant 38 (no excluded company or id after a successful X). It holds because the read and the yield have no real await point between them on the single event loop. Flaw (small): if `upsert_positions` raises `OperationalError` mid-stream, the client gets a generic `internal_error` event, not `storage_unavailable`. Acceptable under the design.
2. `backend/infrastructure/sqlite/store.py:93-111`: `exclude_company` / `exclude_position` use `INSERT ... ON CONFLICT DO NOTHING` and take `created = rowcount == 1` from the same statement. Check: there is no prior SELECT, and the key comes from `company_key()` (strip + lower) in one place, so concurrent double clicks give exactly one `created:true`. Looks right.
3. `backend/services/pipeline_service.py:52-57, 99-100`: `applications` is written after the JSON store write: `applied` only when `mark_in_progress` set it, and any `progress_stage` in `update`. Check: lifecycle paths (`confirm`, `rejected`, `lifecycle_status`) never call `_record`. Flaw (small): two stores, no shared transaction. If SQLite fails after the JSON write, the stage change is saved but the `applications` row is missing, and the client gets a 500 (`OperationalError` is not mapped). Be ready to explain that trade-off.
4. `backend/api/routers/search.py:103` and `:113-122`: the validated body is stored before LinkedIn is called; `GET /last` re-validates with `SearchRequest` and returns `null` on `ValidationError`. Check: a 422 body never reaches line 103 because FastAPI validates first. Flaw (small): a locked DB at line 103 makes the whole search fail with 500, which the builder acknowledges.
5. `frontend/src/components/JobTable.tsx:196-197, 303-324`: the Score highlight checks `null` before `< 50` (FM-16). Numeric filters use `bound()`: empty or NaN means no bound, bounds are inclusive, and a null value fails a set bound. Text filters use literal `includes` (FM-22). Looks right. Also check `SearchPage.tsx:140-144`: `dropRows` computes `removed` from the `rows` captured when X was clicked. A row of the same company that arrives from a stream chunk while the X request runs, and gets selected in that window, is removed from the table but stays in `selected`. This is a very narrow window (Nit).

## Nits

- Orphans left by removing saved searches (karpathy rule 3: clean up what your change orphaned):
  - the `profile` parameter in `SearchService.run_search` / `start` (`search_service.py:124,131`) and `_stream` (`search.py:62,70`), now never passed;
  - `"invalid_filters": 422` in `_STATUS` (`search.py:19`), which only saved-search runs raised;
  - the generic `runStreamed(start, failure)` helper (`SearchPage.tsx:94-117`), which now has one caller.
- Stale doc text: `CLAUDE.md:21` still says SearchPage has "saved searches"; the docstring in `backend/domain/search_filters.py:9` still mentions saved searches.
- A successful X doesn't clear an earlier X error banner (`SearchPage.tsx:146-163`).
- If the user types in the form before `GET /search/last` returns, the late response overwrites the input (`SearchPage.tsx:62-81`). Unlikely on localhost.
- `save_last_search` and `record_status` `OperationalError`s surface as 500, not 503 like the X endpoints. The design only specifies 503 for X, so this is not a contract break.
- checks.md lists no browser screenshots, so the review could not confirm visually that the page is usable.
