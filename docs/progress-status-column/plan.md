# Plan: progress-status-column

## Deliverable and layout
Existing services only: `backend` (root, `backend/`) and `frontend` (`frontend/`). New file: `frontend/public/favicon.svg`.

## Architecture
- `backend/domain/enums.py`: add `ProgressStage.REJECTED`; remove `LifecycleState`, `LEGACY_SUBMITTED`.
- `backend/domain/entities.py`, `api/models.py`, `routers/search.py`, `routers/pipeline.py`, `services/pipeline_service.py`, `infrastructure/json/job_store.py`, `domain/repositories.py`: drop lifecycle fields and logic. Remove `POST /apply` (apply router) and `POST /pipeline/confirm`. Pipeline list = every job with a stage. Search results drop positions whose latest stage is `rejected`.
- `backend/infrastructure/sqlite/store.py`: `applications.status` CHECK gains `rejected`; existing table rebuilt (SQLite cannot alter a CHECK), rows kept. Latest stage per position = max `status_changed_at`.
- `frontend/src/components/JobTable.tsx`: Status column from `progress_stage`, "N/A" bold grey, a button opening the panel; Position cell is an `<a target=_blank rel=noreferrer>`; URL column removed.
- `frontend/src/components/DetailsPanel.tsx`: remove lifecycle dropdown, add `rejected` to Progress.
- `frontend/src/pages/SearchPage.tsx`, `PipelinePage.tsx`, `App.tsx`, `api/client.ts`: remove Apply, sub-tabs, Review queue bar and link, confirm, lifecycle types; Pipeline page is one table. `utils/applyBatch.ts` removed if nothing else uses it.
- `frontend/index.html` + `frontend/public/favicon.svg`: suitcase icon.
- Docs: CLAUDE.md and README.md endpoint and lifecycle text updated.

## Build order and tests
1. Enum + SQLite migration. Risk test: old DB (CHECK without `rejected`) opens, keeps rows, accepts `rejected`; old JSON with `lifecycle_status` loads.
2. Backend removal of lifecycle, apply, confirm; update `tests/unit/test_pipeline_service.py`, `test_submitted_migration.py`, `tests/integration/test_api_*` (apply, applied_status, pipeline, search, applications). Rejected stage hidden from search results but listed in the pipeline.
3. UI table, panel, pages; update `frontend/e2e` specs (`applied-status`, `jobs-table`, `growth-column`, any Apply/Review ones): URL column gone, Position is a link, Status click opens the panel, "N/A", filter and sort.
4. Favicon in `index.html`.
Gate: `uv run pytest`, `npm run build`, `npm test`.

## How it runs
Local: `uv run uvicorn backend.main:app --reload --port 8000` and `npm run dev` in `frontend/`.

## Out of scope
New endpoints, stage history view, Docker changes, any new filter or column, automatic stage setting.

## Skipped
- Containers: DEPLOY is local, the repo already runs locally. proposed: ask the interviewer
