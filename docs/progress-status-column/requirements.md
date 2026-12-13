DECISION: ACCEPT
TITLE: Progress stage as the Status column, position link, favicon
KIND: fullstack
DIFFICULTY: medium
CONFIDENCE: high
LANGUAGE: python
STACK: Existing repo stack: Python 3.12 + FastAPI + pydantic (uv, pytest), React 18 + TypeScript + Vite (Playwright e2e), SQLite + JSON files as already used
SERVICES: backend:python@., frontend:react@frontend
STORAGE: sqlite
DEPLOY: local

## Original brief
See `brief.md` in this folder (not copied).

## Clarifications

| # | Question | Answer | Source |
|---|---|---|---|
| 1 | Stack | The repo's own stack (see STACK) | default (not asked; the repo decides) |
| 2 | Storage | Keep what the repo uses: SQLite `applications` table for stages, JSON `pipeline_jobs.json` for pipeline jobs. No change of storage | default (not asked) |
| 3 | How it runs | Locally as today (`uv run uvicorn`, `npm run dev`); docker-compose stays as is | default (not asked) |
| 4 | Remove `LifecycleState` from backend and API, or only from the Status column? | Remove it from the backend and the API | user (answers-2) |
| 5 | Status cell for a job with no stage | Shows "N/A", bold and greyed out, and is clickable | user (answers-2) |
| 6 | Rejected is final? | A position with stage `rejected` is not shown again in search results | user (answers-2) |
| 7 | Keep the lifecycle Status dropdown in the details panel? | No, only the progress stage | user (answers-2) |
| 8 | Icon | A simple SVG suitcase, `favicon.svg` | user (answers-2) |
| 9 | Apply button (Search "Apply (N)", Pipeline "Re-open URLs", `POST /apply`) | Remove it | user (answers-3) |
| 10 | Review queue and Pipeline page | Pipeline page = one table of every job that has a progress stage, from all searches. Remove the In progress / Applied / Skipped sub-tabs, the Review queue bar, its top-menu link and `POST /pipeline/confirm` | user (answers-3) |
| 11 | Skip action and Apply dimming | Both go away (Skipped existed only for Confirm skipped; Apply is removed). Hiding jobs stays with the X exclusions | user (answers-3) |
| 12 | Rejected jobs on the Pipeline page | Show them, with Status "rejected"; they never return in search results | user (answers-3) |
| 13 | Existing data (3 jobs with a stage, 1 with old lifecycle `in_progress`) | Drop the old lifecycle field; keep the 3 stages as they are | user (answers-3) |

## Requirements

### Functional
- FR-1: Every frontend page shows a favicon: `<link rel="icon" type="image/svg+xml" href="/favicon.svg">` in `frontend/index.html`, file `frontend/public/favicon.svg` (simple suitcase).
- FR-2: `ProgressStage` gains `REJECTED = "rejected"`. `PATCH /pipeline/{job_id}` with `progress_stage: "rejected"` is accepted, recorded in `applications` (its CHECK list gains `rejected`; an existing database is migrated, rows kept) and offered in the details panel's Progress dropdown.
- FR-3: `LifecycleState`, `lifecycle_status`, `FINISHED_STATES` and the `submitted` alias are removed from the backend and the API (`PipelineJob`, `JobRow`, `PATCH` body, the `rejected` flag, the `lifecycle` list filter).
- FR-4: The results table's Status column shows the job's most recent progress stage (latest `status_changed_at` in `applications` for that position). With no stage it shows "N/A", bold and grey, and the cell is clickable.
- FR-5: The Status column still sorts and filters (checkbox list of the shown values, "N/A" included).
- FR-6: The Position cell text is a link to the job's LinkedIn URL, opening in a new tab (`target=_blank`, `rel=noreferrer`, only `http(s)` URLs).
- FR-7: The URL column is removed. A saved `localStorage` column order that mentions `url` keeps working (unknown keys are dropped).
- FR-8: Clicking a Status cell (including "N/A") opens the details panel for that row. Clicking the Position text no longer opens it.
- FR-9: The details panel no longer has the lifecycle Status dropdown; the Progress dropdown stays and gains `rejected`.
- FR-10: A position whose latest stage is `rejected` is not returned or shown in search results. It stays visible on the Pipeline page with Status "rejected".
- FR-11: The Apply feature is removed: the Search page "Apply (N)" button, the Pipeline "Re-open URLs" button, `POST /apply` and the frontend tab-opening helper that only served it.
- FR-12: The Pipeline page is one table of every job that has a progress stage (from all searches), with the same Status column behavior (FR-4, FR-8). The sub-tabs, the Review queue bar, the Review queue top-menu link and `POST /pipeline/confirm` are removed. The skip action is removed.
- FR-13: Existing data opens without migration steps for the user: the old `lifecycle_status` in `pipeline_jobs.json` is ignored and dropped on the next write; the 3 existing stages are kept.

### Non-functional
- NFR-1: Performance, scale, availability, security, observability: not required beyond current behavior (single-user local tool). The table still renders 100 rows without visible delay.
- NFR-2: Durability: an existing `reverse_recruiter.db` and `pipeline_jobs.json` open without data loss or errors after the change (the `applications` CHECK is migrated, 0 rows lost).
- NFR-3: Existing tests keep passing except those asserting removed behavior (lifecycle, Apply, confirm, skipped, URL column, position click opens the panel), which are updated or removed, not weakened.
- NFR-4: Usability: Status cell and Position link are keyboard reachable (a button or link).
- NFR-5: Security: only `http(s)` URLs become links; links use `rel=noreferrer`.

## Assumptions
- "positions table" in the brief means the SQLite `applications` table (stage history per position).
- "Most recent" means the latest `status_changed_at` of that position's rows.
- A job gets a stage only through the details panel Progress dropdown (`PATCH /pipeline/{job_id}`); nothing sets one automatically any more.
- No new dependency; the icon is a static file in `frontend/public/`.

## Change log
None.

## Notes
- Rounds 2 and 3 resolved all open questions; no blocking topic remains.
- `answers-1.md` holds only `SOURCE_BRANCH: dev`.
