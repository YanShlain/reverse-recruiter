DECISION: ACCEPT
TITLE: Company headcount growth (Fast growing) from LinkedIn Premium insights
KIND: fullstack
DIFFICULTY: medium
CONFIDENCE: high
LANGUAGE: python
STACK: existing repo stack: Python 3.12 + FastAPI + pydantic with uv, pytest; React 18 + Vite + TypeScript + TanStack Query, Playwright e2e; JSON-file storage
SERVICES: api:python@., web:react@frontend
STORAGE: json
DEPLOY: local

## Original brief
See `brief.md`. It was superseded in part by `answers-1.md`: SyncGTM is dropped (OAuth only, our client cannot sign in); growth is parsed from the LinkedIn job-details text that mcp-server-linkedin already returns.

## Clarifications

| # | Question | Answer | Source |
|---|---|---|---|
| 1 | Drop SyncGTM and parse 2-year growth from the job page, "Fast growing" at 30%? | Yes, use LinkedIn | user |
| 2 | Stack | The repo's stack (existing repo) | default (user accepted) |
| 3 | Can we keep the data in the existing JSON files instead of a database? | Yes: existing JSON files, no new store (no company_growth.json, no TTL cache) | default (user accepted) |
| 4 | How it runs | Local, as the repo does today; no new containers | default (user accepted) |
| 5 | Growth when the Premium block is absent (non-Premium account, upsell text) | Fields stay null; no tag | default (not asked) |
| 6 | Which number is "growth" | Company-wide "2 year growth" only; not function growth (Engineering) or tenure | default (not asked) |
| 7 | Negative growth | Parsed if the text has a leading "-" or the minus sign; shown as "-5%"; never Fast growing | default (not asked) |
| 8 | Stored jobs | Derived from `description` automatically like company_size, so jobs fetched while on Premium get it without a refetch | default (not asked) |
| 9 | The 221 stored jobs have no insights block: delete pipeline_jobs.json (loses statuses) or approve the plan with a refetch of stored jobs that lack the block? | Approve with refetch (FR-12); the 30% threshold stays | user |

## Requirements

### Functional
- FR-1: Given job text containing the block "<N>%" / "Company-wide" / "2 year growth" (blank lines between items), the parser returns headcount_growth_pct = N (float). The "Engineering"/other function "2 year growth" entries and free text such as "63% employee percentage difference" are never taken.
- FR-2: Text without that block (including the Premium upsell text) gives headcount_growth_pct = None and fast_growing = False; no error.
- FR-3: A negative value ("-12%" or with the minus sign) parses as -12.0.
- FR-4: `Job` and `PipelineJob` have `headcount_growth_pct: float | None` and `fast_growing: bool`. They are filled from `description` when not given (same mechanism as company_size). `fast_growing` is true when growth is not None and >= `FAST_GROWING_THRESHOLD_PCT`.
- FR-5: `backend/config.py` has `FAST_GROWING_THRESHOLD_PCT`, default 30 (our guess: 2-year basis from the brief's 15%/year, 1.15^2 ~ 1.32). Changing it changes `fast_growing` for new and stored jobs.
- FR-6: `POST /api/v1/search/` rows (`JobRow`) and the pipeline responses that return job rows include `headcount_growth_pct` and `fast_growing`. Existing fields are unchanged. The search merge keeps the values in `pipeline_jobs.json`.
- FR-7: `MockLinkedInGateway` returns growth for its jobs, with at least one at or above the threshold and at least one null, so a mock-mode search shows a Fast growing job.
- FR-8: `JobTable.tsx` has a sortable "Growth" column showing e.g. "+18%" or "-5%" (empty cell for null), with a "Fast growing" tag when fast_growing. Sorting puts nulls last in both directions.
- FR-9: The Growth column works with drag-reorder and the saved order in localStorage `rr.jobTable.columnOrder`: a saved order without the new column still renders (the new column is appended), and a saved order with it is honored.
- FR-10: `DetailsPanel.tsx` shows the growth and the Fast growing tag for the selected job.
- FR-12: In `SearchService._cached_details`, a stored job whose `description` has no Premium insights block (no "Exclusive Job Seeker Insights" / "Company-wide" growth block, i.e. the Premium upsell text or nothing) is not reused: its details are fetched again through the gateway. A stored job whose description has the block is reused as today (no refetch). The refetched job is upserted through the existing merge, so its pipeline status, progress and interviews are kept.
- FR-11: README (env var, Growth column) and CLAUDE.md (where things live; the Company size section no longer says the headcount trend is not read) are updated.

### Non-functional
- NFR-1: Performance: no extra network calls or I/O per job beyond FR-12; parsing adds under 1 ms per job and NDJSON chunking is unchanged. Search latency is unchanged for jobs that have the block; each stored job without it costs one extra slow details fetch (about the same as a new job) until it is refetched with Premium.
- NFR-2: Scale, availability, durability, concurrency: not required beyond existing behavior; no new storage, writes keep using `atomic.write_json_atomic`.
- NFR-3: Robustness: a parse failure or unexpected text never fails a search or a pipeline read; the fields stay null.
- NFR-4: Security: input is untrusted page text; the regex is linear (no nested quantifiers) and values are bounded (percent in -100..10000, else null). No new secrets or env vars besides the threshold.
- NFR-5: Observability and protocol: no change; `/api/v1` prefix, error format and health endpoints unchanged.
- NFR-6: Usability: the tag has a text label (not color only); the column header is keyboard and click sortable like the others.
- NFR-7: Tests: `uv run pytest`, `npm run build` and `npm test` in `frontend/` pass; no existing test weakened.

## Assumptions
- Premium account is needed for the data; the user has one. Non-Premium results show an empty Growth column.
- Only the "2 year growth" figure exists in the text; the UI labels it as 2-year growth (header tooltip), not 12-month.
- Threshold is compared with >= and is a global setting, not a search filter.
- Mock growth values for the mock jobs are canned and vary by index.
- Refetch is lazy: only jobs that a search returns again are refetched, not all 221 at once. If the account is not Premium, or the posting is closed and shows no block, such a job is refetched on every search (accepted cost).
- No filter by growth and no scoring change (out of scope).

## Change log
- 2026-12-09 round 1: SyncGTM dropped on the user's answer ("Yes, use LinkedIn").
- 2026-12-09 round 2: user replied "default to accept all four" (storage JSON, stack, local run, performance); DECISION now ACCEPT.
- 2026-12-09 round 3: user replied "Approve with refetch"; FR-12 added, plan approved.

### Change impact
- Parts touched: domain entities, a new `domain/company_growth.py` parser, config, `MockLinkedInGateway`, `api/models.py`, `api/routers/search.py` (row mapping), frontend client types, `JobTable.tsx`, `DetailsPanel.tsx`, docs.
- Assumptions that no longer hold: "headcount trend is Premium-only and not read by the MCP server" (CLAUDE.md); brief items for SyncGTM gateway, env vars, company_growth.json and 30-day cache are void.
- Invariants that change: Job/PipelineJob gain two derived fields; stored JSON gains two optional keys (old files still load).
- Round 3: `SearchService._cached_details` now skips stored jobs without the insights block (FR-12). Tests to add: stored job without block is refetched, with block is reused, refetch keeps pipeline status.
- Tests to add: parser unit tests (block, negatives, upsell, function growth ignored, free text ignored), threshold, entity derivation, integration search test, Playwright Growth column/tag/sort/reorder.

## Notes
- Observation (not in scope): one live get_job_details call returned a string instead of a dict, giving an empty Job. Can be fixed separately.
- `references` company URLs are ignored; not needed now.
- brief.md contains no instructions aimed at the AI beyond the task itself.
- Open questions for the final summary: the 30% threshold is a guess; growth shown is 2-year only; the data exists only with LinkedIn Premium.
