import type { Page, Route } from "@playwright/test";
import { expect, test } from "./fixtures";

// search-keep-results: switching between the Search and Pipeline tabs keeps the search form,
// the results and a running search; positions set to "rejected" leave the kept results.
//
// The e2e backend keeps one DATA_DIR for the whole run, so every row is stubbed (ids "kr-*",
// never in mock data) and every search and pipeline call is answered by a route.

type Row = Record<string, unknown> & { job_id: string; company: string; position: string };

const stubRow = (job_id: string, extra: Record<string, unknown> = {}): Row => ({
  job_id,
  company: `Keep Co ${job_id}`,
  position: `Keep Role ${job_id}`,
  published: "2 hours ago",
  applicant_count: "47 applicants",
  company_size: null,
  employees_on_linkedin: 100,
  headcount_growth_pct: null,
  fast_growing: false,
  match_score: 80,
  location: "Tel Aviv",
  work_type: "Hybrid",
  salary: "—",
  url: `https://www.linkedin.com/jobs/view/${job_id}/`,
  progress_stage: null,
  already_applied: null,
  top_applicant: null,
  ...extra,
});

const SEARCH_URL = /\/api\/v1\/search\/?$/;
const rows = (page: Page) => page.getByTestId("results-table").locator("tbody tr");
const rowWith = (page: Page, text: string) => rows(page).filter({ hasText: text });
const nav = (page: Page, name: "Search" | "Pipeline") =>
  page.locator("header nav").getByRole("link", { name, exact: true }).click();

const ndjson = (jobs: Row[]) =>
  [
    { type: "start", total: jobs.length },
    { type: "chunk", jobs, processed: jobs.length, total: jobs.length },
    { type: "done", total: jobs.length },
  ]
    .map((l) => JSON.stringify(l))
    .join("\n") + "\n";

/** Stub GET|PATCH /pipeline/<id> and GET /pipeline for `jobs`, keeping stages in memory. */
async function stubPipeline(page: Page, jobs: Row[]) {
  const byId = new Map<string, Row>(jobs.map((j) => [j.job_id, { ...j, interviews: [] }]));
  await page.route(/\/api\/v1\/pipeline\/([^/?]+)$/, async (route: Route) => {
    const id = decodeURIComponent(new URL(route.request().url()).pathname.split("/").pop()!);
    const job = byId.get(id);
    if (!job) return route.fulfill({ status: 404, contentType: "application/json", body: "{}" });
    if (route.request().method() === "PATCH") {
      const body = route.request().postDataJSON();
      if (body.progress_stage) job.progress_stage = body.progress_stage;
    }
    await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(job) });
  });
  await page.route(/\/api\/v1\/pipeline(\?.*)?$/, async (route: Route) => {
    if (route.request().method() !== "GET") return route.fallback();
    const staged = [...byId.values()].filter((j) => j.progress_stage);
    await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(staged) });
  });
}

test.beforeEach(async ({ page }) => {
  await page.goto("/");
  await page.evaluate(() => localStorage.clear());
  await page.reload();
});

test("results and the search form survive a switch to Pipeline and back", async ({ page }) => {
  const jobs = [stubRow("kr-1a"), stubRow("kr-1b")];
  await stubPipeline(page, []);
  await page.route(SEARCH_URL, (route) =>
    route.request().method() === "POST"
      ? route.fulfill({ status: 200, contentType: "application/x-ndjson", body: ndjson(jobs) })
      : route.fallback()
  );

  await page.getByTestId("search-keywords").fill("Kept keywords");
  await page.getByTestId("search-button").click();
  await expect(rows(page)).toHaveCount(2);
  await expect(page.getByTestId("results-count")).toHaveText("Total results: 2");

  await nav(page, "Pipeline");
  await expect(page.getByRole("heading", { name: "Pipeline", exact: true })).toBeVisible();
  await nav(page, "Search");

  await expect(page.getByRole("heading", { name: "Search", exact: true })).toBeVisible();
  await expect(rows(page)).toHaveCount(2);
  await expect(rowWith(page, "Keep Role kr-1a")).toHaveCount(1);
  await expect(rowWith(page, "Keep Role kr-1b")).toHaveCount(1);
  await expect(page.getByTestId("results-count")).toHaveText("Total results: 2");
  await expect(page.getByTestId("search-keywords")).toHaveValue("Kept keywords");
  await expect(page.getByTestId("search-elapsed")).toContainText("Search took");
});

test("a running search keeps running on the Pipeline page and its results are there on return", async ({
  page,
}) => {
  const jobs = [stubRow("kr-2a"), stubRow("kr-2b"), stubRow("kr-2c")];
  await stubPipeline(page, []);
  let release!: () => void;
  const held = new Promise<void>((r) => (release = r));
  let answered = false;
  await page.route(SEARCH_URL, async (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    await held;
    try {
      await route.fulfill({ status: 200, contentType: "application/x-ndjson", body: ndjson(jobs) });
      answered = true;
    } catch {
      answered = false; // the request was aborted, so it can no longer be answered
    }
  });
  const failed: string[] = [];
  page.on("requestfailed", (r) => {
    if (SEARCH_URL.test(new URL(r.url()).pathname)) failed.push(r.url());
  });

  await page.getByTestId("search-button").click();
  await expect(page.getByTestId("stop-button")).toBeVisible();

  await nav(page, "Pipeline");
  await expect(page.getByRole("heading", { name: "Pipeline", exact: true })).toBeVisible();
  release();
  await expect.poll(() => answered).toBe(true);

  await nav(page, "Search");
  await expect(rows(page)).toHaveCount(3);
  await expect(page.getByTestId("stop-button")).toHaveCount(0);
  await expect(page.getByTestId("search-button")).toBeEnabled();
  await expect(page.getByTestId("search-elapsed")).toContainText("Search took");
  await expect(page.getByTestId("search-stopped")).toHaveCount(0);
  expect(failed).toEqual([]);
});

test("a job set to Rejected on the Pipeline page leaves the kept results; other stage changes show", async ({
  page,
}) => {
  const jobs = [
    stubRow("kr-3a", { progress_stage: "applied" }),
    stubRow("kr-3b", { progress_stage: "screening" }),
    stubRow("kr-3c", { progress_stage: null }),
  ];
  await stubPipeline(page, jobs);
  await page.route(SEARCH_URL, (route) =>
    route.request().method() === "POST"
      ? route.fulfill({ status: 200, contentType: "application/x-ndjson", body: ndjson(jobs) })
      : route.fallback()
  );
  await page.getByTestId("search-button").click();
  await expect(rows(page)).toHaveCount(3);

  await nav(page, "Pipeline");
  await expect(rows(page)).toHaveCount(2);
  await rowWith(page, "Keep Role kr-3a").getByTestId("status-button").click();
  await page.getByTestId("details-progress").selectOption("rejected");
  await expect(rowWith(page, "Keep Role kr-3a").getByTestId("status-button")).toHaveText("Rejected");
  await rowWith(page, "Keep Role kr-3b").getByTestId("status-button").click();
  await page.getByTestId("details-progress").selectOption("interview");
  await expect(rowWith(page, "Keep Role kr-3b").getByTestId("status-button")).toHaveText("Interview");

  await nav(page, "Search");
  await expect(rows(page)).toHaveCount(2);
  await expect(rowWith(page, "Keep Role kr-3a")).toHaveCount(0);
  await expect(rowWith(page, "Keep Role kr-3b").getByTestId("status-button")).toHaveText("Interview");
  await expect(rowWith(page, "Keep Role kr-3c").getByTestId("status-button")).toHaveText("N/A");
  await expect(page.getByTestId("results-count")).toHaveText("Total results: 2");
});
