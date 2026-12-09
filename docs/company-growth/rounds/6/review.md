VERDICT: PASS

Round 6 review of company-growth (fullstack, existing repo, JSON storage). The one open item from round 5 is closed. build-web.md now has an "Out-of-workplan change" section. It names `frontend/src/pages/SearchPage.tsx:125-135` and gives the reason (the Flow 3 late-response race), so build-api.md's pointer to it is now true. No production code changed since round 5. An independent read of the diff found no contract, concurrency, security or test-gaming problem.

## Checklist

1. **Contract**: OK. `JobRow` adds `headcount_growth_pct: float | None` and `fast_growing: bool = False` (backend/api/models.py:31-32), mapped in `_to_row` (backend/api/routers/search.py:34-35). Pipeline responses get both keys through the `@computed_field` (backend/domain/entities.py:37-40). There is no new endpoint, status code or error format, and no request model accepts the fields. The header `title` matches Flow 1 word for word (frontend/src/components/JobTable.tsx:105).
2. **Hot path**: OK. Per job in `iter_chunks` (backend/services/search_service.py:162-169):
   - one `get_by_job_id`, a whole-file read that was already there before this job;
   - `has_premium_insights`, a substring check plus a linear regex;
   - `get_job_details` only for new jobs or stored jobs without the block (FR-12, answers-3/4);
   - one `upsert_from_search` (read plus atomic write), unchanged.

   CHUNK_SIZE is unchanged. This matches NFR-1 and the SLA: the second mock search fetches only 1003 (tests/integration/test_api_search.py:175).
3. **Invariants under concurrency**: OK. JSON storage is approved (requirements #3, answers-2). `fast_growing` is computed on read and never stored as input. The range check sits in the only producer (backend/domain/company_growth.py:25-26). Refetch state is kept because the merge copies only job fields (backend/services/pipeline_service.py:146-153). One gap is older than this job and is recorded in design.md Data Model: the store locks the read and the write separately. This job adds no concurrent writer.
4. **Trust boundaries**: OK.
   - The page text reaches only a MULTILINE, line-anchored regex with bounded `\d{1,5}`. Each repeated group must consume a `\n`, so the regex is linear, and the FM-5 hostile inputs run within budget.
   - The accepted range is -100..10000, and U+2212 is normalized.
   - No `dangerouslySetInnerHTML` was added. React escapes all text.
5. **Protocol semantics**: OK. Status codes, the `/api/v1` prefix, health endpoints and caching are unchanged. The parser never raises (NFR-3).
6. **UI states**: OK. This job adds no new async action. Null growth shows an empty cell (JobTable.tsx:106-108) or "—" (DetailsPanel.tsx:64). The SearchPage change makes the existing details fetch safe against late responses. checks.md lists no screenshots, so there were none to open.
7. **No test gaming**: OK. Nothing is hard-coded or branched on test ids. The mock data follows design.md's table (backend/infrastructure/linkedin_mcp/gateway.py:368-397, 437-440). The failure mode the locked tests can't isolate (an empty refetch blanking company, position and url) has a builder test, tests/builder/test_internal_empty_refetch.py. Nothing is skipped beyond plan.md `## Skipped`.
8. **Failure modes covered**: OK.
   - FM-1..FM-10, FM-12 and FM-14 each have a `test_risk_fm*` that uses its Trigger. FM-11 and FM-13 are covered by Playwright tests in frontend/e2e/growth-column.test.ts.
   - FM-9 has two layers of protection: the description guard (pipeline_service.py:150-151) and the fallback to the stored job (search_service.py:164-167). The locked FM-9 test catches only the removal of both, and the builder test catches the removal of the fallback. Each layer is therefore covered, so there is no DISPUTE.
9. **Simplicity (karpathy)**: OK.
   - The production diff is about 100 lines and has no speculative options or new dependencies.
   - SearchPage.tsx is outside the workplan's file ownership. The edit is 3 lines, needed for the Flow 3 test to be reliable, and now recorded in build-web.md.
   - `.idea/reverse-recruiter.iml` is changed in the working tree. It is IDE state (worktree excludes) that predates the job. It is not this job's work and must not be committed.
10. **Readability for an interview**: Good. Names are clear, and short comments sit at the regex, the range check, the refetch condition, the empty-refetch fallback and the merge guard. checks.md lists no test over the time budget.

## Nits
- backend/services/search_service.py:167: `self._reusable(stored, force=True) or job`. With `stored` not None and `force=True`, `_reusable` always returns a Job, so `or job` is dead. The boolean `force` flag also mixes two jobs (deciding whether to reuse, and converting). Inlining `Job.model_validate(stored.model_dump(include=set(Job.model_fields)))` in the fallback would read more plainly.
- backend/infrastructure/linkedin_mcp/gateway.py:368: `_mock_insights` is a module-level helper used only by `MockLinkedInGateway._INSIGHTS`. It could sit next to the class or carry a one-line comment.
- backend/domain/entities.py:6 imports `backend.config` into the domain layer. design.md Assumptions approves this. Mention it when presenting, because it is the one layering exception.
- `_cached_details` was renamed to `_reusable`, which departs from design.md's naming. CLAUDE.md is updated to match.

## Independent check
| What the brief or an answer asks | In requirements.md? | Met by the code? (path:line) |
|---|---|---|
| A "Fast growing"-style company growth signal (brief) | yes, FR-1/FR-4 | yes, backend/domain/company_growth.py:19-34; backend/domain/entities.py:28-40 |
| SyncGTM gateway, SYNCGTM_* env vars, ICompanyGrowthGateway, company_growth.json with a 30-day TTL (brief) | dropped by answers-1 ("Yes, use LinkedIn"), recorded in Clarifications #1 and #3 | correctly not built |
| Parse company-wide 2-year growth from the LinkedIn job text; the 30% threshold is a guess (answers-1) | yes, FR-1, FR-5 | yes, company_growth.py:11-16; backend/config.py:17-18 |
| Ignore function growth (Engineering) and free text such as "63% ..." (answers-1) | yes, FR-1 | yes, the regex needs `Company-wide` as the next non-blank line after the `%` line (company_growth.py:12-14) |
| Negatives with "-" or U+2212 (answers-1) | yes, FR-3 | yes, company_growth.py:12, 24 |
| Non-Premium upsell text gives null (answers-1) | yes, FR-2 | yes, mock 1003 (gateway.py:381-384, 437-440) |
| `headcount_growth_pct` and `fast_growing` on Job, PipelineJob and JobRow (brief) | yes, FR-4/FR-6 | yes, entities.py:26, 37-40; models.py:31-32; search.py:34-35 |
| `FAST_GROWING_THRESHOLD_PCT` in config (brief, answers-1) | yes, FR-5 | yes, config.py:17-18 |
| A mock search shows a Fast growing job (brief) | yes, FR-7 | yes, gateway.py:386-397 (1001 at 88%, 1005 at 30%) |
| Sortable "Growth" column ("+18%") with a tag, working with drag-reorder and the saved order (brief) | yes, FR-8/FR-9 | yes, JobTable.tsx:24-29, 102-124; `loadOrder` unchanged |
| The same in DetailsPanel (brief) | yes, FR-10 | yes, DetailsPanel.tsx:63-73 |
| Unit tests, an integration test in tests/integration/test_api_search.py, a Playwright check in frontend/e2e (brief) | yes, NFR-7 | yes, the four new test files plus tests/builder |
| A failure must not fail the search; the fields stay null (brief) | yes, NFR-3 | yes, the parser never raises, and an empty refetch keeps stored data (search_service.py:164-167; pipeline_service.py:150-151) |
| Don't weaken existing tests (brief) | yes, NFR-7 | yes, scenario 22 keeps its assertions; the line wrapping is kept per answers-5 |
| README env var; CLAUDE.md "where things live" and Company size section (brief, answers-1) | yes, FR-11 | yes, README.md:138-140; CLAUDE.md "Where to find things" table, "Company size"/"Company growth" paragraphs and Env vars line |
| Accept the stack, JSON storage, local run and performance defaults (answers-2) | yes, Clarifications #2-4 | yes, no new store or container |
| Refetch stored jobs without the block and keep statuses and interviews (answers-3) | yes, FR-12 | yes, search_service.py:162-167, 178-183; pipeline_service.py:146-153 |
| Refetch on every search that returns such a job (answers-4: "Every search") | yes, Assumptions | yes, no throttle |
| Keep the test wrapping (answers-5) | n/a (process) | kept |
| Resume round 4 (feedback-1) | n/a (process) | n/a |
| Branch dev; don't commit (brief) | n/a (process) | nothing committed (HEAD 2259741) |

## Builder claims
| Claim in a build file | True? (path:line) |
|---|---|
| build-api: an empty refetch falls back to the stored job, so company, position, location and url survive and the row is not blank | True. backend/services/search_service.py:164-167, tested by tests/builder/test_internal_empty_refetch.py |
| build-api: the stored job is read once per job | True. search_service.py:163; `_reusable` is a staticmethod with no I/O |
| build-api: FM-9 description guard at pipeline_service.py:150-151 | True |
| build-api: FM-8 pipeline state is kept on refetch | True. pipeline_service.py:146-153 copies only job fields, the description and the growth value; status, stage, interviews and submitted_at are never touched |
| build-api: FM-10 is handled in `_reusable` | True. search_service.py:181-182 returns None unless `has_premium_insights` (or `force`) |
| build-api: "the web owner must add the note to build-web.md" | Done. build-web.md has the "Out-of-workplan change" section |
| build-web: SearchPage.tsx:125-135 ignores a late `getJob` response when the selection changed or the panel was closed; no other behavior changed | True. frontend/src/pages/SearchPage.tsx:125-134 uses a functional update that is guarded by `prev.job_id === job.job_id` in both the success and the error branch |
| build-web: no new async actions; null gives an empty cell or "—" | True. JobTable.tsx:106-108, DetailsPanel.tsx:64 |
| build-web: the formatter is shared by an export from JobTable.tsx; no CSS added | True. JobTable.tsx:24-29, DetailsPanel.tsx:3; the existing `.badge` class is reused |

## Critical logic to audit
1. backend/services/search_service.py:162-167 - reads the stored job once, reuses it when it has the Premium block, otherwise refetches, and falls back to the stored job when the refetch has an empty description.
   - Check: explain why the fallback lives here and not only in `upsert_from_search`: an upsert-only fix would still return a blank row.
   - Flaw: `or job` on line 167 is dead code, because `_reusable(stored, force=True)` always returns a Job when `stored` is set. If the stored description is empty and the refetch is empty too, the row stays empty. That is harmless but worth knowing.
2. backend/domain/company_growth.py:11-26 - the line-anchored regex and the range check.
   - Check: explain three points:
     - Why it is linear: each repeated group must consume `\n`, and the digits are bounded to 5.
     - Why the first match wins: LinkedIn's block comes after the posting body. The spoofing risk that remains is accepted in design.md.
     - Out-of-range values become None rather than being clamped.
   - Flaw: `has_premium_insights` is true on the "Exclusive Job Seeker Insights" marker alone. If LinkedIn changes the number format, a Premium page is never refetched and its growth stays null with no log line. Acceptable per design.md, but silent.
3. backend/domain/entities.py:28-40 - the after-validator fills `headcount_growth_pct` from `description` when it is None, and `fast_growing` is a `@computed_field` that reads `settings` on each access.
   - Check: explain FR-5 (a threshold change applies to stored jobs without rewriting the file), and that a stale stored `fast_growing` key is ignored as extra input.
   - Looks right. Note the domain-to-config import.
4. backend/services/pipeline_service.py:146-153 - the existing-record merge copies a non-empty `description` and a non-None `headcount_growth_pct`.
   - Check: explain why status, stage, interviews and submitted_at can't change, and that `company_size` is not refreshed (out of scope).
   - Small flaw, older than this job: the string-field loop skips only `None`, so `""` from a degraded page would overwrite company and position. For searches this is now covered by the search-service fallback (point 1).
5. frontend/src/components/JobTable.tsx:24-29, 102-124 - `formatGrowth` (rounding and signs), the Growth column, and the shared comparator that keeps nulls last.
   - Check: `Math.round(-0.4)` is `-0`, and the template string turns it into "0%". Also, `loadOrder` inserts the new column at its default index rather than appending it (design.md Assumptions accepts this for FR-9).
   - Looks right.
