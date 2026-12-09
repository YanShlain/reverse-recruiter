WORKPLAN: Company headcount growth (Fast growing) from LinkedIn Premium insights (existing repo: api at root, web in frontend/)

## Tasks

### Task: tests
Written first, then locked. Follows `design.md` Acceptance Scenarios, Performance SLA, User Flows and Failure Modes. The mock data contract is the table in design.md "Constraints".
1. `tests/unit/test_company_growth.py` (new): `parse_company_growth`, `has_premium_insights`, `is_fast_growing` and entity derivation. Scenarios 1-3, 9-14, 16-20, 23-24. Risk tests `test_risk_fm1_free_text_percent_ignored`, `test_risk_fm2_function_growth_ignored`, `test_risk_fm4_out_of_range_or_malformed_is_none`, `test_risk_fm5_hostile_input_is_fast`, `test_risk_fm6_negative_and_unicode_minus`, `test_risk_fm12_block_reaches_description_via_gateway_parser` (uses `_job_from_raw`). Perf tests `test_perf_parse_1000_descriptions` and `test_perf_validate_1000_pipeline_jobs` (Performance SLA). Threshold tests monkeypatch `backend.config.settings.fast_growing_threshold_pct`.
2. `tests/unit/test_growth_refetch.py` (new): `SearchService` with a counting fake gateway and `InMemoryJobStore` (the helper already used by `tests/unit/test_search_speed_and_errors.py`). `test_risk_fm10_refetch_only_jobs_without_block`, `test_risk_fm9_empty_refetch_keeps_description_and_state` (status, stage, interviews kept; description not wiped), scenario 26.
3. `tests/integration/test_api_search.py` (new; the brief names this file): through the `client` fixture. Scenarios 4-6, 13, 15 (API part). `test_risk_fm3_non_premium_row_is_null`, `test_risk_fm6_mock_1004_negative_not_fast`, `test_risk_fm7_old_and_stale_records_load` (writes `pipeline_jobs.json` into `settings.data_dir` directly), `test_risk_fm8_refetch_persists_growth_and_stops` (monkeypatch `MockLinkedInGateway.get_job_details` with a counting wrapper), `test_risk_fm14_threshold_applies_to_stored_jobs`, plus an NDJSON check (scenario 5) and a network-count check (SLA: first search 5 calls, second search 1 call for 1003).
4. Update `tests/unit/test_search_speed_and_errors.py::test_search_reuses_stored_job_details` (scenario 22): the stored "old" description becomes a text containing a Premium insights block; the assertions (only "new" fetched; descriptions returned) keep their meaning with the new text. No other existing test changes.
5. `frontend/e2e/growth-column.test.ts` (new, Playwright, mock mode), style of `frontend/e2e/results-table.test.ts`: Flow 1 (header, "+88%", "Fast growing" tag, empty 1003 cell, header `title`), Flow 2 / `test_risk`-equivalent `FM-11 nulls last both directions`, Flow 3 (details panel line), Flow 4 / `FM-13 old saved column order` (array and `"not json"`), drag of Growth onto Company remembered after reload, Reset restores default. Name each Playwright test with its scenario or FM id.
6. Do not weaken or delete any existing test; `tests/conftest.py` unchanged unless a fixture is truly needed.

### Task: api
Python/FastAPI at the repo root. Design sections: Contract, Constraints, API Contract, Data Model, Invariants, Security, Failure Modes.
1. `backend/domain/company_growth.py` (new): `parse_company_growth`, `has_premium_insights`, `is_fast_growing` per Constraints; line-anchored linear regex accepting `-`, `−` (U+2212), `+`; range -100..10000 else None; never raises (FM-1, FM-2, FM-4, FM-5, FM-6).
2. `backend/config.py`: `fast_growing_threshold_pct: float = 30.0` (env `FAST_GROWING_THRESHOLD_PCT`) (FR-5).
3. `backend/domain/entities.py`: in `_CompanySizeMixin` add `headcount_growth_pct: float | None = None`, fill from `description` when None in the after-validator (independently of the size fill), and `@computed_field fast_growing` reading `settings.fast_growing_threshold_pct` at access time (FR-4, FM-7, FM-14). Update the mixin docstring.
4. `backend/services/search_service.py` `_cached_details`: return None also when not `has_premium_insights(stored.description)` (FR-12, FM-10).
5. `backend/services/pipeline_service.py` `upsert_from_search`: in the existing-record branch also copy `description` when non-empty and `headcount_growth_pct` when not None; nothing else (FM-8, FM-9).
6. `backend/api/models.py` `JobRow` and `backend/api/routers/search.py` `_to_row`: add and map `headcount_growth_pct`, `fast_growing` (FR-6). Pipeline endpoints need no change (computed field is in `model_dump`).
7. `backend/infrastructure/linkedin_mcp/gateway.py` `MockLinkedInGateway.get_job_details`: append the per-job block or upsell text from the mock data contract (FR-7). Check `_parse_job_posting_section` keeps the block in `description` (FM-12); change only if the test shows it does not.
8. Docs (FR-11): `README.md` env var table row `FAST_GROWING_THRESHOLD_PCT | 30 | ...` and one sentence on the Growth column / Premium requirement; `CLAUDE.md` "Where to find things" row for `domain/company_growth.py`, the Company size paragraph (the 2-year company-wide growth is now read from the Premium insights block of the job text; null without Premium; refetch of stored jobs without the block), and env var list.
9. No Dockerfile or compose change.

### Task: web
React/Vite in `frontend/`. Design sections: Contract, User Flows, API Contract.
1. `frontend/src/api/client.ts`: `JobRow` gains `headcount_growth_pct?: number | null; fast_growing?: boolean` (`PipelineJob` inherits).
2. `frontend/src/components/JobTable.tsx`: new `COLUMNS` entry `key: "headcount_growth_pct"`, label "Growth", placed right after `employees_on_linkedin`; render `+N%`/`0%`/`-N%` (`Math.round`) plus `<span className="badge" data-testid="fast-growing-tag">Fast growing</span>` when `fast_growing`; empty cell for null; `sortValue: r => r.headcount_growth_pct ?? null` (existing `compareValues` keeps nulls last). Header `title` exactly "Company-wide headcount growth over 2 years (LinkedIn Premium). Click to sort, drag to move" (e.g. an optional `hint` on `Column`); other headers keep their title. `loadOrder` unchanged (FM-11, FM-13).
3. `frontend/src/components/DetailsPanel.tsx`: `<p data-testid="details-growth">2-year growth: {formatted or "—"}</p>` with the same tag when `fast_growing` (Flow 3). Share the formatter by exporting it from `JobTable.tsx` (where `publishedAgeMinutes` is already exported) rather than a new module.
4. `npm run build` passes. Playwright specs are owned by the tests task; this task makes them pass.

## File ownership

| path or folder | owning task |
|---|---|
| `tests/unit/test_company_growth.py`, `tests/unit/test_growth_refetch.py` (new) | tests |
| `tests/integration/test_api_search.py` (new) | tests |
| `tests/unit/test_search_speed_and_errors.py` (edit one test only, scenario 22) | tests |
| `tests/conftest.py` (only if needed) | tests |
| `frontend/e2e/growth-column.test.ts` (new) | tests |
| `backend/domain/company_growth.py` (new), `backend/domain/entities.py` | api |
| `backend/config.py` | api |
| `backend/services/search_service.py`, `backend/services/pipeline_service.py` | api |
| `backend/api/models.py`, `backend/api/routers/search.py` | api |
| `backend/infrastructure/linkedin_mcp/gateway.py` | api |
| `README.md`, `CLAUDE.md` (sections named in api step 8) | api |
| `frontend/src/api/client.ts`, `frontend/src/components/JobTable.tsx`, `frontend/src/components/DetailsPanel.tsx`, `frontend/src/styles*` (only if the tag needs a style) | web |
| `docs/company-growth/` | spec and explainer agents |
| `frontend/package.json`, `frontend/playwright.config.ts`, Dockerfiles, `docker-compose.yml` | nobody (untouched) |

Existing untracked files (`factory/`, `scripts/search_result.json`, `.idea/`, `.claude/`) are untouched.

## Interfaces

- web to api: `JobRow.headcount_growth_pct: number | null`, `JobRow.fast_growing: boolean` in `POST /api/v1/search/` (JSON and NDJSON chunk rows) and the same keys in `GET /api/v1/pipeline/{job_id}` (design: API Contract).
- tests to api: `backend.domain.company_growth.parse_company_growth(text) -> float | None`, `has_premium_insights(text) -> bool`, `is_fast_growing(pct, threshold) -> bool`; `backend.config.settings.fast_growing_threshold_pct` (float, default 30); `Job`/`PipelineJob` attributes `headcount_growth_pct`, `fast_growing`; `backend.infrastructure.linkedin_mcp.gateway._job_from_raw(job_id, raw)`; mock data contract (design: Constraints).
- tests to web: test ids `col-headcount_growth_pct`, `fast-growing-tag`, `details-growth`, existing `results-table`, `search-button`, `min-score`, `max-days`, `work-onsite`, `work-hybrid`, `reset-columns`, `details-panel`; texts "Growth", "Fast growing", "+88%", "2-year growth: +88%", "2-year growth: —"; header title text (design: User Flows).
- Env vars: `FAST_GROWING_THRESHOLD_PCT` (optional). Ports unchanged: backend 8000, frontend 5173.

## Order

1. tests task first, then the tests are locked.
2. api and web tasks run in parallel against design.md.
3. After merge on `dev`: `uv run pytest`, then in `frontend/`: `npm run build`, `npm test`.

## Done criteria

- tests: the new files exist and collect without import errors once api is merged; every FM-1..FM-14 has a test (`test_risk_fm<n>_*` in pytest for FM-1..FM-10, FM-12, FM-14; Playwright tests titled with FM-11 and FM-13); scenario 22 edit keeps the original assertions' meaning.
- api: `uv run pytest -q` passes entirely (new `test_company_growth`, `test_growth_refetch`, `test_api_search`, all `test_risk_fm*`, `test_perf_*`, and all pre-existing tests); smoke `GET /api/v1/health` 200 in mock mode; README and CLAUDE.md updated (FR-11).
- web: `npm ci` and `npm run build` succeed; `npm test` passes (all `frontend/e2e/` specs, including the existing `results-table`, `search-filters`, `saved-search`).
- Gate (`docs/company-growth/checks.json`): api `uv sync`, `pytest`, smoke; web `npm ci`, `build`, `playwright install`, `test`.
