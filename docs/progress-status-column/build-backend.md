STATUS: READY

## What was built
Backend steps 1-12 of workplan.md: `LifecycleState` and `lifecycle_status` removed, `ProgressStage.REJECTED` added, `applications` CHECK rebuilt in place (one `BEGIN IMMEDIATE` transaction), `SqliteStore.latest_stages()`, `list_with_stage`, `PipelineService` without apply/confirm, rejected positions dropped in `SearchService.iter_chunks`, `/apply` and `/pipeline/confirm` removed, PATCH maps `sqlite3.OperationalError` to 503. README and CLAUDE.md updated.

## Where each invariant and failure mode is handled
- FM-1, FM-2: `backend/infrastructure/sqlite/store.py` `SqliteStore._migrate_applications` (lock first, "already has 'rejected'" test inside the lock, rollback on error).
- FM-3: `backend/infrastructure/json/job_store.py` (no lifecycle read/rewrite; `list_with_stage`).
- FM-4, FM-5: `SqliteStore.latest_stages` (ROW_NUMBER, `status_changed_at DESC, rowid DESC`).
- FM-6: `PipelineService._with_stage` / `list_pipeline` (SQLite stage over JSON stage).
- FM-7, FM-17: `PipelineService.update` (record first, then JSON) and `backend/api/routers/pipeline.py` `update_job` (503).
- FM-8, FM-9, FM-10: `SearchService.iter_chunks` (latest_stages read per chunk, rejected dropped).
- FM-11, FM-12: `main.py` (no apply router), `routers/pipeline.py` (no confirm), `models.PipelineUpdateRequest` (enum, other keys ignored).

## Decisions and trade-offs
- `_APPLICATIONS` DDL template shared by the schema and the rebuild so the CHECK is defined once.
- Stage overlay is applied on returned jobs only (after upsert), so reads never rewrite JSON.

## Local check results
`uv run pytest -q` in the worktree: 328 passed. `grep -rn "LifecycleState\|lifecycle_status\|FINISHED_STATES\|LEGACY_SUBMITTED" backend` is empty.
