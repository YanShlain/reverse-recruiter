VERDICT: CHANGES

Round 3 review of company-growth (fullstack, existing repo, JSON storage). Round 1's CLAUDE.md finding is fixed: the stale sentence is gone. Round 1's test-wrapping finding was settled by the user in answers-5.md ("Keep wrapping"), so I don't raise it again. The parser, the entity fields, the API fields and the UI are correct and small. Two things block this round:
- (a) FR-12 now refetches stored jobs. An empty refetch (the live string-instead-of-dict case) wipes the stored company, position, location, work type and URL. Before this job that could not happen to a stored job.
- (b) Round 3 changed `frontend/src/pages/SearchPage.tsx`. No task owns that file, and no build file mentions the change.

## Checklist

1. **Contract**: OK. `JobRow` adds `headcount_growth_pct: float | None` and `fast_growing: bool` (backend/api/models.py:31-32), mapped in `_to_row` (backend/api/routers/search.py:34-35). Pipeline endpoints get both keys from the `@computed_field` in `model_dump` (backend/domain/entities.py:37-40). There are no new endpoints, and the status codes and the `{"detail": {"error", "message"}}` format are unchanged. The header `title` matches the Flow 1 text exactly (frontend/src/components/JobTable.tsx:105).
2. **Hot path**: OK. I counted the per-job work in `iter_chunks` (backend/services/search_service.py:157-167):
   - `get_by_job_id` reads the whole JSON file. This was already there.
   - `has_premium_insights` does one substring check, and a linear regex only when the marker is missing.
   - `get_job_details` runs only for new jobs or stored jobs without the block (FR-12, approved in answers-3/answers-4).
   - `upsert_from_search` does one read and one atomic write, as before.

   No other I/O was added, and CHUNK_SIZE is still 5. This matches NFR-1 and the SLA (second mock search: exactly one fetch, for 1003).
3. **Invariants under concurrency**: OK for this job. `fast_growing` is computed when read and never accepted as input; a stale stored flag is ignored as an extra key. The range check is in the only producer of the value (backend/domain/company_growth.py:25-26). JSON storage is allowed (requirements #3, answers-2). One problem is older than this job: `JsonJobStore.upsert_pipeline` takes the lock separately for the read and for the write, so a PATCH during a streaming search can be lost. design.md Data Model records this, and this job adds no new writer.
4. **Trust boundaries**: OK, with one data-integrity regression (see 8 and Required changes). The page text only reaches a MULTILINE-anchored regex with bounded `\d{1,5}`. The range is -100..10000 and U+2212 is normalized. No request model can set the fields (`test_api_request_body_cannot_set_growth`). React renders plain text and there is no `dangerouslySetInnerHTML`. I read the regex for backtracking: every `[ \t\r]*` group ends at `\n`, so splits are deterministic and it stays linear.
5. **Protocol semantics**: OK. Status codes, prefix, health endpoints and caching are unchanged (NFR-5). The parser never raises, so a parse problem cannot change a status.
6. **UI states**: OK. This job adds no async action. A null value gives an empty cell or "—" (DetailsPanel.tsx:63-73). The round 3 SearchPage change makes the details fetch ignore a late response for a job that is no longer selected. That is correct, but undeclared (see 9). checks.md lists no screenshots.
7. **No test gaming**: OK. Nothing is hard-coded or branched on test ids, and the mock data follows design.md's contract table. Nothing is skipped beyond plan.md `## Skipped`. Gap: no test covers an empty refetch of a stored job keeping its company, position or URL (Required change 1).
8. **Failure modes covered**: CHANGES. FM-1..FM-10, FM-12 and FM-14 each have a `test_risk_fm*`, and FM-11 and FM-13 have Playwright tests. Each uses its Trigger and would fail without its protection:
   - FM-9 fails if the `if job_data.get("description")` guard goes.
   - FM-8 fails if pipeline_service.py:150-153 goes.
   - FM-10 fails if `_cached_details` keeps `not stored.description`.

   The FM-9 protection is incomplete, though. The same empty `Job(job_id=...)` still overwrites company, position, published, location, work_type and url with `""`, because the loop at backend/services/pipeline_service.py:147-148 only skips `None`. I reproduced it with the test file's own fakes: after an empty refetch, the stored company, position, URL and location are all `''` and the row returned is blank. No DISPUTE: the locked FM-9 test is valid, just narrower than the FM title ("wipes stored data").
9. **Simplicity (karpathy)**: CHANGES. The production diff is minimal and has no speculative code. However, `frontend/src/pages/SearchPage.tsx:129-132` was changed during the round 3 build (mtime 15:33:38, inside the 15:31-15:34 build window; the baseline hash equals HEAD). The workplan gives that file to nobody. build-web.md was not updated, and build-api.md says round 3 needed no code change. The `.idea/reverse-recruiter.iml` diff is IDE state from before the job (worktree excludes), not this job's.
10. **Readability for an interview**: Good. The names are clear, and short comments sit at the regex, the range check, the refetch condition and the merge guard. checks.md lists no test over the time budget. See Nits.

### Required changes
1. **Empty refetch wipes stored job fields** (owner: api). In `SearchService.iter_chunks` / `_cached_details` (backend/services/search_service.py:161, 174-180): when a stored job is refetched and the gateway returns a job with an empty `description` (the live string-instead-of-dict case), keep the stored job's data instead of the empty one. One way: have `_cached_details` return the stored job alongside the "needs refetch" decision, and fall back to it when the fresh job has no description. An alternative is to skip empty strings for the string keys in `upsert_from_search` (pipeline_service.py:147-148), but that alone still returns a blank row. Add a builder test that extends the FM-9 setup with stored `company`, `position` and `url` and asserts they survive an empty refetch.
2. **Undeclared edit outside the workplan** (owner: web). `frontend/src/pages/SearchPage.tsx:129-132` (ignore a late `getJob` response) was changed in round 3, but no task owns the file and no build file reports it. The change is small and correct. If it fixed the round 2 Playwright flake (Flow 3 closes 1001 and opens 1003, so a late 1001 response could overwrite the panel), keep it and record it in build-web.md with the reason. Also correct build-api.md's account that the failure was only port contention. If it is not needed, revert it.

## Independent check
| What the brief or an answer asks | In requirements.md? | Met by the code? (path:line) |
|---|---|---|
| "Fast growing"-style growth signal (brief) | yes, FR-1/FR-4 | yes, backend/domain/company_growth.py:19-26; entities.py:33-40 |
| SyncGTM gateway, SYNCGTM_* env vars, company_growth.json 30-day TTL, ICompanyGrowthGateway (brief) | dropped; answers-1 "Yes, use LinkedIn" | correctly not built |
| Parse company-wide 2-year growth from LinkedIn job text, threshold 30 as a guess (answers-1) | yes, FR-1, FR-5 | yes, company_growth.py:11-16; config.py:17-18 |
| Ignore Engineering/function growth and free-text "63% ..." (answers-1) | yes, FR-1 | yes, regex needs the `Company-wide` line right after the `%` line |
| Negative with "-" or U+2212 (answers-1) | yes, FR-3 | yes, company_growth.py:13,24 |
| Non-Premium upsell gives null (answers-1) | yes, FR-2 | yes, mock 1003 gateway.py:382-386, 438-440 |
| `headcount_growth_pct` + `fast_growing` on Job/PipelineJob/JobRow (brief) | yes, FR-4/FR-6 | yes, entities.py:26,37-40; models.py:31-32; search.py:34-35 |
| FAST_GROWING_THRESHOLD_PCT in config (brief, answers-1) | yes, FR-5 | yes, config.py:17-18 (pydantic-settings reads the env var) |
| Mock with a Fast growing job (brief) | yes, FR-7 | yes, gateway.py:388-397 (1001 88, 1005 30) |
| Sortable "Growth" column "+18%" + tag, works with drag and saved order (brief) | yes, FR-8/FR-9 | yes, JobTable.tsx:102-124; `loadOrder` unchanged |
| Same in DetailsPanel (brief) | yes, FR-10 | yes, DetailsPanel.tsx:63-73 |
| Unit tests, integration test in tests/integration/test_api_search.py, Playwright (brief) | yes, NFR-7 | yes, the four new test files |
| Failure must not fail the search; leave fields null (brief) | yes, NFR-3 | parse side yes; a failed refetch keeps description but blanks other stored fields (Required change 1) |
| Don't weaken existing tests (brief) | yes, NFR-7 | yes; scenario 22 edit keeps its assertions; wrapping kept per answers-5 |
| README env var + CLAUDE.md where-things-live and Company size section (brief, answers-1) | yes, FR-11 | yes, README.md:138-140; CLAUDE.md:18, 32-34, 102 |
| Accept stack/JSON/local/perf defaults (answers-2) | yes, Clarifications 2-4 | yes, no new store or container |
| Refetch stored jobs without the block, keep statuses/interviews (answers-3) | yes, FR-12 | yes, search_service.py:177-179; pipeline_service.py:149-153 (status kept; other fields see finding) |
| Refetch on every search that returns such a job (answers-4 "Every search") | yes, Assumptions/design | yes, no throttle; `test_perf_second_search_refetches_only_the_non_premium_job` |
| Keep the test wrapping (answers-5) | n/a (process) | kept |
| Branch dev, don't commit (brief) | n/a (process) | nothing committed |

## Builder claims
| Claim in a build file | True? (path:line) |
|---|---|
| FM-1, 2, 4, 5, 6 handled by the anchored regex and range check (build-api, round 1, "Unchanged") | true: backend/domain/company_growth.py:11-26 |
| FM-7, FM-14: threshold read at access time (build-api) | true: entities.py:37-40 |
| FM-8, FM-9: copy only a non-empty description and non-null growth; pipeline state untouched (build-api) | partly true: pipeline_service.py:149-153 protects description and status; the string fields are still overwritten with `""` by pipeline_service.py:147-148 on an empty refetch |
| FM-10 in `_cached_details` (build-api) | true: search_service.py:177-179 |
| Round 3: "no api code change needed"; round 2 failure was port contention (build-api) | api part true; but SearchPage.tsx changed in the same build window without being reported, which suggests a UI race was (also) fixed |
| Nulls last via the existing compare; `loadOrder` unchanged; no CSS added (build-web) | true: JobTable.tsx sortValue at :123; no style file in the diff |
| Only client.ts, JobTable.tsx, DetailsPanel.tsx changed (build-web "What was built") | false as of round 3: frontend/src/pages/SearchPage.tsx:129-132 also changed |

## Critical logic to audit
1. backend/services/pipeline_service.py:145-155 - the existing-record merge for a refetched job - check exactly which fields a broken refetch can overwrite. Flaw: the loop at :147-148 skips only `None`, so an empty `Job` blanks company, position, published, location, work_type and url, and with FR-12 that now reaches stored (even submitted) jobs. Description, growth, status, stage, `submitted_at` and interviews are safe.
2. backend/services/search_service.py:174-180 - `_cached_details` reuses a stored job only when `has_premium_insights(description)` - explain the "marker OR block" rule. Flaw (small, by design): a page with the marker but a changed growth layout counts as Premium, is never refetched, and keeps null growth forever. The stored job is also discarded on refetch, so nothing can be used as a fallback (see 1).
3. backend/domain/company_growth.py:11-26 - anchored regex plus range check - check that `^[ \t]*` with MULTILINE rejects "63% employee..." (only `[ \t\r]*\n` may follow `%`), that `−` is normalized before `float`, that `123456%` fails because `\d{1,5}` must be followed by `.`/`%`, and that the first match wins. Looks right. Residual risk (accepted in design Security): an employer could paste the exact three-line structure into the body.
4. backend/domain/entities.py:29-40 - growth is filled only when `headcount_growth_pct is None`, and `fast_growing` is a computed field reading global settings - check that a stale stored flag is ignored (FM-7) and that a hand-edited stored out-of-range number would be trusted as-is (the -100..10000 invariant holds only for values from the parser). Otherwise looks right.
5. frontend/src/components/JobTable.tsx:24-29, 102-124 and frontend/src/pages/SearchPage.tsx:125-133 - `formatGrowth` (`Math.round(-0.4)` gives `-0`, printed as "0%"), `sortValue` returns null so nulls sort last, and the late-response guard in `onPositionClick`. Looks right, but the SearchPage change is undeclared (Required change 2).

## Nits
- backend/domain/entities.py:29: the validator is still named `_fill_company_size` but now also fills growth.
- frontend/src/components/DetailsPanel.tsx:3 imports `formatGrowth` from a component module (as the workplan asked). Vite Fast Refresh prefers component-only exports.
- backend/infrastructure/linkedin_mcp/gateway.py:368-372: the mock blocks say "about the company" instead of a company name. Harmless.
- CLAUDE.md:44 "Job: company-growth (in progress)": switch it to "done" when the job lands.
