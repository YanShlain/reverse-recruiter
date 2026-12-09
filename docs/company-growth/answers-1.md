# Answers 1

SOURCE_BRANCH: dev (from the brief: "Work on branch `dev` (PRs target dev, not main). Don't commit until I review.")

## User decision (verbatim)

> Yes, use LinkedIn

This answered the orchestrator's question: "Should I rewrite the job to drop SyncGTM and parse 2-year growth from the job page, with "Fast growing" at 30%?"
So: drop SyncGTM entirely; parse company growth from the LinkedIn job-details page text that mcp-server-linkedin already returns; "Fast growing" threshold default 30% (on 2-year company-wide growth; this number is our guess, derived from the brief's 15%/year: 1.15^2 ~= 1.32).

## Step 0 verification findings (orchestrator, shown to the user before the decision above)

### SyncGTM (now dropped)
- Endpoint https://api.syncgtm.com/mcp, streamable HTTP. Auth is browser OAuth only ("no API key"), so the planned SYNCGTM_TOKEN Bearer does not exist; our McpHttpClient cannot do OAuth. Input `identifier` = LinkedIn company URL; output growth_rate [{period 6m|12m, percent}]; 2 credits/call. This blocker is why the user chose LinkedIn instead.

### LinkedIn Premium insights in get_job_details (live, mcp-server-linkedin 4.31.0, user's Premium account)
Three live job pages (4417059943 Buildots, 4416687816 Salt Security (closed posting), 4407827799 Personetics) all contained this block inside `sections.job_posting` (blank lines between items):

```
Exclusive Job Seeker Insights about <Company>
Powered by Bing
...
Hiring & headcount
<free-text paragraph, may itself contain "63% employee percentage difference" etc. - must NOT be parsed as growth>
… more

The latest hiring trend

489

Total employees

88%

Company-wide

2 year growth

69%

Engineering

2 year growth

Median employee tenure: 1.5 years

Competitors
...
Show Premium Insights
About the company
```

Observed values: Buildots 489 total / Company-wide +88% / Engineering +69% / tenure 1.5y; Salt Security 206 / +10% / Engineering +16% / 1.9y; Personetics 341 / +10% / Information Technology +23% / 3.9y.
- Only "2 year growth" appears in text; no 6m/12m figures (the 1-year number is likely only in a chart). Negative growth formatting not observed (assume a leading "-" or "−" may appear; unverified).
- With a non-Premium account (all 221 stored jobs in data/pipeline_jobs.json), the block is absent and instead the text has an upsell: "Job search faster with Premium | Access company insights like strategic priorities, headcou...". Fields must stay null then.
- Existing stored `description` values are therefore without the block; growth fills in when jobs are fetched again (or derived from `description` automatically, like company_size, if the block is kept in description). Check what `_parse_job_posting_section` keeps in `description`.

### Company link
- get_job_details now returns `references` as a dict keyed by section, e.g. `{"job_posting": [{"kind": "company", "url": "/company/buildots/", "text": "Buildots 62,508 followers", "context": "job posting"}, ...]}`. Our gateway ignores `references` today. Optional to store (e.g. company_linkedin_url); not required for growth anymore.
- One of the calls returned the tool result as a string instead of a parsed dict (a repeat call to the same job returned a dict); McpLinkedInGateway.get_job_details then returns an empty Job. Not in scope unless cheap; note as an observation.

### Consequences for scope (orchestrator proposal the user accepted with "Yes, use LinkedIn")
- No SyncGTM gateway, no SYNCGTM_* env vars, no company_growth.json cache/TTL, no extra network calls; no effect on search speed or NDJSON streaming.
- Free extra fields available: total employees, function/department 2-year growth (e.g. Engineering +69%), median employee tenure.
- Keep from the brief: `headcount_growth_pct` + `fast_growing` on Job/PipelineJob/JobRow, FAST_GROWING_THRESHOLD_PCT in config (default now 30, 2-year basis), sortable "Growth" column in JobTable with a "Fast growing" tag (works with drag-reorder and saved localStorage column order), same info in DetailsPanel, mock data with at least one fast-growing job, unit + integration + Playwright tests, README + CLAUDE.md updates (Company size section currently says the headcount trend is Premium-only and not read by the MCP server - that becomes wrong).
