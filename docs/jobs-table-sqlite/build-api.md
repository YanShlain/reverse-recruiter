STATUS: READY

## What was built
- `backend/infrastructure/sqlite/store.py`: `SqliteStore` (five tables, per-operation connection, `?` params, upserts as in design).
- `backend/domain/exclusions.py`: `company_key`.
- `backend/api/routers/exclusions.py`: `POST /exclusions/companies|positions`; `GET /search/last` and last-search save in `routers/search.py`; saved-search routes, service, store and entity removed.
- `SearchService`: drops excluded ids in `start`, upserts `positions` and filters excluded companies/ids per chunk. `PipelineService`: writes `applications` on a stage change.
- README and CLAUDE.md updated.

## Where each invariant and failure mode is handled
- FM-1/FM-2/FM-4/FM-8: `store.py` `exclude_company` / `exclude_position` (`ON CONFLICT DO NOTHING`, `rowcount`), `company_key` in `domain/exclusions.py`, `?` params throughout.
- FM-3: `upsert_positions` (`ON CONFLICT DO UPDATE`); ids deduped in `SearchService.start`.
- FM-5/FM-6/FM-7/FM-23: `pipeline_service.py` `_record`, called only from `mark_in_progress` (when stage newly set) and `update` (when `progress_stage` given); no foreign keys.
- FM-9: `models.py` `ExcludeCompanyRequest` / `ExcludePositionRequest`.
- FM-10/FM-11/FM-12: `search_service.py` `start` (ids) and `iter_chunks` (exclusion sets read per chunk after fetching).
- FM-13: `with conn` commits before return; file `DATA_DIR/reverse_recruiter.db`.
- FM-14: `exclusions.py` maps `sqlite3.OperationalError` to 503 `storage_unavailable`; `BUSY_TIMEOUT_S` read at connect time.
- FM-15: `search.py` `last_search` returns null on `ValidationError`; `get_last_search` returns None on bad JSON.
- FM-18: saved-search routes deleted (404).
- CHECK constraint on `applications.status` (invariant 40), `last_search.id = 1`.

## Decisions and trade-offs
- Synchronous sqlite3 inside async methods, as the design says.
- `save_last_search` failing with a locked DB would surface as 500 (design only maps the exclusion endpoints to 503).
- `_stream`'s unused `profile` parameter was left in place (surgical change).

## Local check results
- `uv run pytest -q` in the worktree: 302 passed.

## Slow tests
None.
