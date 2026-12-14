VERDICT: PASS

1. Contract: matches. `status_changed_at: str | None` on PipelineJob, Job and JobRow (models.py:40, search.py:40, entities.py); no new endpoint, error formats unchanged.
2. Hot path: GET /pipeline does 2 window queries (latest_stages + latest_status_dates) plus the job listing, fixed regardless of rows; search reads both once per chunk. Matches NFR-1. Frontend numbering is one memoized Map (JobTable.tsx:601).
3. Invariants under concurrency: the date is assigned unconditionally in `_with_stage` (null iff no applications row). Stage and date share the same ORDER BY, but they come from two separate queries on two connections, so a write landing between them could pair a stage with another row's date (invariant 25). It is a narrow race, the design chose it, and it is single-user; see Nits.
4. Trust boundaries: n/a beyond rendering. The date is server-written and rendered as React text, and unparsable input gives "—" (JobTable.tsx:88-93). No new input.
5. Protocol semantics: n/a, only an additive field.
6. UI states: no new async action. The Date column renders "—" for null or bad dates, and the row number is a plain cell. The existing loading and error states are unchanged. I did not open screenshots, because checks.md lists none and the Playwright run is the orchestrator's.
7. No test gaming: none seen. Production code has no test-only paths. The risk tests are in the existing test files, which is this repo's convention (no tests/builder). Skips in plan.md are listed as approved.
8. Failure modes: every FM-1 to FM-13 has a test (see tests.md map), and FM-14 is covered by the existing busy-database test. Code handles them where claimed. No DISPUTE.
9. Simplicity: the diff is tight. `firstDir` and `sortLabels` are small, justified options (newest first, "oldest → newest" wording) required by the design. The edits to existing e2e tests are only the `#`-column offsets.
10. Readability: good. Short comments sit at the invariants. CLAUDE.md gained a job section, in line with the repo's convention. Existing repo structure is preserved, with no moves or reformatting.

## Independent check
| What the brief or an answer asks | In requirements.md? | Met by the code? (path:line) |
|---|---|---|
| Pipeline Date column of the status change time (brief 1) | FR-1, FR-2 | Yes: store.py:173, pipeline_service.py:27-38, JobTable.tsx:269, PipelinePage.tsx:38 |
| Applied in normal text, not bold and not green (brief 2, answer 3) | FR-4 | Yes: index.css:192, JobTable.tsx:249 |
| Rejected dark grey #495057, still bold (brief 3, answer 4) | FR-5 | Yes: index.css:197 |
| Sequential numbers in both tables (brief 4) | FR-6, FR-7 | Yes: JobTable.tsx:601, 726, 807 |
| Date format `14 Dec 2026`, local time (answer 2) | FR-2 | Yes: JobTable.tsx:88-93 |
| Date column on Pipeline only (answer 1) | FR-2 | Yes: showDate prop, JobTable.tsx:599 |
| "—" for no history (answer 6) | FR-2 | Yes: JobTable.tsx:90 |
| Date sortable and filterable, newest first (answer 7) | FR-3 | Yes: firstDir "desc", JobTable.tsx:278, nextSort 323 |
| Numbers fixed per job, not renumbered by sort or filter (answer 5) | FR-6 | Yes: Map from `rows`, JobTable.tsx:601 |
| Rebuilt after each search (answers-3) | FR-6 | Yes: derived from the rows array, no SearchPage change |
| Rejected drop renumbers 1..N (answers-4) | FR-6 | Yes: derived from the shrunk array; Playwright FM-8 covers it |

## Builder claims
| Claim in a build file | True? (path:line) |
|---|---|
| FM-1/FM-3: same window and ordering as latest_stages | True: store.py:179-181 |
| FM-2: `_with_stage` assigns the date unconditionally | True: pipeline_service.py:35 |
| Search rows get the date beside the stage override | True: search_service.py:194-199, search.py:40 |
| Nulls sort last in both directions for Date | True: compareValues, JobTable.tsx:303-307 |
| `#` header has no draggable, sort or filter | True: JobTable.tsx:726 is a plain th |
| `latest_stages()` untouched | True: diff only adds a sibling |
| Existing e2e adjusted only for the `#` column, none weakened | True: the diffs are offset or filter changes only |
| 344 pytest pass | Consistent with checks.md |

## Critical logic to audit
1. backend/infrastructure/sqlite/store.py:173 - `latest_status_dates` repeats the window query of `latest_stages` with the same ORDER BY - check that both orderings stay identical; they are copy-pasted, not shared. Looks right today. The two calls run on separate connections, so a write between them could mismatch stage and date (the design accepts this).
2. backend/services/pipeline_service.py:35 - the date is assigned unconditionally, so a stale JSON value never leaks (FM-2) - explain why it must not be `if date:` - looks right.
3. frontend/src/components/JobTable.tsx:601 - the Map of job_id to index+1 is built from `rows` before sort and filter, so the numbers survive sort and filter - the candidate should say what happens with duplicate job_ids (the last index wins) - looks right.
4. frontend/src/components/JobTable.tsx:88 - `formatStatusDate` uses Date.parse, local getters and a fixed month array; NaN gives "—" (FM-4, FM-5) - looks right. A date-only string (no offset) would parse as UTC, but the server always writes an offset.
5. frontend/src/components/JobTable.tsx:323 - `nextSort` with `firstDir` - the cycle is desc, then asc, then cleared for Date; the default behavior for other columns is unchanged - looks right.

## Nits
- `_shown` (pipeline_service.py:39-44) and `list_pipeline` read stages and dates in two separate queries. One query returning (stage, date) would make invariant 25 hold under concurrency, but it would depart from the design.
- The `.status-applied` color is `inherit`. This is fine, but note that the button needs its own color rule overridden from the base `button` style. Playwright covers it.
