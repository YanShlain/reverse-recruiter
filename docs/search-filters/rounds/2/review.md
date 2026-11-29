VERDICT: PASS

Round 2 only changed `frontend/src/api/client.ts` and `frontend/src/pages/SearchPage.tsx`. Both round 1 required changes are done. The backend is unchanged since round 1.

1. **Contract**: OK. `SearchFilters`/`SearchRequest`, 422 for bad values and 422 `invalid_filters` for bad stored filters all match design.md. Missing saved id maps to 503, not the 404 design.md asks for. This is existing behavior pinned by a test, and was noted in round 1.
2. **Hot path**: OK. Per search: ensure_session, cached profile, one `search_jobs`, up to 25 detail calls (cached) with one upsert each, one snapshot write. Filter and sort are in memory.
3. **Invariants under concurrency**: OK. Validation is stateless, hidden jobs are upserted before the filter step, and no new writers were added. The existing store locking and atomic writes are unchanged. JSON storage is the repo's existing choice, recorded in requirements.
4. **Trust boundaries**: OK. Pydantic validates every field server-side, and stored filters are re-validated in `run_saved`. The 422 message is rendered as React text, not HTML.
5. **Protocol semantics**: OK. 401, 422 and 503 mappings are correct.
6. **UI states**: OK. The 422 `detail` list now renders as "field: msg; ...". A failed save shows an error banner, success shows "Saved", and the Save button is disabled while pending. Search shows "Searching…" and disables its button, and input is kept on errors.
7. **No test gaming**: OK. Mock data is varied, with no branching on test input.
8. **Failure modes covered**: OK. FM-1 to FM-12 are in the code, FM-11 in the UI, and the gate passed 153 tests plus Playwright.
9. **Simplicity (karpathy)**: OK. The round 2 diff is 10 lines in two files, within the workplan. `frontend/.npmrc` and `frontend/.gitignore` are justified in build-web.md. Untracked `scripts/*`, `scripts/search_result.json`, `tests/unit/test_mcp_profile_parser.py` and `.idea/pyProjectModel.xml` are unrelated to the job. Do not commit them with it.
10. **Readability**: OK. The `listMsg` line in `client.ts` is a bit dense but clear.

## Nits
- The gateway args on the direct path are built by removing the post-filter keys. That is a denylist, not the allowlist design.md describes. It is safe because `SearchRequest` is typed.
- The `saveMutation` "Saved" and error banners stay until the next save. The saved-search run handler never clears `error` before it runs, so an old error can linger.
- `checked={useLlm || settingsQuery.data?.use_llm_scoring}` can be `undefined`, which makes the checkbox uncontrolled. This is pre-existing.

## Critical logic to audit
1. backend/services/search_service.py:76-105 - `run_search` removes the post-filter keys, derives `date_posted` from `max_days_old`, upserts every scored job, then filters and sorts only the response. Check that the upsert comes before the filter (invariants 19 and 22) and that gateway args never carry unvalidated values. Flaw: looks right, apart from the denylist nit above.
2. backend/domain/search_filters.py:11-31 - the single validation model shared by the API and saved searches. Check omitted (default) against `null` (no restriction), that `max_pages` is not nullable, and that `work_type` is deduplicated and limited to two values. Looks right.
3. backend/services/search_service.py:19-48 - `parse_age_days`, `date_bucket` and `matches_work_type`. Check "1 month = 30", "just now = 0", "Hybrid, Remote", and that unparsable text is kept and sorted last. The `\d{1,4}` bound keeps the regex safe. Looks right.
4. backend/services/search_service.py:119-130 and backend/api/routers/search.py:23,88-95 - `run_saved` re-validates stored filters. Old entries get defaults (FM-3), and a hand-edited `max_pages: 99` raises `invalid_filters`, which maps to 422. Flaw: a missing saved id maps to 503, not 404 (see Contract). Otherwise looks right.
5. frontend/src/api/client.ts:10-16 and frontend/src/pages/SearchPage.tsx:98-99 - the error path for 422 and for the failed save. Check that array `detail` becomes a readable message and that the banners render as text. Looks right. `loc.slice(1)` drops "body", which is correct for FastAPI.
