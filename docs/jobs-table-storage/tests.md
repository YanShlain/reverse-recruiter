STATUS: READY

# Tests: Jobs table columns, filters, exclusions and SQLite storage

Run: `uv run pytest` from the repo root (gate: `uv run pytest -q ../tests` from `backend/`);
Playwright: `npm test` in `frontend/`. Python files: `tests/unit/test_sqlite_store.py` (SS),
`tests/unit/test_search_exclusions.py` (SE), `tests/integration/test_api_exclusions.py` (EX),
`tests/integration/test_api_applications.py` (AP), `tests/integration/test_api_last_search.py` (LS).
Playwright: `frontend/e2e/jobs-table.test.ts` (JT), `last-search.test.ts` (LST),
`growth-column.test.ts` (GC), `results-table.test.ts` (RT), shared `fixtures.ts`.

## Scenarios

| # | Scenario | Test(s) |
|---|---|---|
| 1 | search fills `positions` (description = position name) | EX `test_example_search_fills_positions`; SS `test_example_upsert_positions_stores_position_name_as_description`; SE `test_example_mock_search_upserts_every_job` |
| 2 | X company BigCo → 200 created, key `bigco` | EX `test_example_exclude_company` |
| 3 | BigCo hidden in JSON and NDJSON, 1003 still in `positions` | EX `test_example_excluded_company_hidden_in_json_and_ndjson` |
| 4 | X position 1001 → row, not shown, not fetched | EX `test_example_exclude_position`, `test_risk_fm10_excluded_id_never_fetched` |
| 5 | apply → `applied` row | AP `test_example_apply_writes_applied_row` |
| 6 | stage change adds a row | AP `test_example_stage_change_adds_a_row`, `test_edge_every_progress_stage_is_recorded` |
| 7 | no search yet → `null` | LS `test_example_no_search_yet_is_null` |
| 8 | last search round trip with defaults | LS `test_example_last_search_round_trip`, `test_example_streamed_search_is_stored_too`, `test_api_last_search_shape` |
| 9 | UI: no Save search, no Saved: | JT `scenario 9` |
| 10 | UI: exact headers | JT `scenario 10 / FR-1`; RT `Employees column shows the LinkedIn count; Company size and Salary are gone` |
| 11 | UI: Filter Company `acme`, clear | JT `scenario 11` (also: clicking a filter does not sort) |
| 12 | UI: Min Growth 20 | JT `scenario 12` |
| 13 | UI: two filters AND | JT `scenario 13` (stubbed rows, so AND differs from either filter alone) |
| 14 | UI: X company removes rows, Total results drops | JT `scenario 14 / FM-20a` |
| 15 | UI: X position removes one row | JT `scenario 15` |
| 16 | UI: reload fills the form | LST `scenario 16 / Flow 1`, `Flow 1: cleared age and score come back empty` |
| 17 | Score highlight boundaries | JT `scenarios 17, 18 / FM-17` |
| 18 | Growth highlight boundaries | JT `scenarios 17, 18 / FM-17` |
| 19 | inclusive numeric bounds | JT `scenario 19` |
| 20 | company length bounds | EX `test_edge_company_length_bounds` |
| 21 | position_id bounds | EX `test_edge_position_id_bounds` |
| 22 | search with 0 jobs upserts nothing | EX `test_edge_search_with_no_jobs_upserts_nothing`, `test_edge_everything_filtered_out_still_upserts_retrieved_jobs` (see Notes) |
| 23 | second search replaces the first, one row | LS `test_edge_second_search_replaces_the_first`; SS `test_edge_last_search_is_one_row` |
| 24 | double click X company | EX `test_risk_fm1_double_click_company_x` |
| 25 | case and spaces | EX `test_risk_fm2_case_and_spaces`; SS `test_edge_company_key_is_trimmed_lowercase`, `test_edge_exclude_company_is_unique_by_key` |
| 26 | same id twice → one row, latest values | SE `test_risk_fm3_same_id_twice_one_row`; SS `test_edge_same_position_twice_keeps_one_row_with_latest_values`; EX `test_edge_two_searches_keep_one_positions_row_per_id` |
| 27 | repeated status updates date | AP `test_risk_fm5_repeat_status_updates_date`; SS `test_edge_applications_composite_key_repeat_updates_date` |
| 28 | apply on a `screening` job adds no `applied` | AP `test_edge_apply_on_screening_job_adds_no_applied_row`, `test_risk_fm7_apply_with_existing_stage_writes_nothing` |
| 29 | lifecycle changes write nothing | AP `test_risk_fm6_lifecycle_not_written` |
| 30 | null Score "—", no `hl-bad` | JT `scenario 30 / FM-16` |
| 31 | literal `C++` / `(` filters | JT `scenario 31 / FM-22` |
| 32 | old column order with removed keys | GC `FM-13 / FM-19` |
| 33 | X company drops the selection, Apply (0) | JT `scenario 14 / FM-20a` |
| 34 | select-all acts on visible rows | JT `scenario 34 / FM-20b` |
| 35 | `saved_searches.json` ignored, endpoints 404 | LS `test_risk_fm18_saved_search_endpoints_gone` |
| 36 | Playwright isolation | `frontend/e2e/fixtures.ts` (stubs `GET /search/last` → `null`), imported by GC, RT, `search-filters`, `search-warning`, `top-applicant`, JT; LST uses the real endpoint and stubs only its own first page load |
| 37 | one row per key in every table | SS `test_edge_exclude_*`, `test_edge_same_position_twice_*`, `test_edge_applications_composite_key_*`, `test_edge_last_search_is_one_row`, `test_edge_empty_ids_rejected_by_check` |
| 38 | X is final for later searches | EX `test_risk_fm10_*`, `test_risk_fm11_*`; SE `test_risk_fm12_*` |
| 39 | committed and durable | SS `test_edge_second_store_on_same_file_sees_everything`; LS `test_risk_fm13_restart_keeps_everything` |
| 40 | `applications.status` CHECK | SS `test_edge_applications_status_check_rejects_lifecycle_states` |
| - | a 422 search body is not stored; a failed (401) search is kept (Assumption 2) | LS `test_edge_invalid_search_body_is_not_stored`, `test_edge_failed_search_is_still_the_last_search` |
| - | excluded id dropped before fetch, not stored (Assumption 4) | SE `test_edge_excluded_position_id_dropped_before_fetch` |
| - | API shapes (JSON, trimming, extra keys ignored, 422 list body) | EX `test_api_exclusion_responses_are_json_and_trimmed`; AP `test_api_apply_and_patch_responses_unchanged` |

## User flows

| Flow | Test(s) |
|---|---|
| 1 open the Search page (fill from last search; failure keeps defaults, no error) | LST all three tests |
| 2 search and read the table (columns, filter row, highlights, Total results) | JT `scenario 10`, `scenarios 17, 18`, `scenario 14` |
| 3 filter the table | JT `scenario 11`, `12`, `13`, `19`, `31`, `34` |
| 4 exclude a company (incl. error banner) | JT `scenario 14 / FM-20a`, `FM-21` |
| 5 exclude a position | JT `scenario 15` |
| 6 Pipeline page: filter row, no removed columns, no X | JT `Flow 6` |

## Failure modes

| FM | Test |
|---|---|
| FM-1 | EX `test_risk_fm1_double_click_company_x` (2 threads x 10 rounds; table emptied between rounds so each pair can create) |
| FM-2 | EX `test_risk_fm2_case_and_spaces` |
| FM-3 | SE `test_risk_fm3_same_id_twice_one_row` |
| FM-4 | SS `test_risk_fm4_concurrent_upserts_same_key` |
| FM-5 | AP `test_risk_fm5_repeat_status_updates_date` |
| FM-6 | AP `test_risk_fm6_lifecycle_not_written` |
| FM-7 | AP `test_risk_fm7_apply_with_existing_stage_writes_nothing` |
| FM-8 | SS `test_risk_fm8_hostile_text_stored_verbatim`; EX `test_risk_fm8_hostile_text_via_api`; JT `FM-8 (UI)` |
| FM-9 | EX `test_risk_fm9_invalid_input_422` |
| FM-10 | EX `test_risk_fm10_excluded_id_never_fetched` |
| FM-11 | EX `test_risk_fm11_excluded_company_hidden_but_stored` |
| FM-12 | SE `test_risk_fm12_exclusion_during_stream` |
| FM-13 | LS `test_risk_fm13_restart_keeps_everything` |
| FM-14 | EX `test_risk_fm14_locked_db_503` |
| FM-15 | LS `test_risk_fm15_corrupt_last_search_is_null` |
| FM-16 | JT `scenario 30 / FM-16` |
| FM-17 | JT `scenarios 17, 18 / FM-17` |
| FM-18 | LS `test_risk_fm18_saved_search_endpoints_gone` |
| FM-19 | GC `FM-13 / FM-19` |
| FM-20 | JT `scenario 14 / FM-20a`, `scenario 34 / FM-20b` |
| FM-21 | JT `FM-21` |
| FM-22 | JT `scenario 31 / FM-22` |
| FM-23 | AP `test_risk_fm23_legacy_pipeline_job_gets_application_row` |

## Performance

| Test | Input (built outside the timed region) | Budget |
|---|---|---|
| EX `test_perf_exclusion_endpoints_p95` | 1,000 rows pre-loaded in each exclusion table, one warm-up call each, then 50 sequential `POST /exclusions/companies` (distinct names) and 50 `POST /exclusions/positions` through the shared `TestClient` | p95 < 200 ms each |
| SS `test_perf_upsert_100_positions_into_50k` | `positions` pre-filled with 50,000 rows, 20 chunks of 5 `Job`s pre-built, one warm-up upsert | 20 `upsert_positions` calls < 1.0 s total |
| JT `perf: filtering 500 rows` | stubbed NDJSON search with 500 rows; "Filter Company" filled with a value matching 1 row | row count is 1 within 500 ms after `fill()` returns |

## Changes to existing tests (workplan Task: tests, step 6-7)

- Deleted: `tests/integration/test_api_saved_search.py`, `frontend/e2e/saved-search.test.ts`.
- Removed saved-search tests only: `test_api_search.py::test_api_saved_search_run_rows_carry_growth`;
  `test_api_search_filters.py` (`test_example_saved_search_round_trip`,
  `test_edge_saved_search_invalid_filters_rejected_and_not_stored`, `_write_saved`,
  `test_risk_fm3_old_saved_search_runs_with_defaults`, `test_risk_fm4_corrupt_saved_filters_give_422`,
  plus the `datetime` import they orphaned); `test_api_search_stream.py`
  (`test_example_saved_search_streams`, `test_edge_missing_saved_search_is_an_http_error_not_a_stream`,
  docstring); `test_api_search_warnings.py::test_saved_search_stream_carries_warnings`.
- Constructor calls only: `SearchService(store, SqliteStore(settings.data_dir / "reverse_recruiter.db"), ...)`
  and `PipelineService(store, SqliteStore(...))` in `test_growth_refetch.py`, `test_search_filtering.py`,
  `test_search_speed_and_errors.py`, `test_pipeline_service.py` (also dropped its unused
  `datetime` import so ruff passes on the changed file). No assertion changed.
- Playwright: five specs import `test`/`expect` from `./fixtures`; RT's "Employees and Company size"
  test now asserts Employees = 73 and no Company size / Salary column; GC's FM-13 test expects the
  saved order minus `company_size` and `salary` (FM-19).

## Notes

- Scenario 22 says "a search with 0 jobs (min score 100) upserts nothing". With min score 100 the
  mock search still retrieves and scores five jobs, and FR-7 plus the API Contract ("per chunk,
  every fetched job is upserted into `positions`") require them to be stored. The tests therefore
  pin "upserts nothing" to a search where LinkedIn returns no job id, and check FR-7 (5 rows,
  response `[]`) for min score 100.
- FM-20 (a) names the mock company Acme Corp, but Trap 36 forbids excluding mock companies in
  Playwright (the backend keeps one `DATA_DIR` per run). The test uses stubbed rows of
  "E2E Excl Co" (two spellings, so the company-key match is checked in the browser too).
- `last-search.test.ts` stubs `GET /search/last` → `null` until its own search finishes, then
  unroutes and reloads, so React StrictMode's double effect cannot overwrite what the test typed.
