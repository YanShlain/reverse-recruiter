STATUS: READY

## What was built
`status_changed_at` (ISO string or null) on `Job`, `PipelineJob` and `JobRow`; `latest_status_dates()` on the SQLite store and both repository protocols; pipeline and search services set the date from it.

## Where each invariant and failure mode is handled
- FM-1/FM-3: backend/infrastructure/sqlite/store.py `latest_status_dates` (same window and ordering as `latest_stages`, so date and stage come from the same row).
- FM-2: backend/services/pipeline_service.py `_with_stage` assigns the date unconditionally (JSON-only stage gives null).
- Search rows: backend/services/search_service.py (beside the stage override), backend/api/routers/search.py `_to_row`.

## Decisions and trade-offs
`latest_stages()` untouched; one extra query per call, same cost as the existing one.

## Local check results
`uv run pytest -q`: 344 passed.
