These answers were given by the user for an earlier run of this same brief (job jobs-table-storage, rejected only because of a service-layout error). They still apply.

SOURCE_BRANCH: dev
The job's feature branch is feature/jobs-table-sqlite, cut from dev.

Repo layout (the user approved restarting with this): the Python service is the repo root, not backend/. pyproject.toml, uv.lock and tests/ (tests/unit, tests/integration) are at the root, and backend/ is a package inside it. Use SERVICES: api:python@., web:react@frontend. Gate commands for the api service run from the repo root (e.g. `uv run pytest`).

Answers from the user (chosen one by one):

1. Company X: Hide now and later — store the company in the excluded table and filter it out of current and future search results.
2. Position X: Hide by position id — remove it from the current table and skip that exact position id in future searches.
3. Applications history: Row per status — key = position id + status; each new status adds a row with its date; repeating a status updates its date.
4. Filters: Shown rows only — filter the rows already in the table, in the browser.
5. Last search: Reload + drop old — fill the form with the last search when the page opens; delete the saved-search endpoints and ignore saved_searches.json.
6. Statuses: Progress stages only — applied, screening, interview, offer, hired, withdrawn.
7. positions.description: The position name, e.g. "Backend developer", etc.
8. Undo: No, out of scope.

N2: SQLite.
N1, N3–N9 (stack unchanged; durability: committed before response, survives restart; concurrency: one row per key under simultaneous writes; X writes p95 under 200 ms, job storing under 1 s per 100 jobs; single user under 50,000 positions; bound SQL parameters, no auth; existing request log + health/ready; runs locally and with docker compose up --build, DB file on the mounted data volume): Accept all as proposed.

Further answers:
- Confirmation dialog on X: No dialog.
- Migration of existing JSON data (pipeline_jobs.json) into SQLite: No migration.
