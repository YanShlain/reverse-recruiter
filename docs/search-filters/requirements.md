DECISION: ACCEPT
TITLE: Search filters (text, location, published age, min match score, work type, max pages)
KIND: fullstack
DIFFICULTY: medium
CONFIDENCE: high
LANGUAGE: python
STACK: existing repo: FastAPI + pydantic (uv, pytest) backend, React 18 + Vite + TypeScript + TanStack Query frontend, JSON-file stores, LinkedIn MCP server; Playwright for UI tests (requested by the user)
SERVICES: api:python@., web:react@frontend
STORAGE: json
DEPLOY: docker
DEPLOY_NOTE: existing docker compose (backend + frontend); no change planned

## Original brief
See `brief.md`.

## Clarifications

| # | Question | Answer | Source |
|---|---|---|---|
| 1 | Stack | Existing repo stack (FastAPI, React/Vite, JSON stores); factory default not applied | default (not asked) |
| 2 | Can we keep the existing JSON-file storage (data/*.json) instead of a database? | "yes, you can." (answers-2.md); no new storage needed | user |
| 3 | Published age in days: how should it work? | "past week": default of 7 days, which maps to LinkedIn's past-week bucket | user |
| 4 | Work type values | "both on-site and hybrid": the selector offers on-site and hybrid, selectable together (multi-select), both on by default. Remote is not offered | user (reading confirmed in answers-2.md) |
| 5 | Minimal match score | "60": default value 60 (0-100 scale). The reply came against the question about hidden vs stored, so I read 60 as the default value | user (reading confirmed in answers-2.md) |
| 6 | Hidden vs stored below min score | Hidden from results only; still stored in the pipeline as today (confirmed with "yes" to the readings in answers-2.md) | user |
| 7 | Max pages upper bound 5 acceptable | Yes; 1 to 5, default 1 | user |
| 8 | Process: sub-agents and git worktrees to cut build time, merge everything into `dev`, run integration tests, use Playwright for UI tests | As stated | user |
| 9 | Sort order of results | "sort in according to the publish age, the new first than according to the match_score in the descending order": newest published first, then match score descending (answers-3.md) | user |
| 10 | Jobs with unparsable published age in the sort | Sort after jobs with a known age | default (not asked) |

## Requirements

Functional (search page UI, `POST /api/v1/search`, saved searches):
1. Search text: existing `keywords` (already in UI and API).
2. Location: existing `location` (already in UI and API).
3. Published age in days: new numeric input, default 7. The backend sends the smallest LinkedIn bucket covering it (past 24 hours, week, month) and then drops jobs whose parsed "published" text (e.g. "2 days ago") is older than N days. Jobs with unparsable age are kept.
4. Minimal match score: new numeric input, 0-100, default 60. Jobs scored below it are dropped from the returned results after scoring; they are still stored in the pipeline as today.
5. Work type: new multi-select with on-site and hybrid, both selected by default. Selecting both must return jobs of either type.
6. Max pages: new numeric input replacing the hard-coded `max_pages: 1`, range 1-5, default 1.
7. All new filters are saved with "Save search" and applied when a saved search is re-run. Saved searches created before this change still load and run (new fields fall back to defaults).
8. A cleared days or min score field means no restriction on that filter.

9a. Sort order of search results: newest published first (by the parsed age of the "published" text), then match score descending within the same age. Jobs with unparsable age sort after those with a known age (default, not asked). Requested by the user in answers-3.md. Replaces the current score-only sort in `SearchService`.

Non-functional:
9. API validation: days >= 1, min score 0-100, max_pages 1-5, work_type values only from the fixed list (on-site, hybrid); invalid values give HTTP 422. Only validated typed values are forwarded to the MCP server.
10. Higher max_pages means a slower search (MCP serves one call at a time; 1-3 minutes for a first 25-job search). The 25-job cap per search stays.
11. Tests: unit tests for filter logic and API validation; integration tests through `client` including a saved-search round trip; Playwright tests for the search page UI (run against mock mode, `MOCK_MCP=true`); `npm run build` passes.
12. Delivery: work split across sub-agents in git worktrees, all merged into `dev`, then the full test suite and integration tests run on `dev`.

## Assumptions
- Single user, local tool; no new auth or load targets.
- Work type "both on-site and hybrid" means a multi-select offering those two values (no remote, no "any" option); with both selected, the default is effectively on-site or hybrid.
- 60 is the default min match score, not a hard-coded rule; the user can change or clear it.
- Days default 7 follows "past week".
- If the MCP `search_jobs` tool accepts only one work type per call, the backend will either run it unfiltered and post-filter on the job's parsed work type, or pick per-call as the schema allows; the exact accepted `date_posted` and `work_type` values are confirmed at build time (`scripts/mcp_list_search_tool.py`). The user-visible behavior stays as in requirement 5.
- Playwright is added in `frontend/` (`@playwright/test`), running against the mock-mode backend; no new CI.

## Questions
None.

## Change log
None.

## Notes
- The repo already has `SearchRequest` fields `location`, `date_posted`, `work_type`, `max_pages`; the work is validation, days and min-score filtering, and UI inputs.
- The process instructions in answers-1.md (sub-agents, worktrees, merge to `dev`, integration tests) are treated as the user's own requests, not injected text.
- Existing untracked files (`factory/`, `scripts/search_result.json`, etc.) are left untouched.
- The answer "60" did not match its question (hidden vs stored); I interpreted it as the default min score. The user confirmed these readings and the JSON storage with "yes, you can." in answers-2.md.
