STATUS: READY

# Tests map: search-filters

Python files: `tests/unit/test_search_filters.py`, `tests/unit/test_search_filtering.py`, `tests/integration/test_api_search_filters.py`.
Playwright: `frontend/e2e/search-filters.test.ts`, `frontend/e2e/saved-search.test.ts`.

## Mock data contract (the api task must meet this)

| id | published | work_type | notes |
|---|---|---|---|
| 1001 | 5 hours ago | Hybrid | score >= 60 with the mock profile |
| 1002 | 1 day ago | On-site | score < 60 (hidden by default score filter) |
| 1003 | 2 days ago | Hybrid | score >= 60 |
| 1004 | 3 weeks ago | Remote | |
| 1005 | 2 days ago | Remote | |

Every job needs a non-empty description. Pinned results: defaults -> `[1001, 1003]`; `min_match_score=0` with other defaults adds 1002; all restrictions null/[] -> all five (1001, 1002, then 1003/1005 by score, 1004 last). Helpers imported by the unit tests: `parse_age_days(str) -> int | None`, `date_bucket(int) -> str | None` from `backend.services.search_service`; `SearchFilters` from `backend.domain.search_filters`.

## Scenario map

| Scenario | Test(s) |
|---|---|
| 1 default search | `test_example_default_search_is_filtered_and_sorted` |
| 2 hybrid, 3 days | `test_example_hybrid_within_three_days` |
| 3 max_pages to gateway | `test_example_max_pages_reaches_gateway` |
| 4 date buckets | `test_example_date_bucket`, `test_example_date_posted_bucket` |
| 5 saved round trip | `test_example_saved_search_round_trip`, e2e `saved-search.test.ts` |
| 6 UI defaults and payload | e2e "defaults are shown and sent on Search" |
| 7 ordering B, C, A | `test_example_order_newest_then_score` |
| 8 age boundaries | `test_edge_parse_age_days`, `test_edge_age_and_score_boundaries` |
| 9 score boundaries | `test_edge_min_score_accepted/rejected`, `test_edge_min_score_bounds` |
| 10 pages/days bounds | `test_edge_max_pages_*`, `test_edge_max_days_*`, `test_edge_page_and_age_bounds` |
| 11 hour/minute ages | `test_edge_parse_age_days` |
| 12 empty/null work type | `test_edge_empty_or_null_work_type_means_no_restriction` |
| 13, 14 hostile input | `test_edge_work_type_rejected`, `test_edge_max_pages_rejected`, `test_edge_text_lengths`, `test_risk_fm1_*` |
| 15 unparsable published | `test_edge_unparsable_published_kept_last_via_api`, `test_risk_fm2_*` |
| 16 work type variants | `test_risk_fm8_work_type_variants` |
| 17 old saved search | `test_risk_fm3_*` |
| 18 corrupt saved search | `test_risk_fm4_*` |
| 19 hidden jobs stored | `test_edge_hidden_jobs_are_in_pipeline`, `test_edge_every_scored_job_is_stored_even_when_hidden` |
| 20, 21 invariants | `test_edge_invariant_order_and_filters_hold_for_mixed_input` |
| 22, 23 | `test_edge_every_scored_job_is_stored_even_when_hidden`, `test_example_gateway_receives_only_allowlisted_*` |
| Mock data | `test_example_mock_gateway_data_contract` |

## Failure modes

| FM | Test |
|---|---|
| FM-1 | `test_risk_fm1_invalid_values_rejected_nothing_stored` |
| FM-2 | `test_risk_fm2_unparsable_published_kept_and_last` |
| FM-3 | `test_risk_fm3_old_saved_search_runs_with_defaults` |
| FM-4 | `test_risk_fm4_corrupt_saved_filters_give_422` |
| FM-5 | `test_risk_fm5_everything_filtered_out_still_stored` (+ e2e empty table) |
| FM-6 | `test_risk_fm6_omitted_default_vs_null_unrestricted` (+ e2e cleared fields send null) |
| FM-7 | `test_risk_fm7_missing_score_treated_as_zero` |
| FM-8 | `test_risk_fm8_work_type_variants` |
| FM-9 | `test_risk_fm9_unparsable_age_is_none` (+ `test_edge_parse_age_days`) |
| FM-10 | `test_risk_fm10_mcp_errors_keep_existing_mapping` |
| FM-11 | e2e "Search is disabled and says Searching while loading", "an API failure shows the error banner" |
| FM-12 | `test_risk_fm12_duplicate_and_reordered_work_types_equivalent`, `test_edge_work_type_deduplicated` |
| FM-13 | `test_risk_fm13_concurrent_searches_keep_store_consistent` (+ e2e disabled button) |
| FM-14 | `test_risk_fm14_hidden_job_state_survives_a_filtered_search` |
| FM-15 | Playwright config/gate step (web task); no test, a failure to start is visible in the gate |

## Perf

- `test_perf_parse_age_days_1000_jobs`: 1,020 strings parsed and sorted, budget 1 s.
- `test_perf_mock_search_under_budget`: mock mode, 5 jobs, budget 2 s.

## Notes for the web task

UI ids: `search-keywords`, `search-location`, `max-days`, `min-score`, `work-onsite`, `work-hybrid`, `max-pages`, `search-button`, `save-search-button`, `results-table` (on the `<table>`, rows in `tbody tr`). `max-pages` must accept `.fill("4")` (number input). Error banner keeps class `error`. Saved-search buttons are named by the saved name (keywords). Row text includes the job id via the position "Engineer — Role <id>".

Note: Playwright files are named *.test.ts (factory requirement); Playwright default testMatch picks them up. Config must set testDir to ./e2e.
