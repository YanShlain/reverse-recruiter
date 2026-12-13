STATUS: READY

# Tests: progress-status-column

Backend: pytest from the repo root (`uv run pytest -q`), repo fixtures in `tests/conftest.py`
(per-test `DATA_DIR` = `tmp_path`, `reset_dependencies()` around each test; `in_progress_job_id`
replaced by `staged_job_id`, which sets `progress_stage: "applied"` through PATCH).
UI: Playwright specs in `frontend/e2e/` (`npm test`, mock-mode servers from
`frontend/playwright.config.ts`). Every UI test that sets or shows a stage uses stubbed rows
(ids `st-*`, `pl-*`) and stubbed `GET|PATCH /api/v1/pipeline/<id>` and `GET /api/v1/pipeline`
(Trap 31); LinkedIn is routed to a local stub page before any link click (Trap 32).

Abbreviations: `P` = `tests/integration/test_api_pipeline.py`, `SP` =
`tests/integration/test_api_search_pipeline.py`, `S` = `tests/unit/test_sqlite_store.py`,
`SC` = `frontend/e2e/status-column.test.ts`, `PL` = `frontend/e2e/position-link.test.ts`,
`FV` = `frontend/e2e/favicon.test.ts`, `JT` = `frontend/e2e/jobs-table.test.ts`,
`GC` = `frontend/e2e/growth-column.test.ts`, `RT` = `frontend/e2e/results-table.test.ts`.

## Acceptance scenarios

| # | Scenario | Test(s) |
|---|---|---|
| 1 | PATCH rejected → 200, applications row | P `test_example_patch_rejected_records_row` |
| 2 | GET job: latest stage, no `lifecycle_status` | P `test_example_get_job_latest_stage_no_lifecycle_key`, `test_get_pipeline_job` |
| 3 | GET /pipeline = exactly the staged jobs | P `test_example_list_pipeline_only_staged_jobs`; unit `tests/unit/test_pipeline_service.py::test_list_pipeline_is_every_job_with_a_stage` |
| 4 | rejected hidden from JSON and NDJSON search, still on /pipeline | SP `test_example_rejected_hidden_from_search` |
| 5 | search row shows the stage, no `lifecycle_status` / `dimmed` | SP `test_example_search_row_shows_latest_stage`; P `test_api_ndjson_rows_have_no_lifecycle_or_dimmed`; `test_api_search_filters.py::test_api_search_response_shape_unchanged` |
| 6 | `/apply` 404, `/pipeline/confirm` 405 on a fresh dir | P `test_example_apply_and_confirm_removed_on_fresh_dir` |
| 7 | favicon link + `/favicon.svg` served | FV `scenario 7 / FM-18` |
| 8 | headers exactly 10 columns, no `col-url`, no checkbox | JT `scenario 10 / FR-1` (HEADERS), JT `progress-status-column scenario 8` |
| 9 | Status button text; `N/A` bold grey `status-na` | SC `scenario 9 / FR-4` |
| 10 | Status click (stage or N/A) opens the panel for that row | SC `scenario 10 / FM-16`; RT `details panel opens on a Status button ...`; GC `Flow 3 / scenario 8` |
| 11 | Position link: href, `_blank`, `noreferrer`; new tab, panel closed | PL `scenario 11 / FR-6`; SC `scenario 10 / FM-16` |
| 12 | no `details-status`; Progress lists the 7 stages | SC `scenario 12 / scenario 13` |
| 13 | pick rejected → one PATCH, row reads rejected, row stays | SC `scenario 12 / scenario 13` |
| 14 | no `Apply (N)`; menu = Search, Pipeline | JT `progress-status-column scenario 14` |
| 15 | Pipeline = one table, 3 stubbed rows, no tabs/queue/bulk buttons (also `?filter=in_progress`) | SC `scenario 15 / FR-12`; JT `Flow 6` |
| 16 | Pipeline: Status click opens panel; stage change refetches list | SC `scenario 16` |
| 17 | 7 stages → 200; invalid values → 422, no row | P `test_edge_every_stage_accepted_invalid_values_422`; S `test_edge_applications_check_accepts_rejected`, `test_edge_applications_status_check_rejects_lifecycle_states`; `test_api_applications.py::test_edge_every_progress_stage_is_recorded` |
| 18 | `PATCH {}` → 200, unchanged, no row | P `test_edge_patch_empty_body_changes_nothing` |
| 19 | `GET /pipeline` `[]` on a fresh dir and after a search | P `test_edge_pipeline_empty_on_fresh_dir_and_after_search` |
| 20 | Status filter values `applied, screening, N/A`; unchecking N/A | SC `scenario 20 / FR-5`; JT `Flow 3` (Status is a list filter, accessible name "Filter Status") |
| 21 | Status sort asc/desc, N/A last | SC `scenario 21` |
| 22 | URL edge values (empty, `javascript:`, `ftp:`, capital HTTPS) | PL `scenario 22 / FM-13` |
| 23 | Tab reaches link and Status button; Enter opens panel | SC `scenario 23 / NFR-4` |
| 24 | re-set earlier stage is latest everywhere | P `test_risk_fm4_reset_stage_is_latest`; S `test_edge_latest_stages_reset_earlier_stage_is_latest` |
| 25 | equal timestamps → last inserted wins | S `test_risk_fm5_equal_timestamps_latest_is_last_inserted` |
| 26 | legacy JSON-only stage listed | P `test_risk_fm6_legacy_and_stale_json_stage` |
| 27 | stale JSON stage → applications wins | P `test_risk_fm6_legacy_and_stale_json_stage` |
| 28 | rejected then screening → back in search | SP `test_risk_fm10_unrejected_job_returns` |
| 29 | "— not set —" first option; first choice sends PATCH | SC `FM-15` |
| 30 | old saved column order with `url` / `lifecycle_status` | GC `FM-13 / FM-19 / FM-14` |
| 31 | Playwright isolation | every stage-related UI test stubs rows and pipeline calls (SC, PL, JT, FV) |
| 32 | `_blank` links never reach the internet | SC `scenario 10 / FM-16`, PL `scenario 11` route LinkedIn first |
| 33 | invariant: API stage = latest applications stage, else JSON | P `test_risk_fm6_*`, `test_risk_fm4_*`, `test_perf_pipeline_list_600_jobs` (asserts latest stages) |
| 34 | invariant: no rejected position in any search response / chunk | SP `test_risk_fm8_*`; unit `tests/unit/test_search_rejected.py::test_risk_fm9_rejected_during_stream` |
| 35 | invariant: `GET /pipeline` = jobs with a stage | P `test_example_list_pipeline_only_staged_jobs`, `test_risk_fm3_*` |
| 36 | invariant: CHECK = 7 stages; migration keeps rows | S `test_risk_fm1_*`, `test_risk_fm2_*` |
| 37 | invariant: no `lifecycle_status` in responses / new writes | P `test_risk_fm3_*`, `test_risk_fm12_*`, `test_get_pipeline_job`, `test_pipeline_interviews_crud` |

## User flows

| Flow | Test(s) |
|---|---|
| 1 any page: favicon; menu Search + Pipeline | FV `scenario 7 / FM-18`; JT `progress-status-column scenario 14` |
| 2 Search page table: headers, link/text, Status button, Status funnel | JT `scenario 10 / FR-1`, `progress-status-column scenario 8`; PL both tests; SC `scenario 9`, `scenario 20` |
| 3 details from Status: GET job, link does not open panel, Progress select, PATCH + refresh, close | SC `scenario 10 / FM-16`, `scenario 12 / scenario 13`, `FM-15`; RT `details panel opens on a Status button ...` |
| 4 Pipeline page: no query params, one table, old links, refetch after change | SC `scenario 15 / FR-12`, `scenario 16` |

## Failure modes

| FM | Test |
|---|---|
| FM-1 old CHECK migrated, rows kept | `tests/unit/test_sqlite_store.py::test_risk_fm1_old_check_migrated_rows_kept` |
| FM-2 concurrent migration (4 threads, barrier) | `tests/unit/test_sqlite_store.py::test_risk_fm2_concurrent_migration` |
| FM-3 old JSON lifecycle values | `tests/integration/test_api_pipeline.py::test_risk_fm3_old_json_lifecycle_ignored_and_dropped` |
| FM-4 earlier stage set again | `tests/integration/test_api_pipeline.py::test_risk_fm4_reset_stage_is_latest` |
| FM-5 equal timestamps | `tests/unit/test_sqlite_store.py::test_risk_fm5_equal_timestamps_latest_is_last_inserted` |
| FM-6 legacy / stale JSON stage | `tests/integration/test_api_pipeline.py::test_risk_fm6_legacy_and_stale_json_stage` |
| FM-7 rejected written to both stores | `tests/integration/test_api_pipeline.py::test_risk_fm7_rejected_written_to_both_stores` |
| FM-8 rejected comes back in a search (JSON + NDJSON) | `tests/integration/test_api_search_pipeline.py::test_risk_fm8_rejected_never_in_search` |
| FM-9 rejected while streaming | `tests/unit/test_search_rejected.py::test_risk_fm9_rejected_during_stream` |
| FM-10 un-rejected job returns | `tests/integration/test_api_search_pipeline.py::test_risk_fm10_unrejected_job_returns` |
| FM-11 removed endpoints | `tests/integration/test_api_pipeline.py::test_risk_fm11_removed_endpoints` |
| FM-12 invalid / removed fields | `tests/integration/test_api_pipeline.py::test_risk_fm12_invalid_and_removed_fields` |
| FM-13 hostile or missing URL | PL `scenario 22 / FM-13: ...` |
| FM-14 old saved column order | GC `FM-13 / FM-19 / FM-14: ...` |
| FM-15 first stage choice swallowed | SC `FM-15: ...` |
| FM-16 N/A not clickable / Position opens panel | SC `scenario 10 / FM-16: ...` |
| FM-17 SQLite locked during PATCH → 503 | `tests/integration/test_api_pipeline.py::test_risk_fm17_locked_db_patch_503` |
| FM-18 favicon not served | FV `scenario 7 / FM-18: ...` |

Note: edited files from earlier jobs keep their own `test_risk_fm*` tests (their module
docstrings name their design: `docs/company-growth/` or `docs/jobs-table-sqlite/`); those ids are
not this design's FM ids. Only the tests listed above cover this design's FM-1..FM-18.

## Performance

| Test | Input (built outside the timed region) | Budget |
|---|---|---|
| `tests/integration/test_api_pipeline.py::test_perf_pipeline_list_600_jobs` | `pipeline_jobs.json` with 600 jobs (3,000-char description), 300 staged; 1,000 `applications` rows over those 300; one warm-up call, then 20 sequential `GET /api/v1/pipeline` through the shared `TestClient` | p95 < 500 ms; result = the 300 staged jobs with their latest stage |
| `tests/unit/test_sqlite_store.py::test_perf_latest_stages_5000_rows` | 5,000 `applications` rows over 2,000 positions; one warm-up, 20 calls | each call < 50 ms; 2,000 entries, latest stage right |
| SC `perf: 100 rows with Status buttons` | stubbed NDJSON search with 100 rows (50 `screening`, 50 `N/A`), stubbed `GET /pipeline/<id>` | 100 rows and 100 Status buttons < 2 s after clicking Search; panel visible < 1 s after a Status click |

## Removed or rewritten (NFR-3, workplan Task: tests steps 6-7)

- Deleted: `tests/unit/test_submitted_migration.py`, `tests/integration/test_api_applied_status.py`
  (only removed behavior: `submitted` alias, lifecycle `applied`, dimming, `include_rejected`; their
  "unknown value is 422" intent lives in `test_risk_fm12_*` and `test_edge_every_stage_*`),
  `frontend/e2e/applied-status.test.ts` (lifecycle dropdown, dimming, sub-tabs, Review queue).
- `tests/unit/test_pipeline_service.py`: removed `test_mark_in_progress_sets_lifecycle`,
  `test_confirm_applied`, `test_confirm_with_the_old_submitted_action_applies`;
  `test_update_rejected` now sets the `rejected` stage; the fake store has `list_with_stage`.
- `tests/integration/test_api_pipeline.py`: `test_list_pipeline_by_lifecycle`,
  `test_confirm_skipped`, `test_apply_unknown_job_returns_404` replaced by scenarios 3 and 6 and
  FM-11; the other tests use `staged_job_id`.
- `tests/integration/test_api_applications.py`: removed the four Apply tests named in the
  workplan; set-up via PATCH; 7 stages; `test_api_patch_responses_unchanged` keeps the PATCH part.
- `test_api_search.py`, `test_api_search_filters.py`, `test_api_last_search.py`,
  `test_api_search_pipeline.py`, `tests/unit/test_growth_refetch.py`: Apply / lifecycle set-up
  and assertions replaced by `progress_stage`; stored test records that must appear on
  `GET /pipeline` now carry a stage; the response-shape test asserts `lifecycle_status` and
  `dimmed` are absent.
- Playwright: `jobs-table` (no URL header, `progress_stage` list filter, no Apply/checkbox
  assertions, select-all test deleted, positions read from `position-link`, Flow 6 stub uses a
  stage), `growth-column` (rows read from `position-link`, panel via `status-button`, FM-14
  order), `results-table` (no checkbox column offset, panel via `status-button`).

## Red phase

`uv run pytest -q -p no:cacheprovider` before any implementation: 37 failed, 291 passed
(the failures are the new and rewritten tests; nothing errors at collection). Ruff
(`--select E,F,W,B,UP,SIM --line-length 100`) passes on every new or changed Python test file.
The changed Playwright specs type-check with `tsc --strict` and `npx playwright test --list`
collects 64 tests; they run at the gate.
