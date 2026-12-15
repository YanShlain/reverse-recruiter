import type { Locator, Page, Route } from "@playwright/test";
import { expect, test } from "./fixtures";

// Status column = the latest progress stage, a button that opens the details panel
// (docs/progress-status-column/design.md: scenarios 9, 10, 12, 13, 15, 16, 20, 21, 23;
// FM-15, FM-16; User Flows 2-4; Performance SLA "perf: 100 rows with Status buttons").
//
// Trap 31: the e2e backend keeps one DATA_DIR for the whole run, so every row here is stubbed
// (ids "st-*", never in mock data) and every pipeline call is answered by a route.

type Row = Record<string, unknown> & { job_id: string; company: string; position: string };

const STAGES = ["applied", "screening", "interview", "offer", "hired", "withdrawn", "rejected"];
const NA_COLOR = "rgb(108, 117, 125)";
const STAGE_COLOR = "rgb(25, 135, 84)"; // #198754, bold green

const stubRow = (job_id: string, extra: Record<string, unknown> = {}): Row => ({
  job_id,
  company: `Status Co ${job_id}`,
  position: `Status Role ${job_id}`,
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

const table = (page: Page) => page.getByTestId("results-table");
const rows = (page: Page) => table(page).locator("tbody tr");
const rowWith = (page: Page, text: string) => rows(page).filter({ hasText: text });
const statusOf = (row: Locator) => row.getByTestId("status-button");
const statusTexts = (page: Page) => rows(page).getByTestId("status-button").allTextContents();
const panel = (page: Page) => page.getByTestId("details-panel");
const menu = (page: Page) => page.getByTestId("filter-menu");
const menuValues = (page: Page) => menu(page).getByTestId("filter-values").locator("li label");

/** Answer the Search button's NDJSON request with `jobs` in one chunk. */
async function stubSearch(page: Page, jobs: Row[]) {
  const lines = [
    { type: "start", total: jobs.length },
    { type: "chunk", jobs, processed: jobs.length, total: jobs.length },
    { type: "done", total: jobs.length },
  ];
  await page.route(/\/api\/v1\/search\/?$/, async (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    await route.fulfill({
      status: 200,
      contentType: "application/x-ndjson",
      body: lines.map((l) => JSON.stringify(l)).join("\n") + "\n",
    });
  });
}

/**
 * Stub GET|PATCH /api/v1/pipeline/<id> and GET /api/v1/pipeline for `jobs`, keeping each job's
 * stage in memory. Returns the PATCH bodies and the number of list requests.
 */
async function stubPipeline(page: Page, jobs: Row[]) {
  const byId = new Map<string, Row>(jobs.map((j) => [j.job_id, { ...j, interviews: [] }]));
  const patches: { id: string; body: unknown }[] = [];
  const listUrls: string[] = [];
  await page.route(/\/api\/v1\/pipeline\/([^/?]+)$/, async (route: Route) => {
    const id = decodeURIComponent(new URL(route.request().url()).pathname.split("/").pop()!);
    const job = byId.get(id);
    if (!job) return route.fulfill({ status: 404, contentType: "application/json", body: "{}" });
    if (route.request().method() === "PATCH") {
      const body = route.request().postDataJSON();
      patches.push({ id, body });
      if (body.progress_stage) job.progress_stage = body.progress_stage;
    }
    await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(job) });
  });
  await page.route(/\/api\/v1\/pipeline(\?.*)?$/, async (route: Route) => {
    if (route.request().method() !== "GET") return route.fallback();
    listUrls.push(route.request().url());
    const staged = [...byId.values()].filter((j) => j.progress_stage);
    await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(staged) });
  });
  return { patches, listUrls };
}

async function searchStubbed(page: Page, jobs: Row[]) {
  await stubSearch(page, jobs);
  await page.getByTestId("search-button").click();
  await expect(rows(page)).toHaveCount(jobs.length);
}

test.beforeEach(async ({ page }) => {
  await page.goto("/");
  await page.evaluate(() => localStorage.clear());
  await page.reload();
});

test("scenario 9 / FR-4: Status shows the stage capitalized as a bold green button; no stage is a regular grey N/A button", async ({
  page,
}) => {
  await searchStubbed(page, [
    stubRow("st-9a", { progress_stage: "screening" }),
    stubRow("st-9b", { progress_stage: null }),
  ]);
  await expect(page.getByTestId("col-progress_stage")).toContainText("Status");

  const staged = statusOf(rowWith(page, "Status Role st-9a"));
  await expect(staged).toHaveText("Screening");
  await expect(staged).toHaveAccessibleName("Screening");
  await expect(staged).toHaveAttribute("type", "button");
  await expect(staged).not.toHaveClass(/\bstatus-na\b/);
  await expect(staged).toHaveCSS("font-weight", "700");
  await expect(staged).toHaveCSS("color", STAGE_COLOR);

  const na = statusOf(rowWith(page, "Status Role st-9b"));
  await expect(na).toHaveText("N/A");
  await expect(na).toHaveAccessibleName("N/A");
  await expect(na).toHaveClass(/\bstatus-na\b/);
  await expect(na).toHaveCSS("font-weight", "400");
  await expect(na).toHaveCSS("color", NA_COLOR);
});

test("scenario 10 / FM-16: a Status click (stage or N/A) opens the panel; the Position link does not", async ({
  page,
  context,
}) => {
  const jobs = [
    stubRow("st-10a", { progress_stage: "interview" }),
    stubRow("st-10b", { progress_stage: null }),
  ];
  await stubPipeline(page, jobs);
  await context.route(/www\.linkedin\.com/, (route) =>
    route.fulfill({ status: 200, contentType: "text/html", body: "<html><body>stub</body></html>" })
  );
  await searchStubbed(page, jobs);

  const naRow = rowWith(page, "Status Role st-10b");
  const getJob = page.waitForRequest(
    (r) => r.method() === "GET" && new URL(r.url()).pathname.endsWith("/api/v1/pipeline/st-10b")
  );
  await statusOf(naRow).click();
  await getJob;
  await expect(panel(page)).toBeVisible();
  await expect(panel(page)).toContainText("Status Role st-10b — Status Co st-10b");
  await page.getByTestId("details-close").click();
  await expect(panel(page)).toHaveCount(0);

  await statusOf(rowWith(page, "Status Role st-10a")).click();
  await expect(panel(page)).toContainText("Status Role st-10a — Status Co st-10a");
  await page.getByTestId("details-close").click();
  await expect(panel(page)).toHaveCount(0);

  const popup = context.waitForEvent("page");
  await naRow.getByTestId("position-link").click();
  const tab = await popup;
  await expect.poll(() => tab.url()).toBe("https://www.linkedin.com/jobs/view/st-10b/");
  await expect(panel(page)).toHaveCount(0);
  await tab.close();
});

test("scenario 12 / scenario 13: no lifecycle select; Progress lists 7 stages; rejected removes the row from the results", async ({
  page,
}) => {
  const { patches } = await stubPipeline(page, [stubRow("st-13", { progress_stage: null })]);
  await searchStubbed(page, [stubRow("st-13", { progress_stage: null })]);
  const row = rowWith(page, "Status Role st-13");

  await statusOf(row).click();
  await expect(panel(page)).toBeVisible();
  await expect(page.getByTestId("details-status")).toHaveCount(0);
  const select = page.getByTestId("details-progress");
  await expect(select).toHaveAccessibleName(/Progress stage/);
  await expect(select.locator("option:not([disabled])")).toHaveText(STAGES);

  await select.selectOption("rejected");
  await expect.poll(() => patches).toEqual([{ id: "st-13", body: { progress_stage: "rejected" } }]);
  // search-keep-results: a rejected position leaves the search results at once
  await expect(rows(page)).toHaveCount(0);
  await expect(select).toHaveValue("rejected");
  expect(patches).toHaveLength(1);
});

test("FM-15: the first stage choice of a stage-less job is not swallowed by the dropdown", async ({
  page,
}) => {
  const { patches } = await stubPipeline(page, [stubRow("st-15", { progress_stage: null })]);
  await searchStubbed(page, [stubRow("st-15", { progress_stage: null })]);
  const row = rowWith(page, "Status Role st-15");

  await statusOf(row).click();
  const select = page.getByTestId("details-progress");
  await expect(select).toHaveValue("");
  await expect(select.locator("option").first()).toHaveText("— not set —");
  await expect(select.locator("option").first()).toBeDisabled();
  await expect(select.locator("option")).toHaveText(["— not set —", ...STAGES]);

  await select.selectOption("applied");
  await expect.poll(() => patches).toEqual([{ id: "st-15", body: { progress_stage: "applied" } }]);
  await expect(select).toHaveValue("applied");
  await expect(statusOf(row)).toHaveText("Applied");
  expect(patches).toHaveLength(1);
});

test("scenario 15 / FR-12: Pipeline is one table of staged jobs, without tabs, Review queue or bulk buttons", async ({
  page,
}) => {
  const { listUrls } = await stubPipeline(page, [
    stubRow("st-p1", { position: "Pipe Role One", progress_stage: "screening" }),
    stubRow("st-p2", { position: "Pipe Role Two", progress_stage: "withdrawn" }),
    stubRow("st-p3", { position: "Pipe Role Three", progress_stage: "rejected" }),
  ]);

  for (const path of ["/pipeline", "/pipeline?filter=in_progress"]) {
    await page.goto(path);
    await expect(page.getByRole("heading", { name: "Pipeline", exact: true })).toBeVisible();
    await expect(page.locator("table")).toHaveCount(1);
    await expect(rows(page)).toHaveCount(3);
    expect((await statusTexts(page)).sort()).toEqual(["Rejected", "Screening", "Withdrawn"]);
    await expect(statusOf(rowWith(page, "Pipe Role Three"))).toHaveText("Rejected");
    for (const name of ["In progress", "Applied", "Skipped", "Include rejected", "Review queue"]) {
      await expect(page.getByRole("link", { name, exact: true })).toHaveCount(0);
    }
    await expect(page.getByText(/Review queue/)).toHaveCount(0);
    for (const name of ["Confirm applied", "Confirm skipped", "Re-open URLs", "Mark rejected"]) {
      await expect(page.getByRole("button", { name })).toHaveCount(0);
    }
    await expect(table(page).locator("input[type=checkbox]")).toHaveCount(0);
    await expect(page.getByTestId("exclude-company")).toHaveCount(0);
  }
  // Flow 4: the list is fetched without query parameters
  expect(listUrls.length).toBeGreaterThan(0);
  for (const url of listUrls) expect(new URL(url).search).toBe("");
});

test("scenario 16: on the Pipeline page a Status click opens the panel; a stage change refetches the list", async ({
  page,
}) => {
  const { patches, listUrls } = await stubPipeline(page, [
    stubRow("st-16", { position: "Pipe Role Sixteen", progress_stage: "screening" }),
  ]);
  await page.goto("/pipeline");
  await expect(rows(page)).toHaveCount(1);
  const row = rowWith(page, "Pipe Role Sixteen");
  await expect(statusOf(row)).toHaveText("Screening");
  const listedBefore = listUrls.length;

  await statusOf(row).click();
  await expect(panel(page)).toContainText("Pipe Role Sixteen — Status Co st-16");
  await page.getByTestId("details-progress").selectOption("interview");

  await expect.poll(() => patches).toEqual([{ id: "st-16", body: { progress_stage: "interview" } }]);
  await expect.poll(() => listUrls.length).toBeGreaterThan(listedBefore);
  await expect(statusOf(row)).toHaveText("Interview");
  await expect(page.getByTestId("details-progress")).toHaveValue("interview");
});

test("scenario 20 / FR-5: the Status filter lists the stages and N/A; unchecking N/A hides stage-less rows", async ({
  page,
}) => {
  await searchStubbed(page, [
    stubRow("st-20a", { progress_stage: "applied" }),
    stubRow("st-20b", { progress_stage: "screening" }),
    stubRow("st-20c", { progress_stage: null }),
    stubRow("st-20d", { progress_stage: null }),
  ]);
  await expect(page.getByTestId("filter-btn-progress_stage")).toHaveAccessibleName("Filter Status");
  await page.getByTestId("filter-btn-progress_stage").click();
  await expect(menu(page)).toBeVisible();
  await expect(menuValues(page)).toHaveText(["Applied", "Screening", "N/A"]);

  await menuValues(page).last().locator("input").uncheck();
  await expect(rows(page)).toHaveCount(2);
  await expect(rowWith(page, "Status Role st-20c")).toHaveCount(0);
  await expect(rowWith(page, "Status Role st-20d")).toHaveCount(0);
  expect((await statusTexts(page)).sort()).toEqual(["Applied", "Screening"]);
});

test("scenario 21: Status sorts by stage text with N/A last in both directions", async ({ page }) => {
  await searchStubbed(page, [
    stubRow("st-21a", { progress_stage: "screening" }),
    stubRow("st-21b", { progress_stage: null }),
    stubRow("st-21c", { progress_stage: "applied" }),
    stubRow("st-21d", { progress_stage: "interview" }),
  ]);
  const header = page.getByTestId("col-progress_stage");
  await header.click();
  await expect(header).toHaveAttribute("aria-sort", "ascending");
  await expect.poll(() => statusTexts(page)).toEqual(["Applied", "Interview", "Screening", "N/A"]);
  await header.click();
  await expect(header).toHaveAttribute("aria-sort", "descending");
  await expect.poll(() => statusTexts(page)).toEqual(["Screening", "Interview", "Applied", "N/A"]);
});

test("scenario 23 / NFR-4: Tab reaches the Position link and the Status button; Enter opens the panel", async ({
  page,
}) => {
  const jobs = [stubRow("st-23", { progress_stage: null })];
  await stubPipeline(page, jobs);
  await searchStubbed(page, jobs);

  await page.getByTestId("search-button").focus();
  const reached = new Set<string>();
  for (let i = 0; i < 120 && !reached.has("status-button"); i++) {
    await page.keyboard.press("Tab");
    const id = await page.evaluate(() => document.activeElement?.getAttribute("data-testid") ?? "");
    if (id) reached.add(id);
  }
  expect(reached.has("position-link")).toBe(true);
  expect(reached.has("status-button")).toBe(true);
  await expect(statusOf(rows(page).first())).toBeFocused();

  await page.keyboard.press("Enter");
  await expect(panel(page)).toBeVisible();
  await expect(panel(page)).toContainText("Status Role st-23 — Status Co st-23");
});

test("perf: 100 rows with Status buttons", async ({ page }) => {
  const jobs = Array.from({ length: 100 }, (_, i) =>
    stubRow(`st-perf-${i}`, {
      position: `Perf Status Role ${i}`,
      progress_stage: i % 2 === 0 ? "screening" : null,
    })
  );
  await stubPipeline(page, jobs);
  await stubSearch(page, jobs);

  const started = Date.now();
  await page.getByTestId("search-button").click();
  await expect(rows(page)).toHaveCount(100, { timeout: 2_000 });
  await expect(rows(page).getByTestId("status-button")).toHaveCount(100, { timeout: 2_000 });
  const rendered = Date.now() - started;
  await expect(rows(page).getByTestId("status-button").filter({ hasText: /^N\/A$/ })).toHaveCount(50);

  const clicked = Date.now();
  await statusOf(rowWith(page, "Perf Status Role 57")).click();
  await expect(panel(page)).toBeVisible({ timeout: 1_000 });
  const opened = Date.now() - clicked;

  expect(rendered).toBeLessThan(2_000);
  expect(opened).toBeLessThan(1_000);
});
