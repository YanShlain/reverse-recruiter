STATUS: READY

# Tests: Jobs table columns, filters, exclusions and SQLite storage

Run: `uv run pytest` from the repo root; Playwright: `npm test` in `frontend/` (mock mode).

New Python files:
- `tests/unit/test_sqlite_store.py` (SS)
- `tests/unit/test_search_exclusions.py` (SE)
- `tests/integration/test_api_exclusions.py` (EX)
- `tests/integration/test_api_applications.py` (AP)
- `tests/integration/test_api_last_search.py` (LS)

Playwright:
- `frontend/e2e/jobs-table.test.ts` (JT) and `frontend/e2e/last-search.test.ts` (LST), both new
- `growth-column.test.ts` (GC) and `results-table.test.ts` (RT), edited
- shared `frontend/e2e/fixtures.ts`

SQLite state is read straight from `DATA_DIR/reverse_recruiter.db` (design Assumption 13).

## Scenarios

| # | Scenario | Test(s) |
|---|---|---|
| 1 | search fills `positions` (description = position name) | EX `test_example_search_fills_positions`; SS `test_example_upsert_positions_stores_position_name_as_description`; SE `test_example_mock_search_upserts_every_job` |
| 2 | X company BigCo: 200 created, key `bigco` | EX `test_example_exclude_company` |
| 3 | BigCo hidden in JSON and NDJSON, 1003 still in `positions` | EX `test_example_excluded_company_hidden_in_json_and_ndjson` |
| 4 | X position 1001: row stored, not shown, not fetched | EX `test_example_exclude_position`, `test_risk_fm10_excluded_id_never_fetched` |
| 5 | apply writes an `applied` row | AP `test_example_apply_writes_applied_row` |
| 6 | a stage change adds a row | AP `test_example_stage_change_adds_a_row`, `test_edge_every_progress_stage_is_recorded` |
| 7 | no search yet returns `null` | LS `test_example_no_search_yet_is_null` |
| 8 | last search round trip with defaults | LS `test_example_last_search_round_trip`, `test_example_streamed_search_is_stored_too`, `test_api_last_search_shape` |
| 9 | UI: no Save search button, no "Saved:" | JT `scenario 9 / Flow 1` |
| 10 | UI: exact headers | JT `scenario 10 / FR-1`; RT `Employees column shows the LinkedIn count; Company size and Salary are gone` |
| 11 | UI: Filter Company `acme`, then clear | JT `scenario 11` (also: clicking a filter does not sort) |
| 12 | UI: Min Growth 20 | JT `scenario 12` |
| 13 | UI: two filters combine with AND | JT `scenario 13` (stubbed rows, so AND gives a different result than either filter alone) |
| 14 | UI: X company removes its rows, Total results drops | JT `scenario 14 / scenario 33 / FM-20a` |
| 15 | UI: X position removes one row | JT `scenario 15` |
| 16 | UI: reload fills the form | LST `scenario 16 / Flow 1`, `Flow 1: cleared age, score and location come back empty` |
| 17 | Score highlight boundaries | JT `scenarios 17, 18 / FM-17` |
| 18 | Growth highlight boundaries | JT `scenarios 17, 18 / FM-17` |
| 19 | numeric bounds are inclusive | JT `scenario 19` |
| 20 | company length bounds | EX `test_edge_company_length_bounds` |
| 21 | position_id bounds | EX `test_edge_position_id_bounds` |
| 22 | 0 shown jobs still upserts retrieved jobs; no ids upserts nothing | SE `test_edge_everything_filtered_out_still_upserts_retrieved_jobs`, `test_edge_no_ids_upserts_nothing` |
| 23 | the second search replaces the first, one row | LS `test_edge_second_search_replaces_the_first`; SS `test_edge_last_search_is_one_row` |
| 24 | double click on company X | EX `test_risk_fm1_double_click_company_x` |
| 25 | case and spaces | EX `test_risk_fm2_case_and_spaces`; SS `test_edge_company_key_is_trimmed_lowercase`, `test_edge_exclude_company_is_unique_by_key` |
| 26 | same id twice gives one row with the latest values | SE `test_risk_fm3_same_id_twice_one_row`; SS `test_edge_same_position_twice_keeps_one_row_with_latest_values`; EX `test_edge_two_searches_keep_one_positions_row_per_id` |
| 27 | a repeated status updates its date | AP `test_risk_fm5_repeat_status_updates_date`; SS `test_edge_applications_composite_key_repeat_updates_date` |
| 28 | apply on a `screening` job adds no `applied` row | AP `test_edge_apply_on_screening_job_adds_no_applied_row` |
| 29 | lifecycle changes write nothing | AP `test_risk_fm6_lifecycle_not_written` |
| 30 | null Score shows "—" with no `hl-bad` | JT `scenario 30 / FM-16` |
| 31 | `C++` and `(` filters match literally | JT `scenario 31 / FM-22` |
| 32 | old column order with removed keys | GC `FM-13 / FM-19` |
| 33 | X company drops the selection: Apply (0) | JT `scenario 14 / scenario 33 / FM-20a` |
| 34 | select-all acts on visible rows only | JT `scenario 34 / FM-20b` |
| 35 | `saved_searches.json` ignored, endpoints 404 | LS `test_risk_fm18_saved_search_endpoints_gone` |
| 36 | Playwright isolation | `frontend/e2e/fixtures.ts` stubs `GET /search/last` to `null`. GC, RT, `search-filters`, `search-warning`, `top-applicant` and JT import it. LST uses the real endpoint after its own search. |
| 37 | one row per key in every table | SS `test_edge_exclude_*`, `test_edge_same_position_twice_*`, `test_edge_applications_composite_key_*`, `test_edge_last_search_is_one_row`, `test_edge_empty_ids_rejected_by_check` |
| 38 | an X is final for later searches | EX `test_risk_fm10_*`, `test_risk_fm11_*`; SE `test_risk_fm12_*`, `test_edge_excluded_position_id_dropped_before_fetch` |
| 39 | writes are committed and durable | SS `test_edge_second_store_on_same_file_sees_everything`; LS `test_risk_fm13_restart_keeps_everything` |
| 40 | `applications.status` CHECK | SS `test_edge_applications_status_check_rejects_lifecycle_states` |
| - | a 422 search body is not stored; a failed (401) search is kept (Assumption 2) | LS `test_edge_invalid_search_body_is_not_stored`, `test_edge_failed_search_is_still_the_last_search` |
| - | excluded company: fetched and stored, never shown (Assumption 5) | SE `test_edge_excluded_company_stored_but_not_shown` |
| - | schema and file name (Data Model) | SS `test_example_db_file_name_is_the_documented_one`, `test_example_schema_has_the_five_tables` |
| - | API shapes: JSON, trimming, extra keys ignored, 422 list body, unchanged apply/PATCH | EX `test_api_exclusion_responses_are_json_and_trimmed`, `test_edge_repeat_position_x_is_not_an_error`; AP `test_api_apply_and_patch_responses_unchanged`; LS `test_api_last_search_shape` |

## User flows

| Flow | Test(s) |
|---|---|
| 1 open the Search page (filled from the last search; a failure keeps defaults and shows no error) | LST, all three tests; JT `scenario 9 / Flow 1` |
| 2 search and read the table (columns, filter row, highlights, Total results) | JT `scenario 10`, `scenarios 17, 18`, `scenario 14` |
| 3 filter the table (names, placeholders, test ids, AND, clear, select-all) | JT `Flow 3: every column has its filter control ...`, `scenario 11`, `12`, `13`, `19`, `31`, `34` |
| 4 exclude a company (button text and title, request body, error banner, disabled while pending) | JT `scenario 14 / ...`, `FM-21` |
| 5 exclude a position | JT `scenario 15` |
| 6 Pipeline page: filter row, no removed columns, no X | JT `Flow 6` (stubbed `GET /pipeline`) |

## Failure modes

| FM | Test |
|---|---|
| FM-1 | EX `test_risk_fm1_double_click_company_x` (2 threads x 10 rounds, a fresh name each round; a client without a `with` block, so each request runs on its own event loop thread and the two inserts really run in parallel) |
| FM-2 | EX `test_risk_fm2_case_and_spaces` |
| FM-3 | SE `test_risk_fm3_same_id_twice_one_row` |
| FM-4 | SS `test_risk_fm4_concurrent_upserts_same_key` |
| FM-5 | AP `test_risk_fm5_repeat_status_updates_date` |
| FM-6 | AP `test_risk_fm6_lifecycle_not_written` |
| FM-7 | AP `test_risk_fm7_apply_with_existing_stage_writes_nothing` |
| FM-8 | EX `test_risk_fm8_hostile_text_via_api`; SS `test_edge_hostile_text_stored_verbatim` (store level); JT `FM-8 (UI)` |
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
| FM-20 | JT `scenario 14 / scenario 33 / FM-20a`, `scenario 34 / FM-20b` |
| FM-21 | JT `FM-21` |
| FM-22 | JT `scenario 31 / FM-22` |
| FM-23 | AP `test_risk_fm23_legacy_pipeline_job_gets_application_row` |

## Performance

| Test | Input (built outside the timed region) | Budget |
|---|---|---|
| EX `test_perf_exclusion_endpoints_p95` | 1,000 rows pre-loaded into each exclusion table, one warm-up call per endpoint, then 50 sequential `POST /exclusions/companies` (distinct names) and 50 `POST /exclusions/positions` through the shared `TestClient` | p95 < 200 ms each |
| SS `test_perf_upsert_100_positions_into_50k` | `positions` pre-filled with 50,000 rows, 20 chunks of 5 `Job`s built up front, one warm-up upsert | 20 `upsert_positions` calls < 1.0 s total |
| JT `perf: filtering 500 rows` | stubbed NDJSON search with 500 rows; "Filter Company" filled with a value matching 1 row | the row count is 1 within 500 ms after `fill()` returns |

## Changes to existing tests (workplan Task: tests, steps 6-7)

- Deleted: `tests/integration/test_api_saved_search.py`, `frontend/e2e/saved-search.test.ts`.
- Saved-search tests removed, nothing else:
  - `test_api_search.py::test_api_saved_search_run_rows_carry_growth`
  - `test_api_search_filters.py`: `test_example_saved_search_round_trip`,
    `test_edge_saved_search_invalid_filters_rejected_and_not_stored`, `_write_saved`,
    `test_risk_fm3_old_saved_search_runs_with_defaults`, `test_risk_fm4_corrupt_saved_filters_give_422`,
    and the `datetime` import they left unused
  - `test_api_search_stream.py`: `test_example_saved_search_streams`,
    `test_edge_missing_saved_search_is_an_http_error_not_a_stream`, plus the module docstring
  - `test_api_search_warnings.py::test_saved_search_stream_carries_warnings`
- Constructor calls only:
  - `SearchService(store, SqliteStore(settings.data_dir / DB_FILE), ...)` and
    `PipelineService(store, <same store>)` in `test_growth_refetch.py`, `test_search_filtering.py`
    and `test_search_speed_and_errors.py`
  - `PipelineService(store, SqliteStore(...))` in `test_pipeline_service.py`, which also lost its
    unused `datetime` import so ruff passes on the changed file
  - no assertion changed
- Playwright:
  - five specs now take `test`/`expect` from `./fixtures`
  - RT: the "Employees and Company size" test asserts Employees = 73 and that there is no
    Company size or Salary column. Its `headers` helper now reads only the first header row,
    because the second row holds the filters.
  - GC: the FM-13 test expects the saved order minus `company_size` and `salary` (FM-19)

## Notes

- FM-8 has a single `test_risk_` test (API level), as the one-risk-test-per-FM rule requires. The
  workplan's store-level `test_risk_fm8_hostile_text_stored_verbatim` is
  `test_edge_hostile_text_stored_verbatim` for that reason. Its assertions are unchanged.
- FM-20 (a) names the mock company Acme Corp, but Trap 36 forbids excluding mock companies in
  Playwright (the backend keeps one `DATA_DIR` for the whole run). The test uses stubbed rows of
  "E2E Excl Co" in two spellings, so the browser's company-key match is checked too.
- FM-21 holds the stubbed 503 until the test has seen the X button disabled (Flow 4 step 2), then
  releases it. This uses no sleeps.
- `last-search.test.ts` stubs `GET /search/last` to `null` until its own search finishes, then
  unroutes and reloads. React StrictMode's double effect cannot overwrite what the test typed.
- FM-5 and FM-7 keep the trigger's 10 ms pause between the two writes, so the clock moves before
  the second timestamp is taken. Nothing else waits on time.
