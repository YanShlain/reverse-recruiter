Add a "company headcount growth" signal to ReverseRecruiter. It should work like LinkedIn's "Fast growing" badge and use SyncGTM's MCP tool `head_count_growth_rate` (docs: https://docs.syncgtm.com/mcp_server/tools/head_count_growth_rate).

Background
- The LinkedIn MCP server we use (mcp-server-linkedin) doesn't return LinkedIn's "Fast growing" badge or any headcount history. We only have `company_size` and `employees_on_linkedin`, parsed in `domain/company_size.py`.
- LinkedIn measures company growth by comparing the employee count now with the count one year earlier. Use the same idea: a % change over roughly 12 months.

Step 0: verify before you write any code (stop and ask me if something blocks you)
1. Read the SyncGTM docs: the MCP endpoint URL, transport (streamable HTTP or not), how to sign in (API key / Bearer token), the input arguments of `head_count_growth_rate` (it takes a LinkedIn company URL), the response format, rate limits and cost per call.
2. Check whether our hand-written client `backend/infrastructure/linkedin_mcp/client.py` can talk to SyncGTM unchanged. It already sends `MCP_TOKEN` as a Bearer token. If it can, reuse it with a second base URL and token. Don't write a new protocol client.
3. Check that we can get a LinkedIn company URL or slug for each job. If the job-details page text from mcp-server-linkedin doesn't include one, find another way (for example the company name) and tell me which one you chose.
I don't have a SyncGTM API key yet. Build everything against the mock and tell me which env vars I need to set.

What to build (follow the conventions in CLAUDE.md)
- Domain: a new `ICompanyGrowthGateway` Protocol in `backend/domain/gateways.py`, returning a small `CompanyGrowth` entity (growth_pct_12m: float | None, plus period/as-of fields if SyncGTM returns them). Add optional `headcount_growth_pct` and `fast_growing: bool` fields to `Job` / `PipelineJob`.
- Infrastructure: `backend/infrastructure/syncgtm/gateway.py` with a real gateway and a `MockCompanyGrowthGateway` that returns canned data.
- Config (`backend/config.py`): `SYNCGTM_MCP_URL`, `SYNCGTM_TOKEN`, `MOCK_SYNCGTM` (default true), `FAST_GROWING_THRESHOLD_PCT` (default 15; mention in your summary that this number is our guess). If the token is missing, turn growth off and keep everything else working.
- Wire the gateway in `backend/api/dependencies.py` and add it to `reset_dependencies()`.
- SearchService: after getting job details, look up growth once per company. Cache it per company in a new JSON store under DATA_DIR (`company_growth.json`, written via `atomic.write_json_atomic`) with a 30-day TTL, so each company is fetched at most once a month. This is a paid API: never call it twice for the same company in one search. A SyncGTM failure (timeout, quota, error) must not fail or slow down the search; log it and leave the fields null. Calls must not block the NDJSON chunk streaming.
- API: add the fields to `JobRow` in `backend/api/models.py`.
- Frontend: types in `frontend/src/api/client.ts`. In `JobTable.tsx`, add a sortable "Growth" column (e.g. "+18%"), with a "Fast growing" tag when it's over the threshold. Show the same in `DetailsPanel.tsx`. The column must work with the existing drag-reorder and the saved column order in localStorage.
- Tests: unit tests for the gateway response parsing, the cache TTL and the threshold, and that a failure leaves the fields empty. Integration test in `tests/integration/test_api_search.py`, plus a Playwright check in `frontend/e2e/` (mock mode) that the column renders. Don't weaken existing tests.
- Docs: update the README (env vars) and CLAUDE.md (where things live, Company size section).

Done when: `uv run pytest` passes, `npm run build` and `npm test` pass in `frontend/`, a mock-mode search shows the Growth column with a Fast growing tag on at least one mock job, and you give me a short list of open questions (pricing, threshold, company URL source).

Work on branch `dev` (PRs target dev, not main). Don't commit until I review.
