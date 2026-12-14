# ReverseRecruiter

Personal local tool to search LinkedIn jobs, apply manually via browser tabs, and track your application pipeline.

**Communication boundaries:** the **frontend** calls only the **backend** REST API (`/api/v1`). The **backend** is the only component that talks to **LinkedIn MCP**. The browser never opens MCP URLs.

## Quick start (local dev)

Requires [uv](https://docs.astral.sh/uv/).

### Backend

```bash
uv sync
```

Windows (PowerShell):

```powershell
$env:MOCK_MCP = "true"
$env:DATA_DIR = "data"
uv run uvicorn backend.main:app --reload --port 8000
```

macOS / Linux:

```bash
export MOCK_MCP=true DATA_DIR=data
uv run uvicorn backend.main:app --reload --port 8000
```

API: http://localhost:8000/api/v1/health

### Tests

```bash
uv sync --extra dev
uv run pytest              # all tests
uv run pytest tests/integration  # API integration only
```

Uses `MOCK_MCP=true` and an isolated per-test `DATA_DIR` (see `tests/conftest.py`).

### Frontend

```bash
cd frontend
npm install
npm run dev
```

UI: http://localhost:5173

UI tests (Playwright, mock mode; starts its own backend on :8000 and Vite on :5173, so stop any running dev servers first):

```bash
cd frontend
npm ci
npx playwright install chromium
npm test
```

Set `VITE_API_URL=http://localhost:8000/api/v1` if needed. The dev server proxies `/api` to the backend container hostname `backend:8000` when using Compose.

---

## LinkedIn MCP server (live data)

The backend is the only component that talks to the LinkedIn MCP server. Run the server on the host, where it uses your logged-in LinkedIn browser profile (`~/.linkedin-mcp/`, Windows: `%USERPROFILE%\.linkedin-mcp\`):

```powershell
# One-time login, opens a browser window
uvx mcp-server-linkedin@4.31.0 --login

# Server (keep this terminal open)
uvx mcp-server-linkedin@4.31.0 --transport streamable-http --host 127.0.0.1 --port 3001 --path /mcp
```

Version 4.31 or newer is needed: older releases return no job IDs from LinkedIn's redesigned job search. The old `stickerdaniel/linkedin-mcp-server` Docker image is no longer used; on Windows it can't start Chromium on a bind-mounted profile directory.

### Backend on the host (simplest)

```powershell
$env:MOCK_MCP = "false"
uv run uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
```

The default `MCP_BASE_URL` is `http://127.0.0.1:3001/mcp`.

### Speed

The MCP server drives one browser and handles one tool call at a time, so job details can't be fetched in parallel. A first search takes one to three minutes per page of about 25 jobs, so the default of 3 pages can take several minutes; the UI shows results in chunks as they arrive. Later searches are much faster: the profile is cached for 30 minutes, and job details already stored from an earlier search are reused instead of loaded again.

## Docker Compose (backend + frontend)

`docker-compose.yml` starts **backend** and **frontend**. The backend container reaches the host MCP server at `http://host.docker.internal:3001/mcp`.

**Mock mode (default, no live LinkedIn):**

```bash
docker compose up --build
```

**Live LinkedIn:** the MCP server rejects connections that don't come from loopback (HTTP 421) unless it listens on all interfaces with a bearer token. Put a random string of 32+ characters in a token file, then:

```bash
uvx mcp-server-linkedin@4.31.0 --transport streamable-http --host 0.0.0.0 --port 3001 --path /mcp --http-token-file ~/.linkedin-mcp/http-token
MOCK_MCP=false MCP_TOKEN=<token> docker compose up --build
```

| URL | Service |
|-----|---------|
| http://localhost:5173 | Frontend (browser → backend API only) |
| http://localhost:8000/api/v1 | Backend REST API |
| http://localhost:3001/mcp | MCP server on the host (backend only; not used by the UI) |

### Verify backend ↔ MCP

```bash
curl -s http://localhost:8000/api/v1/health
curl -s http://localhost:8000/api/v1/ready
curl -s -X POST http://localhost:8000/api/v1/session/ensure
```

With live MCP and a valid LinkedIn session, `/ready` returns `{"status":"ok","mcp":true}` and `/session/ensure` returns the profile (`headline`, `skills`, `experience_titles`, …). If `/ready` shows `"mcp":false`, check the backend logs for `MCP request failed` or `mcp_unavailable`.

Every inbound REST call is logged by backend request middleware (`API request` / `API response` lines). Outbound MCP calls are logged in `backend.infrastructure.linkedin_mcp.client`.

### Environment variables

| Variable | Default | Purpose |
|----------|---------|---------|
| `MOCK_MCP` | `true` in Compose | `false` → backend uses the real `McpLinkedInGateway` |
| `MCP_BASE_URL` | `http://127.0.0.1:3001/mcp` (Compose: `http://host.docker.internal:3001/mcp`) | MCP endpoint |
| `MCP_TOKEN` | empty | Bearer token, needed when the MCP server listens on a non-loopback host |
| `DATA_DIR` | `/app/data` | JSON persistence (`./data` volume) |
| `LOG_LEVEL` | `info` | Backend log level |
| `FAST_GROWING_THRESHOLD_PCT` | `30` | 2-year company-wide headcount growth (%) at or above which a job is tagged "Fast growing" |

The Growth column shows the company-wide 2-year headcount growth read from the LinkedIn Premium "Exclusive Job Seeker Insights" block of the job text; it is empty when the account has no Premium (those jobs are refetched on each search).

### Company growth ("Fast growing")

Design, walkthrough and progress: [docs/company-growth/](docs/company-growth/).

- **What it does:** each job row shows the company-wide 2-year headcount growth (e.g. `+88%`) with a "Fast growing" tag at or above `FAST_GROWING_THRESHOLD_PCT` (default 30). The number is parsed from the LinkedIn Premium "Exclusive Job Seeker Insights" block in the job text; without Premium the cell is empty. Stored jobs without that block are refetched when a search returns them (their status and interviews are kept).
- **Run:** nothing new; same commands as above. Optional: `FAST_GROWING_THRESHOLD_PCT=40`.
- **Use:** in mock mode, press Search; row 1001 shows `+88%` and the tag. Click the "Growth" header to sort (empty values stay last), drag it to move it, click a position to see "2-year growth" in the details panel. API: `headcount_growth_pct` and `fast_growing` on every job row and pipeline job.
- **Tests:** `uv run pytest` (`tests/unit/test_company_growth.py`, `test_growth_refetch.py`, `tests/integration/test_api_search.py`); in `frontend/`: `npm run build`, `npm test` (`e2e/growth-column.test.ts`).
- **Architecture:** parsing lives in `backend/domain/company_growth.py`; `fast_growing` is a computed field, so a threshold change applies to stored jobs without rewriting `pipeline_jobs.json`. No new service, store or endpoint.

### Progress stage as the Status column

Design, walkthrough and progress: [docs/progress-status-column/](docs/progress-status-column/).

- **What it does:** the Status column shows each job's latest progress stage (`applied`, `screening`, `interview`, `offer`, `hired`, `withdrawn`, `rejected`), or a grey bold "N/A" when it has none. Clicking it opens the details panel, where you set the stage. The Position text is now the LinkedIn link (new tab), and the URL column is gone. A `rejected` position never returns in search results but stays on the Pipeline page. The old lifecycle status, Apply, Review queue and Confirm are removed. The tab has a suitcase favicon.
- **Run:** nothing new. The first start migrates `data/reverse_recruiter.db` in place (rows kept).
- **Use:** in mock mode, press Search, click a row's "N/A" button, pick a stage in "Progress stage". Open "Pipeline" to see every job that has a stage in one table.
- **Tests:** `uv run pytest`; in `frontend/`: `npm run build`, `npm test` (`e2e/status-column.test.ts`, `position-link.test.ts`, `favicon.test.ts`).
- **Architecture:** the shown stage is the newest `applications` row per position (`SqliteStore.latest_stages()`), with the JSON `progress_stage` as fallback. `PATCH /pipeline/{job_id}` writes SQLite first, then JSON.

### Status date, Applied/Rejected look and row numbers

Design, walkthrough and progress: [docs/status-date-row-numbers/](docs/status-date-row-numbers/).

- **What it does:** the Pipeline table has a "Date" column (next to Status) showing when the job's stage was last set, as `14 Dec 2026` in your local time, or "—" when there is no history. It sorts (first click newest first) and has a filter list. "Applied" is shown in plain text, not bold or green; "Rejected" is bold dark grey. Both the Search and Pipeline tables start with a `#` column: each job keeps its number when you sort or filter, and numbers are rebuilt after each new search.
- **Run:** nothing new; same commands as above.
- **Use:** in mock mode, press Search, set a job's stage to "applied" in the details panel (click its Status button), then open "Pipeline" and click the "Date" header. API: `GET /pipeline`, `GET|PATCH /pipeline/{job_id}` and search rows now carry `status_changed_at` (ISO-8601, or `null` when the job has no stage row).
- **Tests:** `uv run pytest`; in `frontend/`: `npm run build`, `npm test` (`e2e/status-date-row-numbers.test.ts`).
- **Architecture:** `SqliteStore.latest_status_dates()` reads the date of the same latest `applications` row that gives the stage; no schema change. Row numbers are the index in the rows the server returned, computed in `JobTable.tsx`.

---

## REST API (`/api/v1`)

Base URL: `http://localhost:8000/api/v1`

All examples use `curl`. On Windows, use `curl.exe` in PowerShell or run from Git Bash. Replace `JOB_ID` and `EVENT_ID` with values from responses.

### Health

| Method | Path | Description |
|--------|------|-------------|
| GET | `/health` | Liveness (API process up) |
| GET | `/ready` | Readiness; includes MCP ping when not in mock mode |

```bash
curl -s http://localhost:8000/api/v1/health
curl -s http://localhost:8000/api/v1/ready
```

### Session

| Method | Path | Description |
|--------|------|-------------|
| POST | `/session/ensure` | LinkedIn session check via MCP `get_my_profile`; returns profile snapshot |

```bash
curl -s -X POST http://localhost:8000/api/v1/session/ensure
```

### Search

| Method | Path | Description |
|--------|------|-------------|
| POST | `/search/` | Run job search (~25 jobs per page, ranked; can stream in chunks) |
| GET | `/search/last` | The last search body, or `null` |

**Run search** — body fields mirror MCP `search_jobs` (see [docs/original_requirements.md](docs/original_requirements.md)):

```bash
curl -s -X POST http://localhost:8000/api/v1/search/ \
  -H "Content-Type: application/json" \
  -d "{\"keywords\":\"python developer\",\"location\":\"Remote\",\"easy_apply\":false}"
```

**Search filters** (design, walkthrough and progress: [docs/search-filters/](docs/search-filters/)). An omitted field gets its default; an explicit `null` means no restriction (except `max_pages`). Invalid values return 422.

| Field | Values | Default |
|-------|--------|---------|
| `max_days_old` | 1-365 or `null` | 7 |
| `min_match_score` | 0-100 or `null` | 60 |
| `work_type` | list of `"on-site"`, `"hybrid"`; `[]` or `null` = any | both |
| `max_pages` | 1-5 | 3 |

Every job on the requested pages is fetched (about 25 per page). Jobs hidden by the filters are still stored in the pipeline. Results are sorted newest first, then by match score.

**Location and LinkedIn's redesigned search.** That search ignores the location parameter (the MCP server reports `filters_dropped`). The backend then searches again with `in <location>` appended to the keywords (this also works with boolean `OR` / `NOT` strings), and keeps doing so until restart. The streamed `start` event then carries `"warnings": [...]`, which the UI shows above the results; other dropped filters are reported the same way. The plain JSON response has no warnings.

**Streamed results.** Send `Accept: application/x-ndjson` to `POST /search/` to get results in chunks while jobs are still being fetched (the UI does this). Each line is one JSON event: `{"type":"start","total":N}` (plus `"warnings"` when there are any), then `{"type":"chunk","jobs":[...],"processed":k,"total":N}` every 5 jobs (only the jobs that pass the filters), then `{"type":"done"}` or `{"type":"error","error":code,"message":...}`. Failures before the first line (expired session, MCP down, invalid filters) are normal HTTP errors. Without that header the response is the usual JSON list.

```bash
curl -N -X POST http://localhost:8000/api/v1/search/ \
  -H "Content-Type: application/json" -H "Accept: application/x-ndjson" \
  -d "{\"keywords\":\"engineer\"}"
```

```bash
curl -s -X POST http://localhost:8000/api/v1/search/ \
  -H "Content-Type: application/json" \
  -d "{\"keywords\":\"engineer\",\"max_days_old\":3,\"min_match_score\":0,\"work_type\":[\"hybrid\"],\"max_pages\":2}"
```

In the UI, the Search page has inputs for max age (days), min match score, on-site / hybrid checkboxes and pages, and opens filled with the last search.

**Last search.** `POST /search/` stores its (validated) body as the last search. `GET /search/last` returns it, or `null` when there is none:

```bash
curl -s http://localhost:8000/api/v1/search/last
```

`DATA_DIR/reverse_recruiter.db` (SQLite) holds the tables `positions` (every job a search retrieved), `applications` (one row per job and progress stage, with the date it was set), `excluded_companies`, `excluded_positions` and `last_search`.

### Exclusions

| Method | Path | Description |
|--------|------|-------------|
| POST | `/exclusions/companies` | Hide a company (case and surrounding spaces ignored) from this and future searches |
| POST | `/exclusions/positions` | Hide one job id from this and future searches |

Both return 200 with `"created": false` when already excluded, 422 for invalid input and 503 `storage_unavailable` when the database is locked.

```bash
curl -s -X POST http://localhost:8000/api/v1/exclusions/companies \
  -H "Content-Type: application/json" -d "{\"company\":\"Acme Corp\"}"

curl -s -X POST http://localhost:8000/api/v1/exclusions/positions \
  -H "Content-Type: application/json" \
  -d "{\"position_id\":\"1001\",\"company\":\"Acme Corp\",\"position\":\"Engineer\"}"
```

### Pipeline

There is no Apply or Confirm endpoint: a job is in the pipeline once it has a progress stage, and the Status column shows its latest stage.

| Method | Path | Description |
|--------|------|-------------|
| GET | `/pipeline` | List jobs that have a stage (latest stage wins), sorted by position |
| GET | `/pipeline/{job_id}` | Job details |
| PATCH | `/pipeline/{job_id}` | Set the progress stage (`{"progress_stage": ...}`); 503 `storage_unavailable` when SQLite is busy |
| POST | `/pipeline/{job_id}/interviews` | Add interview event |
| PATCH | `/pipeline/{job_id}/interviews/{event_id}` | Update interview |
| DELETE | `/pipeline/{job_id}/interviews/{event_id}` | Remove interview |

**List:**

```bash
curl -s "http://localhost:8000/api/v1/pipeline"
```

**Get / update job:**

```bash
curl -s http://localhost:8000/api/v1/pipeline/JOB_ID

curl -s -X PATCH http://localhost:8000/api/v1/pipeline/JOB_ID \
  -H "Content-Type: application/json" \
  -d "{\"progress_stage\":\"screening\"}"
```

Progress stages: `applied`, `screening`, `interview`, `offer`, `hired`, `withdrawn`, `rejected`. Any other value is a 422. A `rejected` position never appears in search results again (set another stage to bring it back). The first start after upgrading migrates `data/reverse_recruiter.db` in place (rows kept); copy `data/` first if you want a backup.

**Interviews:**

```bash
curl -s -X POST http://localhost:8000/api/v1/pipeline/JOB_ID/interviews \
  -H "Content-Type: application/json" \
  -d "{\"datetime\":\"2026-06-01T14:00:00Z\",\"with_whom\":\"Alex\",\"interview_type\":\"video\",\"notes\":\"Round 1\"}"

curl -s -X PATCH http://localhost:8000/api/v1/pipeline/JOB_ID/interviews/EVENT_ID \
  -H "Content-Type: application/json" \
  -d "{\"notes\":\"Rescheduled\"}"

curl -s -X DELETE http://localhost:8000/api/v1/pipeline/JOB_ID/interviews/EVENT_ID
```

Interview types: `phone`, `video`, `onsite`, `technical`, `behavioral`, `other`.

### Typical curl flow (mock mode)

```bash
curl -s http://localhost:8000/api/v1/health
curl -s -X POST http://localhost:8000/api/v1/search/ \
  -H "Content-Type: application/json" \
  -d "{\"keywords\":\"engineer\"}"
# Use a job_id from the JSON array, then:
curl -s -X PATCH http://localhost:8000/api/v1/pipeline/1001 \
  -H "Content-Type: application/json" \
  -d "{\"progress_stage\":\"applied\"}"
curl -s http://localhost:8000/api/v1/pipeline
```

### Errors

Failed requests return JSON such as `{"detail":{"error":"<code>","message":"<text>"}}`. Common codes: `mcp_unavailable` (503 on search/session), `session_expired` (401), `not_found` (404).

---

## Architecture

See [plan.md](plan.md) and [docs/original_requirements.md](docs/original_requirements.md).

- **Backend:** FastAPI, 3-tier (API → services → JSON/SQLite/MCP adapters), managed with **uv**
- **Frontend:** React + Vite + TypeScript
- **Data:** `data/pipeline_jobs.json` and `data/reverse_recruiter.db` (SQLite: positions, applications, exclusions, last search), gitignored

Jobs table, filters, exclusions and SQLite storage (job `jobs-table-sqlite`): design, walkthrough and progress are in [docs/jobs-table-sqlite/](docs/jobs-table-sqlite/). The results table has a filter row under the headers (text "contains", numeric min/max, in the browser), green/red highlights for Growth and Score, and "X" buttons that hide a company or a job now and in later searches. Run all tests with `uv run pytest` (repo root) and `npm test` (in `frontend/`, mock mode).
