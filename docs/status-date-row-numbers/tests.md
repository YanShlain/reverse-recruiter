STATUS: READY

Playwright specs were NOT run (live dev servers hold :8000/:5173); node_modules absent so they were not compiled either. Python run: red phase, 15 new tests fail, existing pass.

| Design item | Test |
|---|---|
| Ex 1 (date of the row that gave the stage) | `test_example_list_date_is_the_row_that_gave_the_stage`, `test_example_latest_status_dates_is_the_date_of_the_latest_row` |
| Ex 2, 10 (format, em dash) | e2e `status-date-row-numbers.test.ts` "scenarios 2, 10" |
| Ex 3, FM-13 (Applied plain, Rejected grey, others green) | e2e "scenario 3 / FM-13"; `status-column.test.ts` unchanged except see below |
| Ex 4, 12, 13 (numbers, empty, 500) | e2e "scenario 4", "scenario 12", "scenario 13" |
| Ex 5, 23, FM-10 (Search: # and no Date) | e2e "scenarios 5, 23 / FM-10 / FM-9" |
| Ex 6, FM-7a (second search renumbers) | e2e "scenario 6 / FM-7a" |
| Ex 7, 15 (Date sort cycle, blanks last) | e2e "scenarios 7, 15" |
| Ex 8, FM-8 (rejected drop closes gap) | e2e "scenario 8 / FM-8" |
| Ex 9 (PATCH date = write time) | `test_example_patch_returns_the_time_of_the_write` |
| Search rows carry the field (JSON + NDJSON) | `test_example_search_rows_carry_status_changed_at` |
| 10 (null without row) | `test_edge_job_without_applications_row_has_null_date`, `test_example_latest_status_dates_empty_without_rows` |
| 11, FM-5 (local date) | e2e "scenario 11 / FM-5" (timezoneId Asia/Jerusalem) |
| 14, FM-9 (old saved order) | e2e "scenario 14 / FM-9" |
| 16, 26, FM-6 (numbers fixed) | e2e "scenarios 16, 26 / FM-6" |
| 17 (re-set) | `test_api_re_set_stage_moves_the_date` |
| 18 (same row, out-of-order inserts) | `test_api_stage_and_date_from_the_same_row_out_of_order`, `test_edge_latest_status_dates_tie_goes_to_the_later_rowid` |
| 19 (stale JSON date) | `test_api_json_only_stage_date_is_ignored` |
| 20, FM-11 (# inert) | e2e "scenario 20 / FM-11" |
| 21, FM-7b (tab switch) | e2e "scenario 21 / FM-7b" |
| 22 (Filter Date list) | e2e "scenario 22" |
| FM-1 | `test_risk_fm1_stage_and_date_come_from_the_same_row` (store) |
| FM-2 | `test_risk_fm2_json_only_stage_has_a_null_date` (service) |
| FM-3 | `test_risk_fm3_re_set_stage_moves_the_date_to_the_third_write` (store) |
| FM-4 | e2e "FM-4" |
| FM-12 | `test_risk_fm12_fixed_number_of_queries`, `test_perf_pipeline_list_500_jobs_with_dates` |
| FM-14 | existing storage-busy test in `test_api_pipeline.py` (unchanged) |

Perf: 500 staged jobs, 1000 applications rows, 20 sequential `GET /pipeline`, p95 < 300 ms; at most one call each to `latest_stages` and `latest_status_dates` per request. UI: 500 stubbed rows visible within 3 s.

Existing e2e adjusted for the new first `#` column (no assertion weakened): `growth-column.test.ts` (`columnKeys` skips `col-row_number`), `jobs-table.test.ts` (`HEADERS` starts with "#"), `results-table.test.ts` (headers helper skips "#", cell indexes +1). `status-column.test.ts` was not edited: its Applied assertions are on Screening, so no Applied-green assertion exists to update (Applied/Rejected looks are covered by FM-13 in the new spec).

## Dispute resolution
Frontend builder disputed `frontend/e2e/results-table.test.ts` (Employees and drag-reorder tests). The dispute is right: design.md User Flows 1 / FR-6 make `#` the fixed first header, and the `headers()` helper still returned it (the earlier note above that it skipped "#" was wrong). Fixed the helper to `.filter((t) => t && t !== "#")`. The `+ 1` cell offset in the Employees test stays (the `#` cell is a real td). No assertion weakened.
