import type { BrowserContext, Locator, Page } from "@playwright/test";
import { expect, test } from "./fixtures";

// Position text = a LinkedIn link, only for http(s) URLs
// (docs/progress-status-column/design.md: scenarios 11, 22; FM-13; FR-6, NFR-5; Trap 32).
// Stubbed rows only (ids "pl-*"); LinkedIn itself is routed to a local stub page.

type Row = Record<string, unknown> & { job_id: string; company: string; position: string };

const stubRow = (job_id: string, extra: Record<string, unknown> = {}): Row => ({
  job_id,
  company: `Link Co ${job_id}`,
  position: `Link Role ${job_id}`,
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

/** The Position cell of `row` (the cell under the `col-position` header). */
async function positionCell(page: Page, row: Locator): Promise<Locator> {
  const index = await page
    .getByTestId("col-position")
    .evaluate((th) => Array.from(th.parentElement!.children).indexOf(th));
  return row.locator("td").nth(index);
}

async function searchStubbed(page: Page, jobs: Row[]) {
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
  await page.getByTestId("search-button").click();
  await expect(rows(page)).toHaveCount(jobs.length);
}

async function stubLinkedIn(context: BrowserContext) {
  await context.route(/www\.linkedin\.com/i, (route) =>
    route.fulfill({ status: 200, contentType: "text/html", body: "<html><body>stub</body></html>" })
  );
}

test.beforeEach(async ({ page }) => {
  await page.goto("/");
  await page.evaluate(() => localStorage.clear());
  await page.reload();
});

test("scenario 11 / FR-6: the Position text links to LinkedIn in a new tab, without opening the panel", async ({
  page,
  context,
}) => {
  await stubLinkedIn(context);
  const url = "https://www.linkedin.com/jobs/view/1001";
  await searchStubbed(page, [stubRow("pl-11", { position: "Link Role Eleven", url })]);

  const cell = await positionCell(page, rowWith(page, "Link Role Eleven"));
  const link = cell.getByRole("link", { name: "Link Role Eleven", exact: true });
  await expect(link).toHaveAttribute("href", url);
  await expect(link).toHaveAttribute("target", "_blank");
  await expect(link).toHaveAttribute("rel", "noreferrer");
  await expect(link).toHaveAttribute("data-testid", "position-link");

  const popup = context.waitForEvent("page");
  await link.click();
  const tab = await popup;
  await expect.poll(() => tab.url()).toBe(url);
  await expect(page.getByTestId("details-panel")).toHaveCount(0);
  await tab.close();
});

test("scenario 22 / FM-13: empty, javascript:, data: and ftp: URLs stay plain text; HTTPS in capitals is a link", async ({
  page,
}) => {
  const dialogs: string[] = [];
  page.on("dialog", async (d) => {
    dialogs.push(d.message());
    await d.dismiss();
  });
  const plain: [string, string][] = [
    ["pl-js", "javascript:alert(1)"],
    ["pl-empty", ""],
    ["pl-data", "data:text/html,x"],
    ["pl-ftp", "ftp://x"],
  ];
  const linked: [string, string][] = [
    ["pl-https", "https://www.linkedin.com/jobs/view/s1/"],
    ["pl-caps", "HTTPS://WWW.LINKEDIN.COM/jobs/view/1"],
  ];
  await searchStubbed(
    page,
    [...plain, ...linked].map(([id, url]) => stubRow(id, { position: `Link Role ${id}`, url }))
  );

  for (const [id] of plain) {
    const cell = await positionCell(page, rowWith(page, `Link Role ${id}`));
    await expect(cell.locator("a")).toHaveCount(0);
    await expect(cell.getByTestId("position-text")).toHaveText(`Link Role ${id}`);
    await expect(cell).toContainText(`Link Role ${id}`);
  }
  for (const [id, url] of linked) {
    const cell = await positionCell(page, rowWith(page, `Link Role ${id}`));
    const link = cell.locator(`a[href="${url}"][target="_blank"][rel="noreferrer"]`);
    await expect(link).toHaveCount(1);
    await expect(link).toHaveText(`Link Role ${id}`);
  }
  await expect(table(page).locator('a[href^="javascript:"], a[href^="data:"]')).toHaveCount(0);
  expect(dialogs).toEqual([]);
});
