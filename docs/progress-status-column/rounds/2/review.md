VERDICT: CHANGES

1. **Contract**: matches design.md. PATCH body is `progress_stage` only, unknown keys are ignored, and 404/422/503 use the design's bodies (backend/api/routers/pipeline.py:40-59). `GET /pipeline` takes no parameters (:17-22). `/apply` is unregistered, so it returns 404 (backend/main.py:9,49-54). `/pipeline/confirm` returns 405. `JobRow` no longer has `lifecycle_status` or `dimmed` (backend/api/models.py:24-42).
2. **Hot path**: OK. `GET /pipeline` = 1 JSON read + 1 `latest_stages()` SQL. `GET /pipeline/{id}` = 1 JSON read + 1 SQL. `PATCH` = JSON read, 1 SQL upsert, JSON read+write, 1 SQL read. Search adds 1 SQL read per chunk of 5. This matches the SLA. The perf tests check it (600 jobs p95 < 500 ms; 5,000 rows < 50 ms).
3. **Invariants under concurrency**: OK. The migration takes `BEGIN IMMEDIATE` first and checks "already migrated" inside the lock (backend/infrastructure/sqlite/store.py:80-97). Stage rows use the PK + `ON CONFLICT DO UPDATE` (:147-158). The JSON store is pre-existing repo storage, which wins over the JSON-permission rule. Its read-modify-write is not one lock span (job_store.py:13-19,35-38), but nothing can yield between the read and the write in one event loop. The shown stage comes from SQLite, so a lost JSON stage write cannot change what the user sees.
4. **Trust boundaries**: OK. `progress_stage` is validated by the enum, giving 422 (models.py:44-46). The SQL is constant with `?` parameters. Position links render only for `^https?://` URLs, with `target=_blank rel=noreferrer` (frontend/src/components/JobTable.tsx:103-109). There is no `dangerouslySetInnerHTML`. The favicon has no script.
5. **Protocol semantics**: OK. Unknown path → 404, wrong method → 405, busy SQLite → 503 `storage_unavailable` on PATCH. No caching headers are involved.
6. **UI states**: FINDING. The only mutation left in the app, the Progress select (frontend/src/components/DetailsPanel.tsx:41-44), has no error state. A 503 `storage_unavailable` (the FM-17 path built for this job), a 404 or a network error becomes an unhandled promise rejection. The select snaps back with no message. The rewritten Pipeline page (frontend/src/pages/PipelinePage.tsx:11-24) has no loading or error state. A failed `GET /pipeline` shows an empty table, which looks the same as "no staged jobs". `openDetails` does not catch a failed `getJob`. checks.md lists no screenshots, so the page could not be checked visually.
7. **No test gaming**: OK. There are no hard-coded outputs and no test-only branches. The `data-testid="results-table"` added in round 2 (PipelinePage.tsx:30) is in the workplan's agreed test-id interface. Every FM is reachable by a locked test, so no builder tests were needed. plan.md `## Skipped` lists only "Containers" (proposed, not marked approved). The design keeps Docker unchanged and the plan was approved, so nothing approved is missing.
8. **Failure modes covered**: OK. FM-1..FM-18 each have a `test_risk_*` or a Playwright spec that uses its Trigger (tests.md map checked against the files). FM-17 fails if the record/JSON order is swapped, because JSON would then say `interview`. FM-9 fails without the per-chunk `latest_stages()` read. FM-2 is weaker than it looks: an outside-the-lock check would still pass, because a double migration is idempotent. It does fail if the transaction is removed. No DISPUTE.
9. **Simplicity (karpathy)**: OK, with nits. No new dependency, endpoint or abstraction, and builders stayed in their workplan files. Two things fall outside the job: the uncommitted `.gitignore` line `.gstack/` (owned by no task, see Nits), and the stage-overlay rule written twice (search_service.py:194-197 vs pipeline_service.py:27-33).
10. **Readability for an interview**: good. Short comments sit at the invariants (store.py:73-78, pipeline_service.py:55, search_service.py:192-193) and there is no dead code. The `_SCHEMA` `.replace("{applications}", _APPLICATIONS.format(name="IF NOT EXISTS applications"))` trick (store.py:49-51) is a little clever. No test ran over the time budget.

## Required changes
1. `frontend/src/components/DetailsPanel.tsx` `updateStage` (:41-44): wrap it in `try/catch`. Keep an `error` state and render it as `<p role="alert" data-testid="details-error">{error}</p>` near the Progress select. Clear it on the next successful change. `errorFrom` in `api/client.ts:4-11` already turns `{"detail":{"message":"Storage is busy, try again"}}` into readable text. Wrap `addInterview` the same way while you are there, so the panel's error handling is consistent.
2. `frontend/src/pages/PipelinePage.tsx`: render `query.isLoading` ("Loading…") and `query.isError` (`query.error.message`) above the table. Catch a failed `api.getJob` in `openDetails` (:21-24), as SearchPage.tsx:166-184 already does.

## Independent check
| What the brief or an answer asks | In requirements.md? | Met by the code? (path:line) |
|---|---|---|
| brief: tab icon, preferably a suitcase; answers-2 #6: simple SVG `favicon.svg` | FR-1 | yes - frontend/index.html:6, frontend/public/favicon.svg:1-6 |
| brief + answers-2 #1: drop `LifecycleState` from backend and API | FR-3 | yes - backend/domain/enums.py (class removed), backend/domain/entities.py:59,78, backend/api/models.py:24-46 |
| brief: Status = most recent stage "in the positions table" | FR-4 + Assumption (= `applications`) | yes - backend/infrastructure/sqlite/store.py:160-170, backend/services/pipeline_service.py:27-40, backend/services/search_service.py:192-198 |
| brief: Position value is the LinkedIn URL | FR-6 | yes - frontend/src/components/JobTable.tsx:103-109 |
| brief: remove URL column | FR-7 | yes - JobTable.tsx COLUMNS has no `url`; `loadOrder` drops unknown keys (:246-257) |
| brief: Status cell click opens the details panel, not Position | FR-8 | yes - JobTable.tsx:222-237, SearchPage.tsx:166,316, PipelinePage.tsx:21-24,31 |
| brief: `ProgressStage.REJECTED = "rejected"` | FR-2 | yes - enums.py:11; CHECK store.py:14-22; migration :73-100 |
| answers-2 #3 / answers-3 #4: rejected never shown again in search; still listed on Pipeline | FR-10, FR-12 | yes - search_service.py:192-198; pipeline_service.py:36-40 |
| answers-2 #4 / #7: details panel shows only the progress stage | FR-9 | yes - DetailsPanel.tsx:11,81-99 |
| answers-2 #5: no stage -> "N/A", bold grey, clickable | FR-4 | yes - JobTable.tsx:227,232; frontend/src/index.css `.status-na` |
| answers-3 #1: remove Apply (Apply (N), Re-open URLs, POST /apply) | FR-11 | yes - routers/apply.py deleted, main.py:9,49-54; SearchPage.tsx; utils/applyBatch.ts deleted |
| answers-3 #2: Pipeline = every job ever staged, one table; no sub-tabs, Review queue bar or link, confirm | FR-12 | yes - PipelinePage.tsx:7-43, App.tsx:11-12, routers/pipeline.py (confirm removed) |
| answers-3 #3: Skip removed, X exclusions kept | FR-11/FR-12 | yes - no skip path left; exclusions untouched |
| answers-3 #5: drop old lifecycle field, keep the 3 existing stages | FR-13 | yes - job_store.py:13-15 (no rewrite on read), JSON fallback pipeline_service.py:27-33, model_dump drops the key on next write |
| answers-1: source branch `dev` | n/a (process) | branch cut from ceec5b1 |

## Builder claims
| Claim in a build file | True? (path:line) |
|---|---|
| FM-1/FM-2: migration in one `BEGIN IMMEDIATE`, check inside the lock, rollback on error | true - backend/infrastructure/sqlite/store.py:80-97 |
| FM-4/FM-5: `latest_stages` uses ROW_NUMBER over `status_changed_at DESC, rowid DESC` | true - store.py:160-170 |
| FM-6: SQLite stage over JSON stage via `_with_stage` / `list_pipeline` | true - pipeline_service.py:27-40 |
| FM-7/FM-17: record first, then JSON; `OperationalError` → 503 | true - pipeline_service.py:55-58, routers/pipeline.py:54-59. Small flaw: `_shown()` reads SQLite again after the JSON save (:59), so a lock that starts in that window returns 503 for a write that succeeded |
| FM-8/9/10: rejected dropped per chunk in `iter_chunks` | true - search_service.py:192-198 |
| FM-11/12: no apply router, no confirm, enum body with extra keys ignored | true - main.py:9,49-54; routers/pipeline.py; models.py:44-46 |
| "Stage overlay is applied on returned jobs only, so reads never rewrite JSON" | true - job_store.py:13-15; FM-3 test asserts the bytes are unchanged |
| `grep LifecycleState|lifecycle_status|... backend` is empty | true (only stale `__pycache__` binaries match) |
| frontend r1: Search page `openDetails` falls back to row data on a failed GET | true - SearchPage.tsx:181-183 |
| frontend r1: Pipeline `openDetails` does not catch a failed `getJob` ("kept surgical") | true, and that is finding 6: the page was rewritten by this job |
| frontend r2: "Async states and error handling: unchanged" | true, and that is finding 6: the stage-change 503 this job added is never shown |
| frontend r2: only `data-testid="results-table"` added | true - git diff shows a one-attribute change at PipelinePage.tsx:30 |

## Critical logic to audit
1. backend/infrastructure/sqlite/store.py:73-100 - rebuilds `applications` with the new CHECK in one `BEGIN IMMEDIATE` transaction (create `applications_new`, `INSERT ... SELECT ... ORDER BY rowid`, drop, rename). Check: the lock is taken before the "has `'rejected'`?" test; the column list is explicit; every path closes the connection. Small flaw: `except BaseException: conn.execute("ROLLBACK")` raises "no transaction is active" if SQLite already rolled back automatically (for example on SQLITE_FULL or IOERR). That error would hide the original one. Use `if conn.in_transaction: conn.execute("ROLLBACK")`.
2. backend/services/pipeline_service.py:50-59 - `update` writes `applications` first, then JSON, then returns `_shown()`. Check that a locked database aborts before the JSON write, so the stores never diverge (FM-17). Flaw: the `latest_stages()` read inside `_shown` comes after both writes. If the database is locked at that moment, the client gets 503 although the stage was saved. Harmless (retrying is idempotent), but be ready to explain it.
3. backend/infrastructure/sqlite/store.py:160-170 - "latest stage" = ROW_NUMBER per position by `status_changed_at DESC, rowid DESC`. Looks right for FM-4/FM-5. Subtle point: `ON CONFLICT DO UPDATE` (:152-157) keeps the row's original `rowid`. On an exact timestamp tie, a stage that was set again can therefore lose to a stage inserted later. This needs identical microsecond ISO strings, so in practice it cannot happen.
4. backend/services/search_service.py:192-198 - reads `latest_stages()` once per chunk, after fetching, applies it and drops `rejected`. Looks right (FM-8/9/10): rejected jobs are still stored and counted in `total`. It repeats the rule in `PipelineService._with_stage`. Reusing it, e.g. through `self._pipeline`, would make "one helper" literally true.
5. frontend/src/components/JobTable.tsx:103-109 and :222-237 - the Position link is rendered only for `/^https?:\/\//i`, with `target=_blank rel=noreferrer` (`noreferrer` implies `noopener`). The Status `<button type="button">` shows the stage or `N/A` with `status-na`, and `filterText` maps null to "N/A". Looks right. `DetailsPanel.tsx:84-93` correctly shows the disabled "— not set —" option, so the first choice is not swallowed (FM-15).

## Nits
- The uncommitted `.gitignore` line `.gstack/` is not part of this job and no task owns it. Leave it out of the job's commit.
- CLAUDE.md still says `DetailsPanel.tsx (status, progress, interviews)` and has a "Lifecycle / progress / interview rules" row. Both are stale now that the lifecycle is gone.
- `list_pipeline`'s final `if j.progress_stage is not None` (pipeline_service.py:40) is redundant, because `list_with_stage` already returns only staged jobs.
- `store.py:49-51`: `_APPLICATIONS.format(name="IF NOT EXISTS applications")` puts a clause into a "name" slot. Two explicit strings, or a `{if_not_exists}` slot, would read more plainly.
- `test_risk_fm2_concurrent_migration` cannot tell an in-lock check from an outside-the-lock check, because the double migration is idempotent. It does catch a missing transaction.
- Pre-existing: `addInterview` has no error state either (covered by Required change 1).
