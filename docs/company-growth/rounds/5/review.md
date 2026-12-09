VERDICT: CHANGES

Round 5 review of company-growth (fullstack, existing repo, JSON storage). Round 3's required change 1 is fixed. An empty refetch now falls back to the stored job (backend/services/search_service.py:163-167), so the stored company, position and URL survive and the returned row is not blank. A builder test covers this (tests/builder/test_internal_empty_refetch.py), and it fails if the fallback is removed: `upsert_from_search` would then copy `company=""`, because pipeline_service.py:147-148 only skips `None`.

Round 3's required change 2 is still open. `frontend/src/pages/SearchPage.tsx:129-132` is changed, no workplan task owns that file, and build-web.md does not mention it. build-web.md's mtime is 15:19, before the round 3 change at 15:33, so it was never updated. build-api.md says "build-web.md carries the explanation", and that is false. This is the only blocking item, and it is small.

## Checklist

1. **Contract**: OK. `JobRow` adds `headcount_growth_pct: float | None` and `fast_growing: bool` (backend/api/models.py:31-32), mapped in `_to_row` (backend/api/routers/search.py:34-35). Pipeline responses get both keys from the `@computed_field` (backend/domain/entities.py:37-40). There is no new endpoint, and status codes and the error format are unchanged. The header `title` text matches Flow 1 exactly (frontend/src/components/JobTable.tsx:105).
2. **Hot path**: OK. Per job in `iter_chunks` (search_service.py:162-169):
   - one `get_by_job_id`, which reads the whole file. This was already there; the old `_cached_details` did the same read.
   - `has_premium_insights`: one substring check, plus a linear regex only when the marker is missing.
   - `get_job_details` only for new jobs, or stored jobs without the block (FR-12, answers-3/4).
   - `upsert_from_search`: one read and one atomic write, as before.

   No other I/O is added, and CHUNK_SIZE stays 5. This matches NFR-1 and the SLA: `test_perf_second_search_refetches_only_the_non_premium_job` shows one fetch on the second search.
3. **Invariants under concurrency**: OK for this job. `fast_growing` is computed on read and a stale stored key is ignored. The range check sits in the only producer (backend/domain/company_growth.py:25-26). JSON storage is allowed (requirements #3, answers-2). One gap is older than this job and is recorded in design.md Data Model: `JsonJobStore.upsert_pipeline` locks the read and the write separately, not the whole read-modify-write. This job adds no new writer.
4. **Trust boundaries**: OK.
   - Page text reaches only a MULTILINE-anchored regex with bounded `\d{1,5}`. Each `(?:[ \t\r]*\n)*` iteration must consume a `\n`, so it stays linear, and the FM-5 hostile inputs pass.
   - The range is -100..10000, and U+2212 is normalized.
   - No request model can set the fields.
   - There is no `dangerouslySetInnerHTML`.
5. **Protocol semantics**: OK. Status codes, prefix, health endpoints and caching are unchanged. The parser never raises.
6. **UI states**: OK. This job adds no new async action. Null shows an empty cell or "—" (DetailsPanel.tsx:63-73). The SearchPage change (see 9) fixes a real race: if you close the panel or switch jobs before `getJob` returns, the old job could reopen the panel (the Flow 3 test does exactly this). checks.md lists no screenshots.
7. **No test gaming**: OK. Nothing is hard-coded or branched on test ids, and the mock data follows design.md's table (gateway.py:368-397, 437-440). The failure mode the locked tests miss (empty refetch blanking company/position/url) now has a builder test. Nothing is skipped beyond plan.md `## Skipped`.
8. **Failure modes covered**: OK. FM-1..FM-10, FM-12 and FM-14 each have a `test_risk_fm*` that uses its Trigger. FM-11 and FM-13 are Playwright tests in frontend/e2e/growth-column.test.ts. FM-9 now has two protections: the description guard (pipeline_service.py:150-151) and the search-service fallback (search_service.py:165-167). The locked FM-9 test fails only if both are removed, while the builder test fails if the fallback alone is removed. This is defense in depth, not a DISPUTE.
9. **Simplicity (karpathy)**: CHANGES. The production diff is small and has no speculative code. But `frontend/src/pages/SearchPage.tsx:129-132` is still an edit outside the workplan's file ownership, and no build file records it (round 3 required change 2, not done). The `.idea/reverse-recruiter.iml` diff is IDE state that predates the job (worktree excludes). It is not this job's work and must not be committed.
10. **Readability for an interview**: Good. The names are clear, and short comments sit at the regex, the range check, the refetch condition, the empty-refetch fallback and the merge guard. checks.md lists no test over the time budget. See Nits.

### Required changes
1. **Record or revert the SearchPage.tsx edit** (owner: web; also fix build-api.md's claim). `frontend/src/pages/SearchPage.tsx:129-132` ignores a late `getJob` response for a job that is no longer selected. The change is correct and needed: it prevents the Flow 3 flake, where closing 1001 and opening 1003 can be overwritten by a late 1001 response. Keep it. Add a short "Out-of-workplan change" note to `docs/company-growth/build-web.md` that names the file, the lines and the reason (the Flow 3 race). Then build-api.md's sentence "build-web.md carries the explanation" becomes true. No code change is needed.

## Nits
- `SearchService._reusable(stored, force=True)` (search_service.py:167, 178-183) uses a boolean flag to mean "convert stored to Job unconditionally". Two small functions would read more plainly: one for the reuse decision, one for the conversion. Another option is to inline `Job.model_validate(stored.model_dump(include=set(Job.model_fields)))` in the fallback. Renaming `_cached_details` to `_reusable` departs from design.md's naming. CLAUDE.md is updated to match, so this is fine.
- `_mock_insights` (gateway.py:368-372) is a module-level helper used only by the mock class's `_INSIGHTS` dict. A class-level constant or a short comment would make that link clear.
- `entities.py` now imports `backend.config` into the domain layer. design.md Assumptions approves this. Mention it when presenting, because it is the one layering exception.

## Independent check
| What the brief or an answer asks | In requirements.md? | Met by the code? (path:line) |
|---|---|---|
| "Fast growing"-style company growth signal (brief) | yes, FR-1/FR-4 | yes, backend/domain/company_growth.py:19-34; entities.py:33-40 |
| SyncGTM gateway, SYNCGTM_* env vars, ICompanyGrowthGateway, company_growth.json 30-day TTL (brief) | dropped by answers-1 ("Yes, use LinkedIn"), recorded | correctly not built |
| Parse company-wide 2-year growth from the LinkedIn job text; threshold 30 is a guess (answers-1) | yes, FR-1, FR-5 | yes, company_growth.py:11-16; config.py:17-18 |
| Ignore Engineering/function growth and free-text "63% ..." (answers-1) | yes, FR-1 | yes, the regex needs `Company-wide` as the next non-blank line after the `%` line (company_growth.py:12-14) |
| Negative with "-" or U+2212 (answers-1) | yes, FR-3 | yes, company_growth.py:12,24 |
| Non-Premium upsell gives null (answers-1) | yes, FR-2 | yes, mock 1003 upsell gateway.py:381-384, 437-440 |
| `headcount_growth_pct` + `fast_growing` on Job/PipelineJob/JobRow (brief) | yes, FR-4/FR-6 | yes, entities.py:26,37-40; models.py:31-32; search.py:34-35 |
| `FAST_GROWING_THRESHOLD_PCT` in config (brief, answers-1) | yes, FR-5 | yes, config.py:17-18 |
| Mock search shows a Fast growing job (brief) | yes, FR-7 | yes, gateway.py:386-397 (1001 at 88, 1005 at 30) |
| Sortable "Growth" column "+18%" with tag, works with drag and saved order (brief) | yes, FR-8/FR-9 | yes, JobTable.tsx:102-124; `loadOrder` unchanged (JobTable.tsx:155-168) |
| Same in DetailsPanel (brief) | yes, FR-10 | yes, DetailsPanel.tsx:63-73 |
| Unit tests, integration test in tests/integration/test_api_search.py, Playwright in frontend/e2e (brief) | yes, NFR-7 | yes, the four new test files plus tests/builder |
| Failure must not fail the search; fields stay null (brief) | yes, NFR-3 | yes; parser never raises, and an empty refetch keeps stored data (search_service.py:165-167) |
| Don't weaken existing tests (brief) | yes, NFR-7 | yes; scenario 22 keeps its assertions, wrapping kept per answers-5 |
| README env var + CLAUDE.md "where things live" / Company size (brief, answers-1) | yes, FR-11 | yes, README.md:138-140; CLAUDE.md:18, 32-34 |
| Accept stack/JSON/local/perf defaults (answers-2) | yes, Clarifications 2-4 | yes, no new store or container |
| Refetch stored jobs without the block, keep statuses and interviews (answers-3) | yes, FR-12 | yes, search_service.py:163-167,178-183; pipeline_service.py:146-153 |
| Refetch on every search that returns such a job (answers-4 "Every search") | yes, Assumptions | yes, no throttle |
| Keep the test wrapping (answers-5) | n/a (process) | kept |
| Resume round 4 (feedback-1) | n/a (process) | n/a |
| Branch dev, don't commit (brief) | n/a (process) | nothing committed (HEAD 2259741) |

## Builder claims
| Claim in a build file | True? (path:line) |
|---|---|
| build-api: an empty refetch falls back to the stored job, so company/position/location/url survive and the row is not blank | True: backend/services/search_service.py:165-167; tests/builder/test_internal_empty_refetch.py asserts the stored fields and `jobs[0].company` |
| build-api: the stored job is read once per job | True: search_service.py:163 (single `get_by_job_id`; `_reusable` is a staticmethod and does no I/O) |
| build-api: FM-9 description guard at pipeline_service.py:150-151 | True |
| build-api: FM-8 state kept on refetch, pipeline_service.py:149-153 unchanged | True: only listed job fields, description and growth are copied; status, stage, interviews and submitted_at are never touched |
| build-api: FM-10 handled in `_reusable` | True: search_service.py:181 returns None unless `has_premium_insights` (or force) |
| build-api: CLAUDE.md names `_reusable` in place of `_cached_details` | True: CLAUDE.md:13, 34, 46, 98 |
| build-api: "build-web.md carries the explanation" of the SearchPage.tsx change | **False**: build-web.md has no mention of SearchPage.tsx (mtime 15:19, before the 15:33 SearchPage edit) |
| build-web: no new async actions; null gives an empty cell / "—" | True for the job's components (JobTable.tsx:106-109, DetailsPanel.tsx:64); omits the SearchPage.tsx async change |
| build-web: formatter shared by export from JobTable.tsx; no CSS added | True: JobTable.tsx:24-29, DetailsPanel.tsx:3 |

## Critical logic to audit
1. backend/services/search_service.py:162-167 - reads the stored job once, reuses it if it has the Premium block, otherwise refetches, and falls back to the stored job when the refetch has an empty description - be ready to explain why the fallback is here rather than in `upsert_from_search` (an upsert-only fix still returns a blank row), and that a stored job with an empty description plus an empty refetch returns the empty stored job - looks right; the `force` flag is a small readability nit.
2. backend/domain/company_growth.py:11-26 - the line-anchored regex and range check - explain why it is linear (each repeated group must consume `\n`, digits bounded to 5), why the first match wins (LinkedIn's block comes after the body; the spoofing residual is accepted in design.md), and that out-of-range values give None rather than being clamped - looks right; note `+` is accepted and `has_premium_insights` is true on the marker alone, so a Premium page whose number format changes is never refetched and stays null.
3. backend/domain/entities.py:28-40 - the after-validator fills `headcount_growth_pct` from `description` when None, and `fast_growing` is a `@computed_field` reading `settings` on each access - explain FR-5 (threshold change applies to stored jobs without a rewrite) and that a stored `fast_growing` key is ignored as extra input - looks right; the domain now imports config (approved in design Assumptions).
4. backend/services/pipeline_service.py:146-153 - the existing-record merge copies a non-empty `description` and a non-None `headcount_growth_pct` - explain why status, stage, interviews and submitted_at can't change, and that `company_size` is not refreshed (out of scope) - looks right; the string-field loop still lets `""` overwrite, which is now covered upstream by the search-service fallback only.
5. frontend/src/components/JobTable.tsx:24-29, 102-124 and 170-178 - `formatGrowth` rounding and signs, the Growth column, and `compareValues` keeping nulls last in both directions - explain why `Math.round(-0.4)` gives "0%" (the template string of -0 is "0") and that `loadOrder` inserts the new column at its default index - looks right.
