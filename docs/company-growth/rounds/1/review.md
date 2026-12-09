VERDICT: CHANGES

Round 1 review of company-growth (fullstack, existing repo, JSON storage). The code is small, correct and well tested. Two things block it. (a) A docs requirement (FR-11) is only half done: CLAUDE.md still has the sentence the user asked to remove. (b) The tests task reformatted an existing test file far beyond the one edit it was allowed to make, which is unrelated churn in an existing repo.

## Checklist

1. **Contract**: OK. `JobRow` gains `headcount_growth_pct: float | None` and `fast_growing: bool` (backend/api/models.py:31-32), mapped in `_to_row` (backend/api/routers/search.py:34-35). Pipeline endpoints get both keys through the computed field in `model_dump`. No new endpoint, status code or error format. The NDJSON rows carry the same fields (tests/integration/test_api_search.py `test_example_ndjson_rows_carry_growth`).
2. **Hot path**: OK. For each job, a search already did one `get_by_job_id` (reads and parses the whole pipeline_jobs.json; this was there before), one optional `get_job_details`, and one `upsert_from_search` read+write. The job adds two things. First, one extra regex scan in `has_premium_insights` plus one inside entity validation; both are linear and in the microsecond range per job. Second, one refetch for each stored job without the block. That refetch is FR-12, approved in answers-3.md and answers-4.md ("Every search"). No other I/O or network call, and CHUNK_SIZE did not change. This matches NFR-1 and the SLA.
3. **Invariants under concurrency**: OK for this job. `fast_growing` is a `@computed_field` and is never stored as input (backend/domain/entities.py:37-40). The range check sits in the only place that produces a value (backend/domain/company_growth.py:25-26). The JSON store is allowed (requirements #3). One existing issue, not introduced here: `JsonJobStore.upsert_pipeline` takes the lock separately for the read and for the write (backend/infrastructure/json/job_store.py:46-49). A PATCH made while an NDJSON search is running can therefore be lost. The job adds no new writer, and design.md Data Model records this.
4. **Trust boundaries**: OK. The page text only reaches a regex anchored to line starts, with bounded `\d{1,5}`, a range of -100..10000, and the sign normalized. No request model can set either field (`test_api_request_body_cannot_set_growth`). React renders plain text, and no `dangerouslySetInnerHTML` was added. I checked the hostile-input regex by hand: `^` in MULTILINE fails fast on any position that is not a line start, and each `[ \t\r]*` is delimited by `\n`, so the regex is linear.
5. **Protocol semantics**: OK. Status codes, the `/api/v1` prefix, health endpoints and caching headers are unchanged (NFR-5). A parse problem cannot change a status, because the parser never raises.
6. **UI states**: n/a. There is no new async action. The table cell is empty for null and the details panel shows "—" (frontend/src/components/DetailsPanel.tsx:63-73). checks.md lists no screenshots. The Playwright specs cover rendering, sort, details, saved order and reset.
7. **No test gaming**: OK. There are no hard-coded outputs and no branching on test ids. The mock data contract is spelled out in design.md Constraints. Every failure mode is covered by a locked test, so nothing needs `tests/builder/`. Nothing is skipped beyond plan.md `## Skipped`.
8. **Failure modes covered**: OK. FM-1..FM-10, FM-12 and FM-14 have pytest `test_risk_fm*`; FM-11 and FM-13 are Playwright tests named with their ids. I read each one against its Trigger, and each would fail without its protection. For example, FM-9 fails if the `if job_data.get("description")` guard is removed. FM-8 fails if pipeline_service.py:150-153 is removed: the description would not be persisted and the second search would refetch. FM-10 fails if `_cached_details` keeps the old `not stored.description` check. No DISPUTE.
9. **Simplicity (karpathy)**: CHANGES. The production code is minimal and stays inside the workplan's files. The problem is the tests task: it reformatted about 60 lines of existing, unrelated tests in tests/unit/test_search_speed_and_errors.py (line wrapping in `FakeMcpServer.handler`, `_gateway`, `test_redirect_loop_means_session_expired`, `test_search_detects_bot_check_page`, `test_search_surfaces_page_errors`, `test_client_sends_no_auth_header_without_token`, `test_multi_word_and_parenthesised_skills_match_whole_words`, the `_PROFILE` dict). The workplan says "edit one test only, scenario 22 ... No other existing test changes", and the repo has no Python formatter. I checked that the factory baseline hash in factory/jobs/company-growth/baseline.json equals HEAD (CRLF), so this churn came from this job.
10. **Readability for an interview**: Good. Names are clear, the parser has short comments on the linear regex and on why out-of-range values are not clamped, and the refetch condition has a one-line comment. checks.md lists no test over the time budget. See Nits.

### Required changes
- **CLAUDE.md:32** (FR-11; workplan api step 8 says to update the "Company size paragraph"): delete the stale sentence "LinkedIn's 2-year headcount trend is Premium-only on the company Insights tab, which the MCP server does not read." A new "Company growth" paragraph was added below it, so the file now contradicts itself. Owner: api.
- **tests/unit/test_search_speed_and_errors.py**: revert every hunk except the scenario 22 edit to `test_search_reuses_stored_job_details` and its `_STORED_WITH_INSIGHTS` constant. That means restoring the original one-line forms of `_PROFILE["sections"]["experience"]`, `FakeMcpServer.handler`, `_gateway`, and the four reformatted tests plus the skills test. Owner: tests (it is a locked file, so the test writer has to make the fix).

## Independent check
| What the brief or an answer asks | In requirements.md? | Met by the code? (path:line) |
|---|---|---|
| Growth % signal like LinkedIn "Fast growing" (brief) | yes, FR-1/FR-4 | yes, backend/domain/company_growth.py:19-26, entities.py:33-40 |
| SyncGTM gateway, env vars, company_growth.json 30-day cache (brief) | dropped on purpose; answers-1.md "Yes, use LinkedIn" | correctly not built |
| Parse company-wide 2-year growth from the LinkedIn job text; threshold 30 (answers-1) | yes, FR-1, FR-5 | yes, company_growth.py:11-16, config.py:17-18 |
| Ignore Engineering/function growth and free-text % (answers-1) | yes, FR-1 | yes, regex requires the literal `Company-wide` line right after the `%` line; tests FM-1/FM-2 |
| Negative growth with "-" or "−" (answers-1, "unverified") | yes, FR-3 | yes, company_growth.py:13,24 |
| Non-Premium upsell gives null (answers-1) | yes, FR-2 | yes, mock 1003 (gateway.py:383-386); FM-3 test |
| `headcount_growth_pct` + `fast_growing` on Job/PipelineJob/JobRow (brief) | yes, FR-4/FR-6 | yes, entities.py:26,37-40; models.py:31-32; search.py:34-35 |
| `FAST_GROWING_THRESHOLD_PCT` in config, flagged as a guess (brief, answers-1) | yes, FR-5 | yes, config.py:17-18; README.md:138 |
| Mock with at least one fast-growing job (brief) | yes, FR-7 | yes, gateway.py:388-397 (1001 at 88, 1005 at 30) |
| Sortable "Growth" column "+18%" with a "Fast growing" tag; works with drag-reorder and saved order (brief) | yes, FR-8/FR-9 | yes, JobTable.tsx:102-124; `loadOrder` unchanged at JobTable.tsx:155-168 |
| Same info in DetailsPanel (brief) | yes, FR-10 | yes, DetailsPanel.tsx:63-73 |
| Unit tests, integration test in tests/integration/test_api_search.py, Playwright check (brief) | yes, NFR-7 | yes, tests/unit/test_company_growth.py, test_growth_refetch.py, tests/integration/test_api_search.py, frontend/e2e/growth-column.test.ts |
| Don't weaken existing tests (brief) | yes, NFR-7 | not weakened, but reformatted beyond the allowed edit (finding 9) |
| README env vars + CLAUDE.md (where things live, Company size section) (brief, answers-1) | yes, FR-11 | partly: README.md:138-140 and the CLAUDE.md table row are done; the CLAUDE.md:32 stale sentence remains (finding) |
| Storage/stack/local/perf defaults (answers-2, "accept all four") | yes, Clarifications 2-4 | yes, no new store or container |
| Refetch stored jobs without the insights block, keeping statuses (answers-3, "Approve with refetch") | yes, FR-12 | yes, search_service.py:177-179; pipeline_service.py:149-153 |
| Refetch on every search that returns such a job (answers-4, "Every search") | yes, Assumptions + design | yes, no throttle; `test_perf_second_search_refetches_only_the_non_premium_job` |
| Branch dev, don't commit (brief) | n/a (process) | nothing committed (git status shows working-tree changes only) |

## Builder claims
| Claim in a build file | True? (path:line) |
|---|---|
| FM-1, 2, 4, 5, 6 handled by `_GROWTH_RE` and the range check (build-api) | true: backend/domain/company_growth.py:11-16, 21-26 |
| FM-7, FM-14: threshold read at access time (build-api) | true: entities.py:37-40 reads `settings.fast_growing_threshold_pct` on every access; a stored `fast_growing` key is ignored as extra input |
| FM-8, FM-9: copy only a non-empty description and non-null growth; status untouched (build-api) | true: pipeline_service.py:149-153; status, stage, interviews and submitted_at are not in the copied set |
| FM-10 in `_cached_details` (build-api) | true: search_service.py:177-179 |
| FM-12: description already includes the insights block (build-api) | true: `test_risk_fm12_block_reaches_description_via_gateway_parser` passes through `_job_from_raw` |
| "README and CLAUDE.md updated" (build-api) | partly false: CLAUDE.md:32 still says the MCP server does not read the headcount trend |
| Regex is linear (build-api) | true: every repeat is delimited by `\n` or bounded; `^` is MULTILINE |
| Nulls last via the existing `compareValues`; `loadOrder` unchanged (build-web) | true: JobTable.tsx:170-178, 155-168 |
| No CSS added; the existing `.badge` is reused (build-web) | true: no style file in the diff |

## Critical logic to audit
1. backend/services/search_service.py:177-179 - `_cached_details` reuses a stored job only when `has_premium_insights(description)` is true - be ready to explain the marker-OR-block rule. Flaw (small, by design): a page that has the "Exclusive Job Seeker Insights" marker but a changed growth layout is treated as Premium. It is never refetched and its growth stays null for good. Also, `has_premium_insights` runs the regex again even though `stored.headcount_growth_pct` was already derived when the record loaded.
2. backend/services/pipeline_service.py:149-153 - the existing-record branch now overwrites `description` and `headcount_growth_pct` - check that an empty refetch (FM-9) leaves both alone and that status/interviews are never copied. Looks right. Note that pydantic does not re-run the after-validator on assignment, so growth has to be copied explicitly (it is). Note also that this read-modify-write uses the store's split lock (job_store.py:46-49), so a concurrent PATCH during a streaming search can still be lost. That bug existed before this job.
3. backend/domain/company_growth.py:11-26 - the anchored regex and the range check - check that `^[ \t]*` plus MULTILINE stops "63% employee..." (the text after the `%` must be only `[ \t\r]*\n`), that `−` is normalized before `float`, and that "123456%" fails because `\d{1,5}` must be followed by `%`. Looks right. Accepted residual risk: the first match wins, so an employer who pastes the exact three-line structure into the body would be read (design Security).
4. backend/domain/entities.py:29-40 - growth is filled only when `headcount_growth_pct is None`, and `fast_growing` is a computed field read from global settings - check that a stored stale `fast_growing` is ignored (FM-7) and that the domain layer importing `backend.config` is the accepted trade-off (design Assumptions). Looks right.
5. frontend/src/components/JobTable.tsx:24-29, 102-124 - `formatGrowth` and the Growth column - check that `Math.round(-0.4)` gives `-0` and that the template prints "0%" (it does), and that `sortValue` returns null for missing values so they sort last. Looks right.

## Nits
- backend/domain/entities.py:29: the validator is still named `_fill_company_size` but now also fills growth. Renaming it is optional and would be churn.
- backend/infrastructure/linkedin_mcp/gateway.py:368-372: the mock blocks say "about the company" rather than a company name, as in design.md's `Exclusive Job Seeker Insights about <company>`. This is harmless.
- frontend/src/components/DetailsPanel.tsx:3 imports `formatGrowth` from a component module. The workplan asked for this, but Vite's React Fast Refresh prefers component files that export only components. A tiny `utils/format.ts` would avoid it.
- CLAUDE.md now has a "Job: company-growth (in progress)" section; flip it to "done" when the job lands, as was done for search-filters.
