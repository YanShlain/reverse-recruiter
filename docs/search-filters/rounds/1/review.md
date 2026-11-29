VERDICT: CHANGES

1. **Contract**: OK. `SearchFilters`/`SearchRequest` match the Constraints table; 422 for bad values, 422 `invalid_filters` for bad stored filters, `{"detail":{"error","message"}}` kept. `date_posted` buckets match the design.
2. **Hot path**: OK. Per search: ensure_session, profile (cached), one `search_jobs`, up to 25 detail calls (cached) with one pipeline upsert each, one snapshot write. Filtering and sorting are in-memory and cheap. Each upsert and the snapshot rewrite the JSON file, as before the change.
3. **Invariants under concurrency**: OK. Validation is stateless. Hidden jobs are upserted before the filter step. There are no new writers and the existing store locking is untouched. Json storage is the existing repo choice.
4. **Trust boundaries**: OK. Pydantic validates every field server-side, `work_type` is a Literal list, and bad saved filters are re-validated at run time. Gateway args come from the validated model on the saved path. On the direct path they are `SearchRequest.model_dump` minus the post-filter keys, so this is a denylist, not the allowlist design.md describes. It is safe only because `SearchRequest` is typed.
5. **Protocol semantics**: OK. 422 / 401 / 503 mapping is correct. `POST /search/` does not map `invalid_filters`, but it cannot occur there.
6. **UI states**: PROBLEM.
   - `request()` in `frontend/src/api/client.ts:10-11` reads `err.message || err.detail?.message`. A FastAPI 422 has `detail` as a list, so the user sees only "Request failed" with no reason. The new inputs (age 0 or 400, score 101, pages 9) can now trigger this.
   - `saveMutation` (`SearchPage.tsx:77`) has no error or success state. A rejected save (422) fails silently.
   - Input is kept and loading is handled for search.
7. **No test gaming**: OK. The mock gateway data was varied so filters are observable, but there are no branches on test input.
8. **Failure modes covered**: OK. FM-1 to FM-12 are handled in the code (parse_age_days, matches_work_type, null/omitted semantics, `match_score or 0`). The gate passed 153 tests plus Playwright. FM-11 (disabled button, "Searching…") is implemented.
9. **Simplicity (karpathy)**: Mostly OK. The diff is small and stays within the workplan files. `frontend/.npmrc` (`legacy-peer-deps`) and `frontend/.gitignore` are extras, justified in build-web.md because `npm ci` was broken. `CLAUDE.md` was updated, which is appropriate. The untracked `scripts/*`, `tests/unit/test_mcp_profile_parser.py` and `.idea/pyProjectModel.xml` are not part of this job and should not be committed with it.
10. **Readability**: OK. Short docstrings, a clear sort key, and comments at the invariants.

## Required changes
- `frontend/src/api/client.ts` `request()`: when `err.detail` is an array, build a readable message, for example `err.detail.map(d => `${d.loc.slice(1).join(".")}: ${d.msg}`).join("; ")`. Do this before the `"Request failed"` fallback.
- `SearchPage.tsx`: show `saveMutation.error` in the existing `.error` banner. Ideally also show a short "Saved" confirmation.

## Nits
- Saved-search run drops the pass-through keys (`job_type` and so on) because it re-dumps `SearchFilters`. This is harmless, since the UI never sets them.
- `_STATUS.get(e.code, 503)` sends `not_found` to 503, kept as existing behavior. design.md asked for 404 on a missing id, and the existing test only pins the current behavior.
- `parse_age_days` also reads "30+ days ago" as 30. Fine.

## Critical logic to audit
1. backend/services/search_service.py:76-105 - `run_search` splits post-filter keys from gateway args, upserts every scored job, then filters and sorts only the response - check that the upsert happens before the filter (invariant 19/22) and that `date_posted` is derived only from the validated `max_days_old` - looks right, but the gateway args are a denylist, not an allowlist.
2. backend/domain/search_filters.py:11-31 - single validation model (ranges, Literal work types, dedupe, null => []) shared by the API and saved searches - check the omitted vs null semantics (omitted gets the default, null means no restriction, but `max_pages` is not nullable) - looks right. `work_type` null becoming `[]` is intended.
3. backend/services/search_service.py:15-48 - `parse_age_days`, `date_bucket`, `matches_work_type` - check the "1 month = 30", "just now = 0" and "Hybrid, Remote" cases, and that unparsable text means keep and sort last - looks right. The `\d{1,4}` bound keeps the regex safe.
4. backend/services/search_service.py:119-130 - `run_saved` re-validates stored filters and maps failures to `invalid_filters`, which the router turns into 422 - check that old entries get defaults (FM-3) and that a hand-edited `max_pages: 99` never reaches the gateway - looks right.
5. frontend/src/api/client.ts:9-12 and frontend/src/pages/SearchPage.tsx:77 - the error path for 422 and for the failed save - flaw: the 422 detail list renders as "Request failed", and save errors are swallowed.
