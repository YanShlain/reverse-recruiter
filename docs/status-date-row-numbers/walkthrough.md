## Solution: Status date column, Applied/Rejected styling and row numbers

**Approach:** The backend returns one new nullable field, `status_changed_at`, next to `progress_stage`. It is the date of the same latest `applications` row that gives the stage, read with a second window query (`latest_status_dates()`) that copies the stage query's ordering. The frontend adds a fixed `#` column to both tables, built from a `Map<job_id, index+1>` over the rows the server returned. It also adds a Pipeline-only sortable and filterable "Date" column (`14 Dec 2026`, browser local date). Applied loses bold and green, and Rejected becomes bold `#495057`. No new endpoint, table, column or dependency.

**Verification:** pytest 344 passed (gate round 1, `rounds/1/checks.md`). Of those, 15 were new in the red phase and cover the backend risks FM-1, FM-2, FM-3 and FM-12, plus the date examples and boundaries. The full Playwright suite on the merged branch had 83 passed (1.1m, from the orchestrator). The new spec `frontend/e2e/status-date-row-numbers.test.ts` covers the UI scenarios and FM-4..FM-11 and FM-13, and it runs in that suite. `npm run build` (`tsc -b`) passed. The smoke boot passed. Perf: `test_perf_pipeline_list_500_jobs_with_dates` asserts p95 < 300 ms at 500 jobs. It passed, but no p95 number was recorded, so none is claimed. Rounds: 1, with gate PASS and review PASS. No package step was run.

## Design decisions

| Decision | Chosen (path:line) | Alternatives | Trade-off | When it breaks |
|---|---|---|---|---|
| Where the date comes from | New sibling `latest_status_dates()` with the same `ROW_NUMBER() ... ORDER BY status_changed_at DESC, rowid DESC` window (`backend/infrastructure/sqlite/store.py:173-181`); `latest_stages()` is untouched | Change `latest_stages()` to return `(stage, date)`; join `applications` per row | Smaller diff and no signature change for existing callers. The cost is two copies of the ordering clause, so they can drift apart. A unit test guards this (`test_risk_fm1_...`). | The two queries run on two connections. A write landing between them could pair a stage with another row's date (review nit; accepted for a single-user tool). If the ordering is edited in only one place, FM-1 appears. |
| Date is read-time, never trusted from JSON | `_with_stage` assigns `dates.get(job.job_id)` unconditionally (`backend/services/pipeline_service.py:36`) | `if date:` guard, or store the date in `pipeline_jobs.json` | A JSON-only stage gives a null date, never a stale one (FM-2, invariant 24). | A job whose stage lives only in JSON shows "—" until the next stage write creates an `applications` row. |
| Search rows | Same override beside the stage, once per chunk (`backend/services/search_service.py:195-199`), field added to `JobRow` (`backend/api/models.py:40`, `backend/api/routers/search.py:40`) | Pipeline only | The field is on every row type the table can show. | It adds one window query per chunk (5 jobs), which is cheap but not free. |
| Status codes and API shape | Additive nullable `status_changed_at` (`backend/domain/entities.py:61,81`); no new status code or error format | A new endpoint for dates | Old clients ignore the field. | Not applicable. |
| Date text | `formatStatusDate`: `Date.parse`, local getters, a fixed English month array (`frontend/src/components/JobTable.tsx:88-93`) | `toLocaleDateString` | The output is the same on every browser (ICU gives "Sept"). Unparsable input gives "—" instead of a crash. | A date-only string without an offset would parse as UTC. The server always writes an offset, so this does not happen today. |
| Row numbers | `useMemo(new Map(rows.map((r,i) => [r.job_id, i+1])))` over the `rows` prop, before sort and filter (`JobTable.tsx:601`); the `#` header is a plain `th` (`:726`) and the cell reads the Map (`:807`) | Index in the displayed array | The number is fixed to the job, as the user asked, and the numbers close gaps by themselves when the array shrinks. O(N), memoized. | Duplicate `job_id`s collapse to the last index. 500 rows is nothing, but the Map is rebuilt on every `rows` change, including every refetch. |
| Date sort and filter | `firstDir: "desc"` on the column (`JobTable.tsx:279`) and `nextSort(..., firstDir)` (`:323-331`); the sort value is the parsed instant, so blanks sort last (`:274`) | Sort the formatted text | It sorts chronologically (the text would sort "10 Dec" before "9 Dec"). | `Date.parse` accepts only what the server writes; other formats become blanks. |
| Date only on Pipeline | `showDate` prop, default false (`JobTable.tsx:578,599`); `PipelinePage.tsx:38` passes it | Hide the column in CSS | The Search table never renders it, even if the shared saved order lists it (FM-10). | The saved column order is shared by both tables, so an order saved on one page carries a key the other page filters out. |
| Applied and Rejected look | `.status-applied` (400, inherit) and `.status-rejected` (700, `#495057`) (`frontend/src/index.css:192-200`), applied in `JobTable.tsx:249-253` | Inline styles | Same class convention as `.status-stage` and `.status-na`. | `.status-applied` uses `color: inherit`, so a global button color rule must not win. Playwright FM-13 checks the computed color. |

## What fails first at scale

The agreed load is a single user and up to 500 staged jobs (NFR-1, NFR-2). Nothing here is a bottleneck at that size. If the data grew, this is the order:

1. `GET /pipeline` reads the whole `pipeline_jobs.json` and runs two window queries over `applications` (`pipeline_service.py:43-48`). Its cost grows linearly with staged jobs. The target is p95 < 300 ms at 500 jobs. No measurement was recorded, so it is unknown how far above 500 it holds. Fix: merge the two queries into one `(stage, date)` query, which also removes the race noted above, then read from SQLite instead of the JSON file.
2. The browser render of the Pipeline table. It renders every row with no pagination, and the new `#` and Date cells add two more per row. The spec checks that 500 rows show within 3 s. Fix: row virtualization (for example `react-window`) or pagination.
3. SQLite write contention. Every stage change writes `applications` and JSON, and the "busy" case already returns 503 `storage_unavailable`. This is only a risk with several writers. Fix: WAL mode with a longer busy timeout, or a single writer queue.

## Frontend review

- Loading and errors: the Pipeline page shows "Loading…" and a `role="alert"` error from the query (`frontend/src/pages/PipelinePage.tsx:35-36`). This job added no async action and no new state. A stage change in the details panel invalidates the `pipeline` query (`PipelinePage.tsx:44`), so the Date cell refreshes on the next fetch.
- User feedback: bad or missing dates show "—" (`JobTable.tsx:84,90`). A sort click shows `aria-sort` and the filter button is named "Filter Date".
- Overcomplicated or off: `nextSort` and `Column` gained a `firstDir` option and a custom sort label wording. This is small but spreads a Date-only rule across generic code. The month array duplicates what `Intl` offers, by design. `JobTable.tsx` is now over 800 lines, which is a pre-existing problem this job made slightly worse.
- What I would simplify: nothing in this diff is wasteful. If the table is touched again, split the Date and `#` columns into their own small module. The date strings could also be formatted once per row instead of in `render`, `filterText` and the sort.

## Risks covered by tests

| FM | Failure mode | Test | Enforced in code |
|---|---|---|---|
| FM-1 | Stage and date from different rows | `tests/unit/test_sqlite_store.py::test_risk_fm1_stage_and_date_come_from_the_same_row`; `tests/integration/test_api_pipeline.py::test_api_stage_and_date_from_the_same_row_out_of_order` | `backend/infrastructure/sqlite/store.py:179-181` (same ORDER BY) |
| FM-2 | Stale or missing date for a JSON-only stage | `tests/unit/test_pipeline_service.py::test_risk_fm2_json_only_stage_has_a_null_date`; `test_api_json_only_stage_date_is_ignored` | `backend/services/pipeline_service.py:36` (unconditional assignment) |
| FM-3 | A re-set stage keeps the old date | `tests/unit/test_sqlite_store.py::test_risk_fm3_re_set_stage_moves_the_date_to_the_third_write`; `test_api_re_set_stage_moves_the_date` | `record_status` upsert, `store.py:155-157` |
| FM-4 | Unparsable or empty date breaks the table | e2e `status-date-row-numbers.test.ts` "FM-4" | `JobTable.tsx:89-90` |
| FM-5 | Local-date off-by-one | e2e "scenario 11 / FM-5" (Asia/Jerusalem) | `JobTable.tsx:91-92` |
| FM-6 | Numbers follow the display order | e2e "scenarios 16, 26 / FM-6" | `JobTable.tsx:601` |
| FM-7 | Search numbers not rebuilt, or rebuilt on a tab switch | e2e "scenario 6 / FM-7a", "scenario 21 / FM-7b" | numbers derived from the `rows` array (`JobTable.tsx:601`); no `SearchPage` change |
| FM-8 | A rejected drop leaves a gap | e2e "scenario 8 / FM-8" | same Map over the shrunk array |
| FM-9 | Saved column order breaks | e2e "scenario 14 / FM-9", "scenarios 5, 23 / FM-10 / FM-9" | `JobTable.tsx:599` and the existing `loadOrder` |
| FM-10 | The Date column leaks into Search | e2e "scenarios 5, 23 / FM-10 / FM-9" | `showDate` prop, `JobTable.tsx:578,599` |
| FM-11 | `#` is draggable or sortable | e2e "scenario 20 / FM-11" | plain `th`, `JobTable.tsx:726` |
| FM-12 | `GET /pipeline` slows with row count | `test_risk_fm12_fixed_number_of_queries`, `test_perf_pipeline_list_500_jobs_with_dates` | two fixed queries, `pipeline_service.py:43-48` |
| FM-13 | Status look regression | e2e "scenario 3 / FM-13" | `index.css:192-200`, `JobTable.tsx:249-253` |
| FM-14 | SQLite busy during the date read | existing busy-database test in `test_api_pipeline.py` (unchanged) | existing 503 `storage_unavailable` handling |

## How to present it

- Clarifying questions that mattered:
  - "Normal text" means neither bold nor green (answer: both).
  - Do row numbers follow the current sort and filter? (answer: no, they are fixed per job).
  - Is the Date column Pipeline only? (answer: yes.)
  - What does a job with no history show? (answer: "—".)
- Key insight: the date must come from the same row as the stage, so it needs the same window query and ordering, not a separate "latest date" lookup. The row number is a property of the server's array, not of the display.
- Example: a position has `applied` at 10 Dec and `screening` at 14 Dec. `GET /pipeline` returns `progress_stage: "screening"` and `status_changed_at: "2026-12-14T10:00:00+00:00"`, and the Pipeline Date cell reads `14 Dec 2026`. Sorting Company Z to A reorders the rows, and each keeps its number.
- Edge cases to call out:
  - A JSON-only stage gives a null date and "—".
  - A UTC late-evening time rolls to the next local day.
  - A bad date string shows "—" and sorts last.
  - A rejected drop on Search closes gaps in the numbers.
  - An old saved column order still loads.

## Likely follow-up questions

1. Why two queries instead of one? It keeps `latest_stages()` untouched and the diff small. The cost is a possible stage/date mismatch if a write lands between the two reads. For one user that is acceptable. The scaling fix is a single query returning both.
2. Why not renumber after a sort? The user asked for numbers fixed to each job. They derive from the server's array order, so they only change when that array changes (new search, refetch, rejected drop).
3. Why a fixed month array instead of `toLocaleDateString`? Output differs between browsers (ICU), and the format `14 Dec 2026` was specified exactly.
4. How does the date stay correct when a stage is re-set? `record_status` upserts on `UNIQUE(position_id, status)`, so re-setting `applied` moves that row's date. The latest row by date, then rowid, gives both the stage and the date.
5. What if `status_changed_at` is stored without a UTC offset? `Date.parse` would treat a date-only string as UTC and a date-time without offset as local. The server always writes an offset (`PipelineService._record`), so it does not occur, but the format is not validated on read.
6. How would this scale to many users or thousands of jobs? Move the pipeline off the JSON file into SQLite, merge the two window queries, paginate or virtualize the table, and add a `(position_id, status_changed_at)` index.
