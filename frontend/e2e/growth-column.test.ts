import type { Page } from "@playwright/test";
import { expect, test } from "./fixtures";

// Company growth (docs/company-growth/design.md, User Flows 1-4, FM-11, FM-13).
// docs/progress-status-column/design.md: the position text is a link, the Status button opens the
// details panel, and the URL and lifecycle Status columns are gone (FR-6, FR-7, FR-8, FM-14).
// Mock data: 1001 +88% (Fast growing), 1002 +10%, 1003 none, 1004 -12%, 1005 +30% (Fast growing).

const GROWTH_TITLE =
  "Company-wide headcount growth over 2 years (LinkedIn Premium). Click to sort, drag to move";
const OLD_SAVED_ORDER = [
  "match_score",
  "company",
  "position",
  "published",
  "applicant_count",
  "company_size",
  "employees_on_linkedin",
  "location",
  "work_type",
  "salary",
  "lifecycle_status",
  "url",
];

const table = (page: Page) => page.getByTestId("results-table");
const rows = (page: Page) => table(page).locator("tbody tr");
const growthHeader = (page: Page) => page.getByTestId("col-headcount_growth_pct");

/** Column keys in display order, from the header test ids. */
const columnKeys = (page: Page) =>
  table(page)
    .locator("thead th")
    .evaluateAll((ths) =>
      ths
        .map((th) => th.getAttribute("data-testid") || "")
        .filter((id) => id.startsWith("col-") && id !== "col-row_number")
        .map((id) => id.slice(4))
    );

/** Job ids of the rows in display order, read from the position links ("... Role 1001"). */
const rowIds = (page: Page) =>
  rows(page)
    .locator("[data-testid=position-link]")
    .allTextContents()
    .then((texts) => texts.map((t) => (/(\d{4})\s*$/.exec(t.trim()) || ["", t])[1]));

const rowFor = (page: Page, jobId: string) =>
  rows(page).filter({
    has: page.locator("[data-testid=position-link]", { hasText: `Role ${jobId}` }),
  });

async function growthCell(page: Page, jobId: string) {
  const index = await growthHeader(page).evaluate((th) =>
    Array.from(th.parentElement!.children).indexOf(th)
  );
  return rowFor(page, jobId).locator("td").nth(index);
}

async function searchDefault(page: Page) {
  await page.getByTestId("search-button").click();
  await expect(rows(page)).toHaveCount(2);
}

async function searchAllFive(page: Page) {
  await page.getByTestId("min-score").fill("");
  await page.getByTestId("max-days").fill("");
  await page.getByTestId("work-onsite").uncheck();
  await page.getByTestId("work-hybrid").uncheck();
  await page.getByTestId("search-button").click();
  await expect(rows(page)).toHaveCount(5);
}

test.beforeEach(async ({ page }) => {
  await page.goto("/");
  await page.evaluate(() => localStorage.clear());
  await page.reload();
});

test("Flow 1 / scenario 7: Growth column shows +88% with the Fast growing tag, empty for 1003", async ({
  page,
}) => {
  await searchDefault(page);

  await expect(growthHeader(page)).toHaveText(/^Growth/);
  await expect(growthHeader(page)).toHaveAttribute("title", GROWTH_TITLE);
  const keys = await columnKeys(page);
  expect(keys[keys.indexOf("employees_on_linkedin") + 1]).toBe("headcount_growth_pct");

  const fast = await growthCell(page, "1001");
  await expect(fast).toContainText("+88%");
  await expect(fast.getByTestId("fast-growing-tag")).toHaveText("Fast growing");
  await expect(fast).toHaveText(/^\s*\+88%\s*Fast growing\s*$/);

  const none = await growthCell(page, "1003");
  await expect(none).toHaveText("");
  await expect(none.getByTestId("fast-growing-tag")).toHaveCount(0);
});

test("Flow 2 / FM-11: sorting by Growth keeps the empty value last in both directions", async ({
  page,
}) => {
  await searchAllFive(page);
  const serverOrder = await rowIds(page);

  await growthHeader(page).click();
  await expect(growthHeader(page)).toHaveAttribute("aria-sort", "ascending");
  await expect.poll(() => rowIds(page)).toEqual(["1004", "1002", "1005", "1001", "1003"]);

  await growthHeader(page).click();
  await expect(growthHeader(page)).toHaveAttribute("aria-sort", "descending");
  await expect.poll(() => rowIds(page)).toEqual(["1001", "1005", "1002", "1004", "1003"]);

  await growthHeader(page).click();
  await expect.poll(() => rowIds(page)).toEqual(serverOrder);

  for (const jobId of ["1001", "1005"]) {
    await expect((await growthCell(page, jobId)).getByTestId("fast-growing-tag")).toHaveText(
      "Fast growing"
    );
  }
  for (const jobId of ["1002", "1003", "1004"]) {
    await expect((await growthCell(page, jobId)).getByTestId("fast-growing-tag")).toHaveCount(0);
  }
  await expect(await growthCell(page, "1004")).toHaveText("-12%");
  await expect(await growthCell(page, "1002")).toHaveText("+10%");
});

test("Flow 3 / scenario 8: details panel shows the 2-year growth and the tag", async ({ page }) => {
  await searchDefault(page);

  await rowFor(page, "1001").getByTestId("status-button").click();
  const panel = page.getByTestId("details-panel");
  await expect(panel.getByTestId("details-growth")).toContainText("2-year growth: +88%");
  await expect(panel.getByTestId("fast-growing-tag")).toHaveText("Fast growing");

  await page.getByTestId("details-close").click();
  await rowFor(page, "1003").getByTestId("status-button").click();
  await expect(panel.getByTestId("details-growth")).toHaveText("2-year growth: —");
  await expect(panel.getByTestId("fast-growing-tag")).toHaveCount(0);
});

test("FM-13 / FM-19 / FM-14: a saved column order from before these jobs still shows Growth and Status, without the removed columns", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));

  await page.evaluate(
    (order) => localStorage.setItem("rr.jobTable.columnOrder", JSON.stringify(order)),
    OLD_SAVED_ORDER
  );
  await page.reload();
  await searchDefault(page);
  await expect(growthHeader(page)).toBeVisible();
  const keys = await columnKeys(page);
  expect(keys[0]).toBe("match_score");
  // Company size and Salary were removed (jobs-table-sqlite FR-1), URL and the lifecycle Status
  // (progress-status-column FR-7, FM-14): dropped from the saved order; Status = progress_stage.
  const removed = ["company_size", "salary", "url", "lifecycle_status"];
  expect(keys.filter((k) => k !== "headcount_growth_pct" && k !== "progress_stage")).toEqual(
    OLD_SAVED_ORDER.filter((k) => !removed.includes(k))
  );
  expect(keys).toContain("progress_stage");
  await expect(page.getByTestId("col-progress_stage")).toBeVisible();
  for (const key of removed) await expect(page.getByTestId(`col-${key}`)).toHaveCount(0);

  await page.evaluate(() => localStorage.setItem("rr.jobTable.columnOrder", "not json"));
  await page.reload();
  await searchDefault(page);
  await expect(growthHeader(page)).toBeVisible();
  expect(errors).toEqual([]);
});

test("Flow 4: dragging Growth onto Company is remembered, Reset restores the default", async ({
  page,
}) => {
  await searchDefault(page);
  const defaultKeys = await columnKeys(page);

  await growthHeader(page).dragTo(page.getByTestId("col-company"));
  await expect.poll(async () => (await columnKeys(page))[0]).toBe("headcount_growth_pct");
  await expect(await growthCell(page, "1001")).toContainText("+88%");

  await page.reload();
  await searchDefault(page);
  expect((await columnKeys(page))[0]).toBe("headcount_growth_pct");

  await page.getByTestId("reset-columns").click();
  await expect.poll(() => columnKeys(page)).toEqual(defaultKeys);
});

test("scenarios 10, 12: growth is rounded and signed (+13%, 0%, -12%, empty)", async ({ page }) => {
  const row = (job_id: string, headcount_growth_pct: number | null, fast_growing: boolean) => ({
    job_id,
    company: `Co ${job_id}`,
    position: `Pos Role ${job_id}`,
    published: "2 hours ago",
    location: "Tel Aviv",
    work_type: "Hybrid",
    url: `https://www.linkedin.com/jobs/view/${job_id}/`,
    match_score: 80,
    headcount_growth_pct,
    fast_growing,
  });
  const jobs = [
    row("3001", 12.5, false),
    row("3002", 0, false),
    row("3003", -12, false),
    row("3004", null, false),
    row("3005", 250, true),
  ];
  const lines = [
    { type: "start", total: jobs.length },
    { type: "chunk", jobs, processed: jobs.length, total: jobs.length },
    { type: "done", total: jobs.length },
  ];
  await page.route(/\/api\/v1\/search\/?$/, async (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    const accept = route.request().headers()["accept"] || "";
    if (accept.includes("application/x-ndjson")) {
      await route.fulfill({
        status: 200,
        contentType: "application/x-ndjson",
        body: lines.map((l) => JSON.stringify(l)).join("\n") + "\n",
      });
    } else {
      await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(jobs) });
    }
  });

  await page.getByTestId("search-button").click();
  await expect(rows(page)).toHaveCount(5);
  await expect(await growthCell(page, "3001")).toHaveText("+13%");
  await expect(await growthCell(page, "3002")).toHaveText("0%");
  await expect(await growthCell(page, "3003")).toHaveText("-12%");
  await expect(await growthCell(page, "3004")).toHaveText("");
  await expect(await growthCell(page, "3005")).toHaveText(/^\s*\+250%\s*Fast growing\s*$/);
});
