STATUS: READY

## What was built
- `backend/domain/search_filters.py`: `SearchFilters` (ranges, null vs omitted, work_type dedupe, `extra="ignore"`).
- `backend/api/models.py`: `SearchRequest` extends it; `date_posted` removed.
- `backend/services/search_service.py`: `parse_age_days`, `date_bucket`, `matches_work_type`; post-filter + sort in `run_search`; `run_saved` validates stored filters.
- `backend/api/routers/search.py`: `save_search` validates (422); `run_saved` maps `invalid_filters` to 422 (not_found stays 503 as the existing test expects).
- `MockLinkedInGateway.get_job_details`: varied published/work_type/location/description.
- `CLAUDE.md`: search filters paragraph.

## Where each invariant and failure mode is handled
- FM-1/FM-12: `search_filters.py` constraints and `_dedupe`; router validates before the service is called.
- FM-2/FM-9: `parse_age_days` and the filter in `search_service.py` `run_search` (unknown age kept, sorted last).
- FM-3/FM-4: `SearchService.run_saved` (defaults via `SearchFilters`; `invalid_filters`), router `_STATUS`.
- FM-5/Inv 22: upsert in the scoring loop precedes the filter step.
- FM-6: Optional fields with defaults in `SearchFilters`; service treats absent/None as no restriction.
- FM-7: `(match_score or 0)` in filter and sort key.
- FM-8: `matches_work_type`.
- FM-10: unchanged `McpClientError` mapping.
- FM-14: `merge_search_snapshot` only updates the jobs passed; hidden jobs are untouched by merge, so state survives.
- Inv 23/Security: gateway args built by dropping post-filter keys from the validated model dump.

## Decisions and trade-offs
- The filtered list is passed to `merge_search_snapshot` (it merges only, never drops).
- Saved searches store the validated `SearchFilters` dump only (pass-through fields are not saved).
- Mock scores: 1001/1003 hybrid in San Francisco with all skills score >= 60; 1002 scores < 60.
- Dockerfile/compose untouched.

## Local check results
- `uv sync --extra dev`: ok. `uv run pytest -q`: 149 passed.
- Smoke boot with MOCK_MCP=true: `/api/v1/health` 200.

## Round 2
Review round 1 required changes only in the frontend (422 detail list message, save error banner). No api change made. Nits (gateway args denylist, `not_found` mapped to 503) left as existing behavior. Local check: `uv run pytest -q` -> 149 passed.
