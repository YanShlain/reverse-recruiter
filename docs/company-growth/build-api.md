STATUS: READY

## What was built
Round 5 fixes the round 3 review's required change 1 (api). `SearchService.iter_chunks` (backend/services/search_service.py:161-167) now reads the stored job once. When the refetch returns a job with an empty description, it falls back to the stored job. A stored company, position, location and url therefore survive the refetch, and the returned row is not blank. `_cached_details` became the static `_reusable(stored, force=False)`, so the stored record is read once and can serve as the fallback. CLAUDE.md names `_reusable` in place of `_cached_details`.

The round 3 SearchPage.tsx change belongs to the web task (required change 2). Round 3's api account said the round 2 failure was only port contention. That was incomplete: the build window also changed SearchPage.tsx. The web owner must add the note to build-web.md (I may not write it). Until then, the explanation: `frontend/src/pages/SearchPage.tsx:129-132` ignores a late `getJob` response for a job that is no longer selected, which fixes the Flow 3 race (close 1001, open 1003, a late 1001 response reopens it). No api code changed in round 6.

## Where each invariant and failure mode is handled
- FM-8 (state kept on refetch): backend/services/pipeline_service.py:149-153, unchanged.
- FM-9 (empty refetch wipes nothing): description guard at pipeline_service.py:150-151. The other fields are guarded by the fallback at search_service.py:164-167. Test: tests/builder/test_internal_empty_refetch.py.
- FM-10 (refetch only jobs without the block): search_service.py `_reusable`.
- Parser, range check and FM-1..7, 12, 14: unchanged (backend/domain/company_growth.py, entities.py).

## Decisions and trade-offs
I fixed it in the search service, not in `upsert_from_search`. Skipping empty strings in the upsert alone would still return a blank row to the client. One store read per job, as before.

## Local check results
`uv run pytest -q tests/builder tests/unit/test_growth_refetch.py tests/unit/test_search_speed_and_errors.py`: 15 passed. The Stop hook runs the full suite.
