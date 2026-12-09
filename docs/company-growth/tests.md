STATUS: READY

# Tests: company-growth

Files (repo conventions: pytest in `tests/unit` and `tests/integration`, Playwright in `frontend/e2e`):
- `tests/unit/test_company_growth.py` (new): parser, premium marker, threshold, entity derivation, gateway parser, perf.
- `tests/unit/test_growth_refetch.py` (new): FR-12 refetch with a counting fake gateway and `InMemoryJobStore`.
- `tests/integration/test_api_search.py` (new): REST through the `client` fixture (mock mode, per-test `DATA_DIR`).
- `tests/unit/test_search_speed_and_errors.py::test_search_reuses_stored_job_details` (edited, scenario 22): the stored "old" description now holds a Premium insights block; the test still asserts that only "new" is fetched and that both descriptions come back.
- `frontend/e2e/growth-column.test.ts` (new, Playwright, mock mode).

Threshold tests monkeypatch `backend.config.settings.fast_growing_threshold_pct` (the integration file pins it to 30 for every test).

## Scenarios

| # | Scenario | Test(s) |
|---|---|---|
| 1 | 1001 mock text parses 88 | `test_company_growth.py::test_example_mock_1001_text_parses_88` |
| 2 | live-shaped text | `test_example_live_shaped_text` |
| 3 | Job derives growth and flag | `test_example_job_derives_growth_and_flag` |
| 4 | search rows 1001 / 1003 | `test_api_search.py::test_example_search_rows_carry_growth` |
| 5 | NDJSON rows | `test_example_ndjson_rows_carry_growth` |
| 6 | pipeline GET and after apply | `test_example_pipeline_and_apply_carry_growth`, `test_api_pipeline_list_has_growth_keys` |
| 7 | UI Growth column, +88%, tag, empty 1003 | e2e `Flow 1 / scenario 7` |
| 8 | details panel line | e2e `Flow 3 / scenario 8` |
| 9 | threshold boundary 30 / 29.99 | `test_edge_threshold_boundary` |
| 10 | 0% is 0.0, UI "0%" | `test_edge_zero_is_not_none`, e2e `scenarios 10, 12` |
| 11 | -100 / 10000 accepted, -101 / 10001 / 123456 None | `test_edge_range_limits` |
| 12 | 12.5, UI "+13%" | `test_edge_decimal_growth`, e2e `scenarios 10, 12` |
| 13 | threshold 90 then 30 on stored job | `test_api_search.py::test_edge_threshold_change_applies_at_read_time` |
| 14 | empty text | `test_edge_empty_text` |
| 15 | sort all five, nulls last | `test_edge_all_five_mock_rows_match_the_contract` (API values), e2e `Flow 2 / FM-11` |
| 16 | 63% free text before block | `test_edge_free_text_percent_before_block` |
| 17 | function growth only | `test_edge_function_growth_only_is_none` |
| 18 | U+2212 and ASCII minus | `test_edge_unicode_and_ascii_minus` |
| 19 | upsell only | `test_edge_upsell_only` |
| 20 | old / stale stored records | `test_edge_old_stored_record_derives_values`, `test_edge_fast_growing_in_model_dump` |
| 21 | full job_posting via gateway parser | `test_risk_fm12_block_reaches_description_via_gateway_parser` |
| 22 | existing reuse test updated | `test_search_speed_and_errors.py::test_search_reuses_stored_job_details` |
| 23 | flag == growth >= threshold | `test_edge_invariant_flag_matches_growth_and_threshold` (5 thresholds, Job and PipelineJob) |
| 24 | growth within -100..10000 | `test_edge_invariant_values_within_range` |
| 25 | block never refetched, no block refetched | `test_growth_refetch.py::test_edge_job_with_block_is_never_refetched`, `test_risk_fm10_*`, `test_api_search.py::test_perf_second_search_refetches_only_the_non_premium_job` |
| 26 | refetch keeps pipeline state | `test_growth_refetch.py::test_example_refetch_updates_growth_and_keeps_state`, `test_risk_fm9_*` |
| 27 | parse problem never changes HTTP status | covered by `test_risk_fm3_*`, `test_risk_fm7_*` (200 with null/derived values) and the gate's fuzzing |

Also: `test_example_has_premium_insights_marker_or_block` (FR-12 marker rule), `test_api_saved_search_run_rows_carry_growth`, `test_api_request_body_cannot_set_growth`, `test_api_missing_job_error_format_unchanged` (NFR-5).

## User flows (Playwright, `frontend/e2e/growth-column.test.ts`)

| Flow | Test |
|---|---|
| 1 see growth in results (header, `title`, position after Employees, +88% + tag, empty 1003) | `Flow 1 / scenario 7: ...` |
| 2 sort by growth (asc, desc, back to server order; tags on 1001 and 1005) | `Flow 2 / FM-11: ...` |
| 3 details panel (+88% with tag; 1003 "—" without tag) | `Flow 3 / scenario 8: ...` |
| 4 old saved order; drag Growth onto Company, remembered after reload; Reset | `FM-13: ...`, `Flow 4: ...` |
| formatting (+13%, 0%, -12%, empty, tag) with a fulfilled search response | `scenarios 10, 12: ...` |

## Failure modes

| FM | Test |
|---|---|
| FM-1 | `tests/unit/test_company_growth.py::test_risk_fm1_free_text_percent_ignored` |
| FM-2 | `tests/unit/test_company_growth.py::test_risk_fm2_function_growth_ignored` |
| FM-3 | `tests/integration/test_api_search.py::test_risk_fm3_non_premium_row_is_null` |
| FM-4 | `tests/unit/test_company_growth.py::test_risk_fm4_out_of_range_or_malformed_is_none` |
| FM-5 | `tests/unit/test_company_growth.py::test_risk_fm5_hostile_input_is_fast` |
| FM-6 | `tests/unit/test_company_growth.py::test_risk_fm6_negative_and_unicode_minus` (texts + mock 1004) and `tests/integration/test_api_search.py::test_risk_fm6_mock_1004_negative_not_fast` (1004 via search with null filters) |
| FM-7 | `tests/integration/test_api_search.py::test_risk_fm7_old_and_stale_records_load` |
| FM-8 | `tests/integration/test_api_search.py::test_risk_fm8_refetch_persists_growth_and_stops` |
| FM-9 | `tests/unit/test_growth_refetch.py::test_risk_fm9_empty_refetch_keeps_description_and_state` |
| FM-10 | `tests/unit/test_growth_refetch.py::test_risk_fm10_refetch_only_jobs_without_block` |
| FM-11 | e2e `Flow 2 / FM-11: sorting by Growth keeps the empty value last in both directions` |
| FM-12 | `tests/unit/test_company_growth.py::test_risk_fm12_block_reaches_description_via_gateway_parser` |
| FM-13 | e2e `FM-13: a saved column order from before this job still shows Growth` |
| FM-14 | `tests/integration/test_api_search.py::test_risk_fm14_threshold_applies_to_stored_jobs` |

## Performance

| Test | Input (built outside the timed region) | Budget |
|---|---|---|
| `test_perf_parse_1000_descriptions` | 1000 texts, ~6 KB each (filler + 1001-style block), one warm-up call | < 1.0 s total |
| `test_perf_validate_1000_pipeline_jobs` | 1000 stored dicts, ~6 KB description with insights block and "About the company" size block | < 1.0 s total |
| `test_risk_fm5_hostile_input_is_fast` | `"9"*200_000`, `" "*100_000+"%"+"\n"*99_999`, `"1%\n"*66_666` | each call < 0.1 s |
| `test_perf_second_search_refetches_only_the_non_premium_job` | two mock searches | 5 detail fetches, then exactly `["1003"]` |

## Red phase

Run before the implementation: `test_company_growth.py` fails at collection (`backend.domain.company_growth` missing); `test_api_search.py` errors (no `fast_growing_threshold_pct` setting); `test_growth_refetch.py` FM-9, FM-10 and the refetch example fail (stored jobs without the block are still reused). `test_edge_job_with_block_is_never_refetched` and the edited scenario-22 test already pass (they guard reuse, which exists today).
