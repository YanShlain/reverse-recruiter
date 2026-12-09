## Solution: Company headcount growth ("Fast growing")

**Approach:** The LinkedIn MCP server already returns the Premium "Exclusive Job Seeker Insights" block inside the job text, so no new service is needed (SyncGTM from the brief was dropped, `requirements.md` Clarification #1). A line-anchored regex reads the company-wide "2 year growth" percent (`backend/domain/company_growth.py:11-26`). `Job` and `PipelineJob` get `headcount_growth_pct`, filled from `description`, and a computed `fast_growing` flag (`backend/domain/entities.py:26-40`). The API rows carry both fields, and the UI has a sortable Growth column plus a details-panel line. Stored jobs with no insights block are refetched when a search returns them, and their pipeline state is kept.

**Verification:** Round 6 gate PASS (`rounds/6/checks.md`): `uv run pytest` 235 passed in 9.65s, `npm ci`, `npm run build`, Playwright install and `npm test` passed (reused from the 18:10 run, source unchanged), smoke boot passed. 54 Python acceptance tests were locked and confirmed red before the build. Risk tests FM-1..FM-10, FM-12, FM-14 are pytest; FM-11 and FM-13 are Playwright in mock mode (`frontend/e2e/growth-column.test.ts`, 6 tests). Perf budgets (parse 1000 texts < 1.0 s, validate 1000 records < 1.0 s, hostile input < 0.1 s each) are test-enforced and the gate passed them; exact timings are not recorded in checks.md. Review: PASS in round 6 after 6 rounds (gate failed once in round 2, review requested changes in rounds 1, 3, 5). Package: not run.

## Design decisions

| Decision | Chosen (`path:line`) | Alternatives | Trade-off | When it breaks |
|---|---|---|---|---|
| Data source | Parse the Premium block from the job text already fetched (`backend/domain/company_growth.py:11-16`) | SyncGTM paid MCP (dropped: OAuth only, our client cannot sign in); LinkedIn company page scrape | No new network call, no secret, no cost. Needs a Premium account. | Empty for non-Premium accounts. If LinkedIn changes the three-line layout, growth turns null silently. |
| Parser | One MULTILINE regex: `<N>%`, then `Company-wide`, then `2 year growth` (`company_growth.py:11-16`); first match wins | Take any "N%" near "growth"; an HTML/structured parser | Reads only the company-wide figure. Ignores `Engineering ... 2 year growth` and `63% employee percentage difference` (FM-1, FM-2). | An employer pasting the exact three-line structure into a posting that has no real block would be read (accepted in `design.md` Security). |
| Linear regex, bounded number | `\d{1,5}`, every repeat consumes `\n` (`company_growth.py:12-14`) | Lenient regex with `\s*` | Safe on 200,000-char hostile text (FM-5, each < 0.1 s). | Does not break at this load. |
| Range check | Out of -100..10000 returns None, never clamped (`company_growth.py:25-26`) | Clamp | A bad number is shown as empty, not as a wrong number. | A real growth over 10000% would be hidden. |
| Minus sign | `-`, `+` and U+2212 accepted, U+2212 normalized (`company_growth.py:12, 24`) | ASCII only | Avoids reading "−12%" as +12 (FM-6). | A different Unicode dash would give None. |
| Threshold | `fast_growing_threshold_pct = 30.0`, env `FAST_GROWING_THRESHOLD_PCT` (`backend/config.py:17-18`), `>=` (`company_growth.py:33-34`) | 15 (the brief, which is a one-year figure) | 30 is a guess: 1.15^2 ~ 1.32 over 2 years. | If LinkedIn's own badge uses another rule, tags will differ from LinkedIn's. |
| `fast_growing` is a computed field | `@computed_field` reading `settings` on each access (`entities.py:37-40`) | Store the flag in the JSON | A threshold change applies to stored jobs with no file rewrite (FM-14); a stale stored `fast_growing` key is ignored. | Domain imports config (`entities.py:6`), the one layering exception. |
| Storage | Same `pipeline_jobs.json`, two optional keys, old records still load (FM-7) | New `company_growth.json` with a 30-day TTL (brief) | No new store. Growth lives with the job. | Existing limit: the store locks read and write separately (`design.md` Data Model). Fine for one user, one search at a time. |
| Stored job refetch (FR-12) | `_reusable` returns None unless `has_premium_insights` (`backend/services/search_service.py:178-184`); an empty refetch falls back to the stored job (`search_service.py:164-167`) | Delete `pipeline_jobs.json`; a "fetched at" timestamp | Keeps the ~221 stored statuses and interviews. Lazy: only jobs a search returns. | Each stored job without the block costs one extra detail fetch (3-8 s, one MCP call at a time) on every search. A non-Premium account pays this every search. |
| Merge keeps state | `upsert_from_search` copies only job fields, plus non-empty `description` and non-None growth (`backend/services/pipeline_service.py:146-153`) | Replace the record | Status, stage, interviews and `submitted_at` cannot change on refetch (FM-8, FM-9). | `company_size` of stored records is not refreshed (out of scope). The string loop skips only `None`, so `""` could overwrite company, position and url; the fallback at `search_service.py:164-167` covers the search path. |
| Status codes, validation | No new endpoint or error format. `JobRow` gets two fields (`backend/api/models.py:31-32`, `backend/api/routers/search.py:34-35`). No request model accepts them. | Add a growth filter | Small contract change. | n/a |
| Frontend sort | One `sortValue` per column, nulls last in both directions (`frontend/src/components/JobTable.tsx:123`) | Treat null as 0 | Empty cells stay at the bottom (FM-11). | n/a |

## What fails first at scale

Agreed load (`requirements.md`, `design.md` Scaling): single user, one search at a time, up to 5 pages (~125 jobs), ~221 stored jobs.

1. **LinkedIn MCP server (one tool call at a time, one shared browser).** A job page takes about 3-8 s (`design.md` Performance SLA). With FR-12, a search that returns N stored jobs without the block does N extra fetches: 125 jobs is roughly 6 to 17 minutes (125 x 3-8 s). Once a job is stored with the block it is never refetched. Fix: store a "fetched with Premium at" timestamp and skip refetch for a period (not built, out of scope), or batch refetch as a background job.
2. **`pipeline_jobs.json` read and write per job.** `iter_chunks` does one whole-file `get_by_job_id` read and one `upsert_from_search` atomic write per job (`search_service.py:163, 169`). This was already so before this job. At ~221 records it is cheap, but cost grows with the file, and two writers would race on the separate read and write locks. Fix: batch the upserts per chunk of 5, or move to SQLite.
3. **CPU parse on load.** Two regex scans per record on every load (company size and growth). The design SLA is 1000 records under 1.0 s, and the pipeline holds ~221. This only matters if the file grows by orders of magnitude. Fix: persist the parsed values (they already persist for growth once the record is saved) and skip re-parsing when set.

## Frontend review

- **Loading and errors:** this job adds no new async action (`rounds/6/review.md` item 6). The Growth column reuses the existing results table and search streaming, so loading and error handling are the existing ones.
- **Null handling:** null growth shows an empty cell (`frontend/src/components/JobTable.tsx:106-108`) and "—" in the details panel (`frontend/src/components/DetailsPanel.tsx:64`). The tag has a text label, not color only (`JobTable.tsx:115`, `DetailsPanel.tsx:68`).
- **Formatting:** `formatGrowth` rounds and signs (`JobTable.tsx:25-29`) and is shared with the panel through an export. `Math.round(-0.4)` is `-0`; the template string prints "0%".
- **Column order:** the existing `loadOrder` is unchanged. An old saved order without the new column still shows it, inserted at its default index rather than appended (a deliberate variance from FR-9 wording, `design.md` Assumptions).
- **Out-of-workplan change:** `frontend/src/pages/SearchPage.tsx:125-134` now ignores a late `getJob` response when the selection changed or the panel closed. It is 3 lines, needed so the Flow 3 test is reliable, and recorded in `build-web.md`.
- **What I would simplify:** nothing large; the diff is small. The empty-refetch guard and `_reusable(force=True)` (`search_service.py:167`) are the least plain part: the `or job` there is dead code.

## Risks covered by tests

| FM | Failure mode | Test | Enforced in code |
|---|---|---|---|
| FM-1 | Free-text "63%" read as growth | `tests/unit/test_company_growth.py::test_risk_fm1_free_text_percent_ignored` | `backend/domain/company_growth.py:11-16` (needs `Company-wide` then `2 year growth` lines) |
| FM-2 | Function growth (Engineering) read as company growth | `test_company_growth.py::test_risk_fm2_function_growth_ignored` | `company_growth.py:13` (literal `Company-wide`) |
| FM-3 | Non-Premium page breaks search or shows a fake value | `tests/integration/test_api_search.py::test_risk_fm3_non_premium_row_is_null` | `company_growth.py:22-23` (None when no match) |
| FM-4 | Out-of-range or malformed number accepted | `test_company_growth.py::test_risk_fm4_out_of_range_or_malformed_is_none` | `company_growth.py:12, 25-26` |
| FM-5 | Regex backtracking on hostile text | `test_company_growth.py::test_risk_fm5_hostile_input_is_fast` | `company_growth.py:12-14` (linear, `\d{1,5}`) |
| FM-6 | Negative parsed as positive | `test_company_growth.py::test_risk_fm6_negative_and_unicode_minus`; `test_api_search.py::test_risk_fm6_mock_1004_negative_not_fast` | `company_growth.py:12, 24` |
| FM-7 | Old or stale stored records break loading or keep a wrong flag | `test_api_search.py::test_risk_fm7_old_and_stale_records_load` | `backend/domain/entities.py:33-34, 37-40` |
| FM-8 | Refetched description not persisted | `test_api_search.py::test_risk_fm8_refetch_persists_growth_and_stops` | `backend/services/pipeline_service.py:149-153` |
| FM-9 | Empty refetch wipes stored data or pipeline state | `tests/unit/test_growth_refetch.py::test_risk_fm9_empty_refetch_keeps_description_and_state`; `tests/builder/test_internal_empty_refetch.py` | `pipeline_service.py:150-151`; `backend/services/search_service.py:164-167` |
| FM-10 | Refetch skipped or overdone | `test_growth_refetch.py::test_risk_fm10_refetch_only_jobs_without_block` | `search_service.py:178-184` |
| FM-11 | Nulls sort first in one direction | e2e `Flow 2 / FM-11` in `frontend/e2e/growth-column.test.ts:95` | `frontend/src/components/JobTable.tsx:123` plus the shared comparator |
| FM-12 | Insights block cut out of `description` | `test_company_growth.py::test_risk_fm12_block_reaches_description_via_gateway_parser` | gateway `_job_from_raw` keeps the block in `description` (`backend/infrastructure/linkedin_mcp/gateway.py`) |
| FM-13 | Old saved column order hides Growth | e2e `FM-13` in `growth-column.test.ts:138` | `JobTable.tsx` `loadOrder` (unchanged) |
| FM-14 | Threshold change not applied to stored jobs | `test_api_search.py::test_risk_fm14_threshold_applies_to_stored_jobs` | `entities.py:37-40`, `backend/config.py:18` |

## How to present it

- **Questions that mattered:** SyncGTM or LinkedIn text? (LinkedIn: SyncGTM needs OAuth our client cannot do, and the text already holds the number.) Which figure is "growth"? (company-wide 2-year, not function growth.) What about stored jobs without the block? (approved refetch, keep statuses.) Is 30% right? (a guess, open question.)
- **Approach and key insight:** the data was already in the response we fetch. So the job is a safe parser, a derived field and a UI column, with no new service. Computing `fast_growing` at read time makes the threshold a setting that applies to old data.
- **Walk-through example:** mock job 1001 has the block `88%` / `Company-wide` / `2 year growth` after a "63% employee percentage difference" paragraph and a `69%` / `Engineering` entry. The regex returns 88.0. `fast_growing` is true at threshold 30. The row shows `+88%` with the "Fast growing" tag. Job 1003 has only upsell text, so growth is null and the cell is empty. Job 1005 at exactly 30 is fast growing (`>=`).
- **Edge cases to call out:** U+2212 minus, `0%` is not null, range limits, non-Premium accounts, empty refetch, saved column order from before the change, threshold change without rewriting the file.

## Likely follow-up questions

1. **Why not store `fast_growing`?** A stored flag goes stale when the threshold changes. A computed field costs one comparison and needs no migration.
2. **How do you avoid reading the wrong percent?** The regex needs `<N>%`, `Company-wide`, `2 year growth` on consecutive non-blank lines. Function growth and the free-text paragraph do not match (FM-1, FM-2).
3. **What if LinkedIn changes the layout?** Growth becomes null, with no error and no log. A page that still has the "Exclusive Job Seeker Insights" marker counts as Premium and is not refetched. A log line when the marker is present but no number parses would show this; it is not built.
4. **What does the refetch cost, and how would you reduce it?** One 3-8 s fetch per stored job without the block, on every search that returns it. Fix: a "fetched at" timestamp with a skip period.
5. **Why does the domain layer import config?** It is the only way to let a threshold change apply to stored jobs without rewriting files. It is the one layering exception, approved in `design.md`.
6. **Why is the threshold 30 and not 15?** The brief's 15% is a one-year figure and the page gives two years, so about 1.15^2 = 1.32. It is a guess and a setting.
