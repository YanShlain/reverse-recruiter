import type { Page, Request } from "@playwright/test";
import { expect, test } from "./fixtures";

const isSearch = (r: Request) =>
  r.method() === "POST" && /\/api\/v1\/search\/?$/.test(new URL(r.url()).pathname);

async function searchAndCapture(page: Page) {
  const reqPromise = page.waitForRequest(isSearch);
  await page.getByTestId("search-button").click();
  const req = await reqPromise;
  return req.postDataJSON() as Record<string, unknown>;
}

const rowCount = (page: Page) =>
  page.getByTestId("results-table").locator("tbody tr").count();

test.beforeEach(async ({ page }) => {
  await page.goto("/");
});

test("defaults are shown and sent on Search (scenario 6)", async ({ page }) => {
  await expect(page.getByTestId("max-days")).toHaveValue("7");
  await expect(page.getByTestId("min-score")).toHaveValue("60");
  await expect(page.getByTestId("work-onsite")).toBeChecked();
  await expect(page.getByTestId("work-hybrid")).toBeChecked();
  await expect(page.getByTestId("max-pages")).toHaveValue("3");

  const body = await searchAndCapture(page);
  expect(body.max_days_old).toBe(7);
  expect(body.min_match_score).toBe(60);
  expect(body.work_type).toEqual(["on-site", "hybrid"]);
  expect(body.max_pages).toBe(3);
});

test("every edited filter is sent", async ({ page }) => {
  await page.getByTestId("search-keywords").fill("data engineer");
  await page.getByTestId("search-location").fill("Berlin");
  await page.getByTestId("max-days").fill("3");
  await page.getByTestId("min-score").fill("25");
  await page.getByTestId("work-onsite").uncheck();
  await page.getByTestId("max-pages").fill("4");

  const body = await searchAndCapture(page);
  expect(body.keywords).toBe("data engineer");
  expect(body.location).toBe("Berlin");
  expect(body.max_days_old).toBe(3);
  expect(body.min_match_score).toBe(25);
  expect(body.work_type).toEqual(["hybrid"]);
  expect(body.max_pages).toBe(4);
});

test("cleared age and score send null", async ({ page }) => {
  await page.getByTestId("max-days").fill("");
  await page.getByTestId("min-score").fill("");
  const body = await searchAndCapture(page);
  expect(body.max_days_old).toBeNull();
  expect(body.min_match_score).toBeNull();
});

test("both work type boxes off send an empty list", async ({ page }) => {
  await page.getByTestId("work-onsite").uncheck();
  await page.getByTestId("work-hybrid").uncheck();
  const body = await searchAndCapture(page);
  expect(body.work_type).toEqual([]);
});

test("default search shows only the matching jobs, newest first", async ({ page }) => {
  await page.getByTestId("search-button").click();
  const table = page.getByTestId("results-table");
  await expect(table.locator("tbody tr")).toHaveCount(2);
  await expect(table.locator("tbody tr").nth(0)).toContainText("1001");
  await expect(table.locator("tbody tr").nth(1)).toContainText("1003");
  await expect(table).not.toContainText("Remote");
});

test("clearing every restriction shows all five mock jobs", async ({ page }) => {
  await page.getByTestId("max-days").fill("");
  await page.getByTestId("min-score").fill("");
  await page.getByTestId("work-onsite").uncheck();
  await page.getByTestId("work-hybrid").uncheck();
  await page.getByTestId("search-button").click();
  await expect(page.getByTestId("results-table").locator("tbody tr")).toHaveCount(5);
});

test("a score no job reaches shows an empty table and no error (FM-5)", async ({ page }) => {
  await page.getByTestId("min-score").fill("100");
  await page.getByTestId("search-button").click();
  await expect(page.getByTestId("search-button")).toHaveText("Search");
  expect(await rowCount(page)).toBe(0);
  await expect(page.locator(".error")).toHaveCount(0);
});

test("Search is disabled and says Searching while loading (FM-11, FM-13)", async ({ page }) => {
  let release: () => void = () => {};
  const gate = new Promise<void>((resolve) => {
    release = resolve;
  });
  await page.route(/\/api\/v1\/search\/?$/, async (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    await gate;
    await route.fallback();
  });

  await page.getByTestId("search-button").click();
  await expect(page.getByTestId("search-button")).toBeDisabled();
  await expect(page.getByTestId("search-button")).toHaveText(/Searching/);
  release();
  await expect(page.getByTestId("search-button")).toBeEnabled();
  await expect(page.getByTestId("search-button")).toHaveText("Search");
});

test("streamed chunks stay on screen when the search fails midway", async ({ page }) => {
  const row = (job_id: string, published: string, match_score: number) => ({
    job_id,
    company: `Co ${job_id}`,
    position: `Pos ${job_id}`,
    published,
    location: "Tel Aviv",
    work_type: "Hybrid",
    url: `https://www.linkedin.com/jobs/view/${job_id}/`,
    match_score,
  });
  const lines = [
    { type: "start", total: 10 },
    { type: "chunk", jobs: [row("2002", "3 days ago", 90), row("2001", "2 hours ago", 70)], processed: 5, total: 10 },
    { type: "error", error: "linkedin_blocked", message: "LinkedIn showed a bot check" },
  ];
  await page.route(/\/api\/v1\/search\/?$/, async (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    expect(route.request().headers()["accept"]).toContain("application/x-ndjson");
    await route.fulfill({
      status: 200,
      contentType: "application/x-ndjson",
      body: lines.map((l) => JSON.stringify(l)).join("\n") + "\n",
    });
  });
  await page.getByTestId("search-button").click();
  const rows = page.getByTestId("results-table").locator("tbody tr");
  await expect(rows).toHaveCount(2);
  await expect(rows.nth(0)).toContainText("2001"); // newest first
  await expect(page.locator(".error")).toContainText("bot check");
  await expect(page.getByTestId("search-button")).toBeEnabled();
});

test("an API failure shows the error banner (FM-11)", async ({ page }) => {
  await page.route(/\/api\/v1\/search\/?$/, async (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    await route.fulfill({
      status: 503,
      contentType: "application/json",
      body: JSON.stringify({ detail: { error: "mcp_unavailable", message: "MCP is down" } }),
    });
  });
  await page.getByTestId("search-button").click();
  await expect(page.locator(".error")).toBeVisible();
  await expect(page.getByTestId("search-button")).toBeEnabled();
});

test("with no last search the location defaults to Central District, Israel and is sent", async ({ page }) => {
  await page.route(/\/api\/v1\/search\/last$/, (route) =>
    route.fulfill({ status: 200, contentType: "application/json", body: "null" })
  );
  await page.reload();
  await expect(page.getByTestId("search-location")).toHaveValue("Central District, Israel");
  const body = await searchAndCapture(page);
  expect(body.location).toBe("Central District, Israel");
});

test("the search time is shown as mm:ss", async ({ page }) => {
  await page.getByTestId("search-button").click();
  await expect(page.getByTestId("search-elapsed")).toHaveText(/^Search took \d{2}:\d{2}$/);
});

test("Stop cancels a running search: no error, the Search button comes back, a new search works", async ({
  page,
}) => {
  let hold = true;
  await page.route(/\/api\/v1\/search\/?$/, async (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    if (hold) return; // LinkedIn is still searching: the request never answers until stopped
    await route.fallback();
  });
  const aborted = page.waitForEvent("requestfailed", (r) => isSearch(r));

  await expect(page.getByTestId("stop-button")).toHaveCount(0); // only while searching
  await page.getByTestId("search-button").click();
  await expect(page.getByTestId("stop-button")).toBeVisible();
  await page.getByTestId("stop-button").click();

  await aborted; // the request was closed, so the backend stops fetching
  await expect(page.getByTestId("stop-button")).toHaveCount(0);
  await expect(page.getByTestId("search-button")).toBeEnabled();
  await expect(page.getByTestId("search-stopped")).toHaveText("Stopped before LinkedIn returned any jobs");
  await expect(page.getByTestId("search-elapsed")).toHaveText(/^Search stopped after \d{2}:\d{2}$/);
  await expect(page.locator(".error")).toHaveCount(0);

  hold = false;
  await page.getByTestId("search-button").click();
  await expect(page.getByTestId("search-elapsed")).toHaveText(/^Search took \d{2}:\d{2}$/);
  await expect(page.getByTestId("search-stopped")).toHaveCount(0);
});
