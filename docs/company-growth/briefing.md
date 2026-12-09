# Briefing: Company headcount growth (Fast growing)

## Architecture
- No new service, store or network dependency. SyncGTM was dropped because it only supports OAuth. Growth comes from the LinkedIn Premium "Exclusive Job Seeker Insights" block, which mcp-server-linkedin already returns in the job text.
- A pure parser, `backend/domain/company_growth.py`, reads one value: the `N%` / `Company-wide` / `2 year growth` lines. It returns -100..10000 or null.
- `Job`/`PipelineJob` derive `headcount_growth_pct` from `description`, the same way they derive company size. `fast_growing` is a computed field compared against `FAST_GROWING_THRESHOLD_PCT` (default 30, our guess) each time it is read.
- The value flows unchanged through search (JSON and NDJSON), `pipeline_jobs.json` and every pipeline endpoint.
- `SearchService._cached_details` refetches a stored job whose text has no Premium block. `upsert_from_search` then saves the new description and keeps status, stage and interviews.
- UI: a sortable "Growth" column (`+88%`, a "Fast growing" text tag, nulls last) that works with the saved drag order. The details panel shows the same value.

## Three riskiest failure modes
1. **Reading the wrong percentage** (FM-1, FM-2, FM-6). The block also holds a function-level "2 year growth" (Engineering) and free text such as "63% employee percentage difference", and negatives may use U+2212. Handled by a line-anchored regex that requires the literal `Company-wide` line, accepts both minus signs and has a range check. Unit tests use live-shaped text.
2. **The refetch does not stick** (FM-8, FM-9). The existing merge did not copy `description`. Without a fix, growth would show in the search row but vanish from the pipeline, and the job would be refetched on every search. A broken fetch (an empty Job) could also wipe stored text. Handled by copying `description` only when it is non-empty, and `headcount_growth_pct` only when it is not null. Pipeline state is never in the copied set.
3. **A stale `fast_growing` flag or old records** (FM-7, FM-14). Stored JSON carries old flags, or no keys at all. Handled by making `fast_growing` a computed field: it is ignored on load and recomputed against the current threshold. The growth value is re-derived from the description when it is missing.

## Scrutinize in the generated code
- The regex: line anchoring, no `\s*\n\s*` backtracking, bounded digits, U+2212. The hostile-input perf test must stay under 0.1 s.
- `_cached_details` and `upsert_from_search`: exactly which fields are copied. Status, stage, interviews and `submitted_at` must never be overwritten.
- Whether the Premium block really ends up in `description` (the "About the job" split). FM-12 checks this with a realistic section. Confirm it on one live Premium page.
- The one existing test that changed (`test_search_reuses_stored_job_details`): its stored text now has the block, and its assertions keep their meaning.
- `JobTable.tsx`: nulls last in both directions, the old saved column order still shows Growth, and the tag is text (not color only).
