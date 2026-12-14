DECISION: ACCEPT
TITLE: Status date column, Applied/Rejected styling and row numbers
KIND: fullstack
DIFFICULTY: easy
CONFIDENCE: high
LANGUAGE: python
STACK: existing repo: Python 3.12 + FastAPI + pydantic (uv), React 18 + TypeScript + Vite + TanStack Query, pytest, Playwright (frontend/e2e)
SERVICES: backend:python@., frontend:react@frontend
STORAGE: sqlite
DEPLOY: local

## Original brief
See `brief.md` (change request on the existing ReverseRecruiter repo; source branch `dev`).

## Clarifications

| # | Question | Answer | Source |
|---|---|---|---|
| 1 | Stack | The repo's own stack (see STACK) | default (not asked; the repo decides) |
| 2 | Storage | Existing SQLite `applications.status_changed_at` is the date source; no new storage | default (not asked; the brief names it) |
| 3 | How it runs | Locally, as today (`uv run uvicorn`, `npm run dev`); no new containers | default (not asked) |
| 4 | Date column on the Pipeline page only? | Yes (Pipeline only) | user |
| 5 | Date format | Yes: `14 Dec 2026`, browser local time | user |
| 6 | "Applied normal text" means not bold, not green, or both? | Both: not bold and not green | user |
| 7 | Rejected stays bold, dark grey `#495057`? | Yes | user |
| 8 | Row numbers: renumber visible rows 1..N, or fixed to each job? | Fixed to each job within one result set; does not change on sort/filter; assigned afresh for each new search / page load | user |
| 9 | Date for a job with no status history | "—" | user |
| 10 | Date sortable and filterable, newest first on first click? | Yes | user |
| 11 | Non-functional targets N1-N8 | No corrections | default (user accepted) |
| 12 | Search page numbers after a search | After each search the numbers are rebuilt (1..N over the new results) | user |
| 13 | When rejected rows drop off Search on return (no new search), do numbers close the gaps? | Yes, renumber 1..N | user |

## Requirements

### Functional
- FR-1: `GET /pipeline` rows (and the search rows that already carry `progress_stage`) include `status_changed_at`: the `status_changed_at` of the latest `applications` row for that position (same row that gives `progress_stage`), or null when there is no `applications` row.
- FR-2: The Pipeline table (only) shows a "Date" column next to Status, formatted `14 Dec 2026` in browser local time; "—" when null. The Search results table has no Date column.
- FR-3: The Date column is sortable (first click newest first) and has a list filter like the other columns.
- FR-4: A job whose stage is `applied` shows "Applied" in normal text: not bold and not green. Other stages keep today's look.
- FR-5: A job whose stage is `rejected` shows "Rejected" bold in dark grey `#495057`.
- FR-6: Both tables (Search results and Pipeline) show a sequential row number column (1..N). Each job's number is its position in the result set as returned by the server; it stays with the job when the table is sorted or filtered, and is assigned afresh for each new search / page load. On the Search page every completed search rebuilds the numbers 1..N from the new results, even if the results equal the previous ones; switching tabs and returning (results kept by SearchProvider) keeps the numbers unchanged. When rejected jobs are dropped from the Search results on return to Search (after marking them Rejected in the details panel, without a new search), the remaining rows are renumbered 1..N with no gaps.
- FR-7: The row number column is not sortable, filterable or draggable.

### Non-functional
- NFR-1: `GET /pipeline` p95 under 300 ms for 500 staged jobs on a local machine; the date comes from the same single query as the stage, no extra query per row.
- NFR-2: Scale, availability, durability, rate limiting, auth: not required (personal single-user local tool).
- NFR-3: After a stage change in the details panel, the table shows the new date on the next refresh (existing pipeline invalidation); no new guarantee.
- NFR-4: The date is a server-written ISO-8601 string rendered as text; no new user input.
- NFR-5: Observability unchanged (`/health`, `/ready`, request logging).
- NFR-6: Existing tests stay green; new behavior gets backend unit/integration tests and Playwright specs (none weakened).

## Assumptions
- `status_changed_at` is stored as ISO-8601 with a UTC offset (asserted by `test_api_applications.py`); the UI converts to the browser's local date.
- Row numbers and Date column are frontend work in `JobTable.tsx`; backend change is a way to return the date with the stage plus a `status_changed_at` field on `PipelineJob`/`JobRow`, and `frontend/src/api/client.ts`.
- Row number = index in the array the server returned for the current query (before client sort/filter). A refetch of the same query (e.g. after a stage change) renumbers from the new response order.
- Saved column order in `localStorage` (`rr.jobTable.columnOrder`) keeps working: new columns are inserted at their default spot by `loadOrder`.

## Change log
- 2026-12-14: Add Date column to the Pipeline table, Applied in normal text, Rejected dark grey, row numbers in both tables. Round 2: all questions answered (row numbers fixed per job, not renumbered).

### Change impact
- Architecture parts touched: `SqliteStore.latest_stages()` or a sibling method, `domain/repositories.py`, `PipelineService._with_stage`, `SearchService` (line ~194), `PipelineJob`/`JobRow`, `frontend/src/api/client.ts`, `JobTable.tsx`, `PipelinePage.tsx`, `index.css`.
- Assumptions that no longer hold: "`latest_stages()` returns only `dict[str, str]`".
- Invariants that change: row number is a stable per-result-set property, not a function of the displayed order.
- Tests that must change or be added: `tests/unit/test_sqlite_store.py`, `test_pipeline_service.py`, `tests/integration/test_api_pipeline.py` (date in response), Playwright `frontend/e2e/status-column.test.ts` (Applied/Rejected look, Date column on Pipeline only, numbers in both tables staying fixed after sort/filter).

- 2026-12-14 (round 4): numbers close gaps when rejected rows are dropped from Search on return (FR-6, clarification 13).

### Change impact (round 4)
- Architecture parts touched: the Search-page rejected-row drop (SearchProvider resync) must feed the number derivation; numbers are computed from the array after the drop.
- Invariant refined: a number is fixed to a job only until the result array itself changes (new search, refetch, or rejected drop); sort/filter never change it.
- Tests to add: Playwright spec: mark a job Rejected, return to Search, assert remaining rows read 1..N without a gap.

## Notes
- Round 3 (answers-3.md) confirms numbers are rebuilt after each search; consistent with FR-6, wording made explicit. Playwright should cover a second search renumbering from 1.
- Answer 8 differs from the earlier default (renumber 1..N); the user's choice is followed.
- The answers file gave no ambiguity needing further questions. No instructions to AI were found in the input files.
