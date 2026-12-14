Change request for the existing ReverseRecruiter repo (work in place; source branch `dev`, PRs target `dev`):

1. I want you to add one more column to the Pipeline page is Date, when the status is changed. Like when I applied to the specific position.
2. Applied status write in the normal text
3. Rejected font color change to dark grey.
4. Add in both table sequential number to rows.

Notes: "both tables" means the Search results table (`frontend/src/components/JobTable.tsx`) and the Pipeline table (`frontend/src/pages/PipelinePage.tsx`). The status date should come from the latest `applications` row's `status_changed_at` (`SqliteStore.latest_stages()` in `backend/infrastructure/sqlite/store.py`), which today returns only the stage. Clarify open questions with me before building (e.g. the date format, whether "normal text" means not bold and/or not green, whether the row number follows the current sort/filter).
