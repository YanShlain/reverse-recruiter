import type { Page, Route } from "@playwright/test";
import { expect, test } from "./fixtures";

// docs/status-date-row-numbers/design.md: Date column (Pipeline only), Applied/Rejected look,
// fixed "#" row-number column. Scenarios 2-8, 10-16, 20-23; FM-4..FM-13.
// The e2e backend shares one DATA_DIR, so every row is stubbed (ids "sd-*") and every search and
// pipeline call is answered by a route. Browser time zone is UTC unless a describe sets one.

type Row = Record<string, unknown> & { job_id: string; company: string; position: string };

const stubRow = (job_id: string, extra: Record<string, unknown> = {}): Row => ({
  job_id,
  company: `Date Co ${job_id}`,
  position: `Date Role ${job_id}`,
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
  status_changed_at: null,
  ...extra,
});

const ORDER_KEY = "rr.jobTable.columnOrder";
const SEARCH_URL = /\/api\/v1\/search\/?$/;
const table = (page: Page) => page.getByTestId("results-table");
const rows = (page: Page) => table(page).locator("tbody tr");
const rowWith = (page: Page, text: string) => rows(page).filter({ hasText: text });
const numbers = (page: Page) => rows(page).getByTestId("row-number").allTextContents();
const positions = (page: Page) => rows(page).getByTestId("position-link").allTextContents();
const nav = (page: Page, name: "Search" | "Pipeline") =>
  page.locator("header nav").getByRole("link", { name, exact: true }).click();
const menu = (page: Page) => page.getByTestId("filter-menu");
const menuValues = (page: Page) => menu(page).getByTestId("filter-values").locator("li label");

/** The cell of `row` under the header with test id `col-<key>`. */
async function cell(page: Page, row: ReturnType<typeof rowWith>, key: string) {
  const index = await page
    .getByTestId(`col-${key}`)
    .evaluate((th) => Array.from(th.parentElement!.children).indexOf(th));
  return row.locator("td").nth(index);
}

const ndjson = (jobs: Row[]) =>
  [
    { type: "start", total: jobs.length },
    { type: "chunk", jobs, processed: jobs.length, total: jobs.length },
    { type: "done", total: jobs.length },
  ]
    .map((l) => JSON.stringify(l))
    .join("\n") + "\n";

async function stubSearch(page: Page, jobs: Row[]) {
  await page.route(SEARCH_URL, (route) =>
    route.request().method() === "POST"
      ? route.fulfill({ status: 200, contentType: "application/x-ndjson", body: ndjson(jobs) })
      : route.fallback()
  );
}

/** Stub GET /pipeline (staged jobs) and GET|PATCH /pipeline/<id>, keeping stages in memory. */
async function stubPipeline(page: Page, jobs: Row[]) {
  const byId = new Map<string, Row>(jobs.map((j) => [j.job_id, { ...j, interviews: [] }]));
  await page.route(/\/api\/v1\/pipeline\/([^/?]+)$/, async (route: Route) => {
    const id = decodeURIComponent(new URL(route.request().url()).pathname.split("/").pop()!);
    const job = byId.get(id);
    if (!job) return route.fulfill({ status: 404, contentType: "application/json", body: "{}" });
    if (route.request().method() === "PATCH") {
      const body = route.request().postDataJSON();
      if (body.progress_stage) {
        job.progress_stage = body.progress_stage;
        job.status_changed_at = "2026-12-14T12:00:00+00:00";
      }
    }
    await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(job) });
  });
  await page.route(/\/api\/v1\/pipeline(\?.*)?$/, async (route: Route) => {
    if (route.request().method() !== "GET") return route.fallback();
    const staged = [...byId.values()].filter((j) => j.progress_stage);
    await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(staged) });
  });
}

async function openPipeline(page: Page, jobs: Row[]) {
  await stubPipeline(page, jobs);
  await page.goto("/pipeline");
  await expect(rows(page)).toHaveCount(jobs.filter((j) => j.progress_stage).length);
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

test("scenarios 2, 10 / FR-2: the Pipeline Date cell reads 14 Dec 2026, or an em dash without a date", async ({
  page,
}) => {
  await openPipeline(page, [
    stubRow("sd-2a", { progress_stage: "applied", status_changed_at: "2026-12-14T12:00:00+00:00" }),
    stubRow("sd-2b", { progress_stage: "withdrawn", status_changed_at: null }),
    stubRow("sd-2c", { progress_stage: "screening", status_changed_at: "2027-01-03T08:00:00+00:00" }),
  ]);
  await expect(page.getByTestId("col-status_changed_at")).toContainText("Date");
  const date = async (id: string) =>
    cell(page, rowWith(page, `Date Role ${id}`), "status_changed_at");
  await expect(await date("sd-2a")).toHaveText("14 Dec 2026");
  await expect(await date("sd-2b")).toHaveText("—");
  await expect(await date("sd-2c")).toHaveText("3 Jan 2027");
  const headers = await table(page)
    .locator("thead tr")
    .first()
    .locator("th")
    .evaluateAll((ths) =>
      ths.map((th) => (th.textContent || "").replace(/[▲▼↕]/g, "").trim()).filter(Boolean)
    );
  expect(headers[0]).toBe("#");
  expect(headers.indexOf("Date")).toBe(headers.indexOf("Status") + 1);
});

test("scenario 3 / FM-13: Applied bold dark green, Rejected bold dark red on Pipeline and dark grey on Search, other stages bold green, N/A regular grey", async ({
  page,
}) => {
  const stages = ["applied", "rejected", "screening", "interview", "offer", "hired", "withdrawn"];
  await openPipeline(
    page,
    stages.map((s) =>
      stubRow(`sd-13${s}`, { progress_stage: s, status_changed_at: "2026-12-14T12:00:00+00:00" })
    )
  );
  const status = (s: string) => rowWith(page, `sd-13${s}`).getByTestId("status-button");
  await expect(status("applied")).toHaveText("Applied");
  await expect(status("applied")).toHaveCSS("font-weight", "700");
  await expect(status("applied")).toHaveCSS("color", "rgb(21, 87, 36)");
  await expect(status("rejected")).toHaveText("Rejected");
  await expect(status("rejected")).toHaveCSS("font-weight", "700");
  await expect(status("rejected")).toHaveCSS("color", "rgb(139, 0, 0)");
  for (const s of ["screening", "interview", "offer", "hired", "withdrawn"]) {
    await expect(status(s)).toHaveCSS("font-weight", "700");
    await expect(status(s)).toHaveCSS("color", "rgb(25, 135, 84)");
  }
  await page.goto("/");
  await searchStubbed(page, [
    stubRow("sd-13na"),
    stubRow("sd-13sapplied", { progress_stage: "applied" }),
    stubRow("sd-13srejected", { progress_stage: "rejected" }),
  ]);
  const na = rowWith(page, "sd-13na").getByTestId("status-button");
  await expect(na).toHaveText("N/A");
  await expect(na).toHaveCSS("font-weight", "400");
  await expect(na).toHaveCSS("color", "rgb(108, 117, 125)");
  const searchApplied = rowWith(page, "sd-13sapplied").getByTestId("status-button");
  await expect(searchApplied).toHaveText("Applied");
  await expect(searchApplied).toHaveCSS("font-weight", "700");
  await expect(searchApplied).toHaveCSS("color", "rgb(21, 87, 36)");
  const searchRejected = rowWith(page, "sd-13srejected").getByTestId("status-button");
  await expect(searchRejected).toHaveText("Rejected");
  await expect(searchRejected).toHaveCSS("font-weight", "700");
  await expect(searchRejected).toHaveCSS("color", "rgb(73, 80, 87)");
});

test("scenario 4: Pipeline numbers 1, 2, 3 in server order; scenario 12: empty has no number cells", async ({
  page,
}) => {
  await openPipeline(page, [
    stubRow("sd-4c", { position: "Zed Role", progress_stage: "applied" }),
    stubRow("sd-4a", { position: "Alpha Role", progress_stage: "applied" }),
    stubRow("sd-4b", { position: "Mid Role", progress_stage: "applied" }),
  ]);
  await expect(page.getByTestId("col-row_number")).toHaveText("#");
  expect(await numbers(page)).toEqual(["1", "2", "3"]);
  expect(await positions(page)).toEqual(["Zed Role", "Alpha Role", "Mid Role"]);
});

test("scenario 12: an empty Pipeline has a header row and no number cells", async ({ page }) => {
  await openPipeline(page, []);
  await expect(page.getByTestId("col-row_number")).toBeVisible();
  await expect(page.getByTestId("row-number")).toHaveCount(0);
});

test("scenarios 5, 23 / FM-10 / FM-9: Search has # and no Date column, even with a saved order that lists it", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.evaluate(
    (k) => localStorage.setItem(k, JSON.stringify(["status_changed_at", "company", "bogus_key"])),
    ORDER_KEY
  );
  await page.reload();
  await searchStubbed(page, [stubRow("sd-5a"), stubRow("sd-5b")]);
  await expect(page.getByTestId("col-row_number")).toHaveText("#");
  expect(await numbers(page)).toEqual(["1", "2"]);
  await expect(page.getByTestId("col-status_changed_at")).toHaveCount(0);
  await expect(page.getByTestId("filter-btn-status_changed_at")).toHaveCount(0);
  expect(errors).toEqual([]);
});

test("scenario 14 / FM-9: an old saved column order loads; Date appears after Status on Pipeline", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.evaluate(
    (k) =>
      localStorage.setItem(
        k,
        JSON.stringify([
          "company",
          "position",
          "published",
          "applicant_count",
          "employees_on_linkedin",
          "headcount_growth_pct",
          "match_score",
          "location",
          "work_type",
          "progress_stage",
        ])
      ),
    ORDER_KEY
  );
  await openPipeline(page, [
    stubRow("sd-14", { progress_stage: "applied", status_changed_at: "2026-12-14T12:00:00+00:00" }),
  ]);
  const keys = await table(page)
    .locator("thead th")
    .evaluateAll((ths) =>
      ths.map((th) => th.getAttribute("data-testid") || "").filter((id) => id.startsWith("col-"))
    );
  expect(keys[0]).toBe("col-row_number");
  expect(keys.indexOf("col-status_changed_at")).toBe(keys.indexOf("col-progress_stage") + 1);
  expect(errors).toEqual([]);
});

test.describe("Date sort and filter", () => {
  const jobs = [
    stubRow("sd-7a", { position: "Mid", progress_stage: "applied", status_changed_at: "2026-12-10T09:00:00+00:00" }),
    stubRow("sd-7b", { position: "New", progress_stage: "applied", status_changed_at: "2026-12-14T10:00:00+00:00" }),
    stubRow("sd-7c", { position: "Old", progress_stage: "applied", status_changed_at: "2026-11-02T10:00:00+00:00" }),
    stubRow("sd-7d", { position: "None", progress_stage: "withdrawn", status_changed_at: null }),
  ];

  test("scenarios 7, 15: one click newest first, two oldest first, three clears; blanks last", async ({
    page,
  }) => {
    await openPipeline(page, jobs);
    const header = page.getByTestId("col-status_changed_at");
    await header.click();
    await expect(header).toHaveAttribute("aria-sort", "descending");
    await expect.poll(() => positions(page)).toEqual(["New", "Mid", "Old", "None"]);
    await header.click();
    await expect(header).toHaveAttribute("aria-sort", "ascending");
    await expect.poll(() => positions(page)).toEqual(["Old", "Mid", "New", "None"]);
    await header.click();
    await expect(header).not.toHaveAttribute("aria-sort", /ascending|descending/);
    await expect.poll(() => positions(page)).toEqual(["Mid", "New", "Old", "None"]);
  });

  test("scenario 22: the Filter Date list shows formatted dates; unchecking hides rows without renumbering", async ({
    page,
  }) => {
    await openPipeline(page, jobs);
    const btn = page.getByTestId("filter-btn-status_changed_at");
    await expect(btn).toHaveAccessibleName("Filter Date");
    await btn.click();
    await expect(menu(page)).toBeVisible();
    await expect(menu(page)).toContainText("Sort oldest → newest");
    await expect(menu(page)).toContainText("Sort newest → oldest");
    const texts = await menuValues(page).allTextContents();
    expect(texts.map((t) => t.trim()).sort()).toEqual(
      ["10 Dec 2026", "14 Dec 2026", "2 Nov 2026", "—"].sort()
    );
    await menuValues(page).filter({ hasText: "10 Dec 2026" }).locator("input").uncheck();
    await expect(rows(page)).toHaveCount(3);
    await expect(rowWith(page, "Date Role sd-7a")).toHaveCount(0);
    expect(await numbers(page)).toEqual(["2", "3", "4"]);
  });
});

test.describe("local date", () => {
  test.use({ timezoneId: "Asia/Jerusalem" });
  test("scenario 11 / FM-5: 2026-12-31T23:30Z in UTC+2 reads 1 Jan 2027", async ({ page }) => {
    await openPipeline(page, [
      stubRow("sd-5x", { progress_stage: "applied", status_changed_at: "2026-12-31T23:30:00+00:00" }),
    ]);
    await expect(await cell(page, rows(page).first(), "status_changed_at")).toHaveText("1 Jan 2027");
  });
});

test("FM-4: unparsable and empty dates render an em dash, no console error, and sort last", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
  await openPipeline(page, [
    stubRow("sd-4x", { position: "Bad", progress_stage: "applied", status_changed_at: "not-a-date" }),
    stubRow("sd-4y", { position: "Empty", progress_stage: "applied", status_changed_at: "" }),
    stubRow("sd-4z", { position: "Good", progress_stage: "applied", status_changed_at: "2026-12-14T12:00:00+00:00" }),
  ]);
  await expect(await cell(page, rowWith(page, "sd-4x"), "status_changed_at")).toHaveText("—");
  await expect(await cell(page, rowWith(page, "sd-4y"), "status_changed_at")).toHaveText("—");
  const header = page.getByTestId("col-status_changed_at");
  await header.click();
  await expect.poll(async () => (await positions(page))[0]).toBe("Good");
  await header.click();
  await expect.poll(async () => (await positions(page))[0]).toBe("Good");
  expect(errors).toEqual([]);
});

test("scenarios 16, 26 / FM-6: numbers stay with their jobs after sort and filter", async ({
  page,
}) => {
  await openPipeline(page, [
    stubRow("sd-6a", { company: "Aaa", progress_stage: "applied" }),
    stubRow("sd-6b", { company: "Bbb", progress_stage: "applied" }),
    stubRow("sd-6c", { company: "Ccc", progress_stage: "applied" }),
  ]);
  const header = page.getByTestId("col-company");
  await header.click();
  await header.click(); // descending: Ccc, Bbb, Aaa
  await expect(header).toHaveAttribute("aria-sort", "descending");
  await expect.poll(() => numbers(page)).toEqual(["3", "2", "1"]);

  await page.getByTestId("filter-btn-company").click();
  await menuValues(page).filter({ hasText: "Aaa" }).locator("input").uncheck();
  await menuValues(page).filter({ hasText: "Bbb" }).locator("input").uncheck();
  await expect(rows(page)).toHaveCount(1);
  expect(await numbers(page)).toEqual(["3"]);
});

test("scenario 13: 500 rows are numbered 1..500 without duplicates", async ({ page }) => {
  const jobs = Array.from({ length: 500 }, (_, i) =>
    stubRow(`sd-big-${i}`, {
      progress_stage: "applied",
      status_changed_at: "2026-12-14T12:00:00+00:00",
    })
  );
  await stubPipeline(page, jobs);
  await page.goto("/pipeline");
  await expect(rows(page)).toHaveCount(500, { timeout: 3_000 });
  const nums = await numbers(page);
  expect(nums).toEqual(Array.from({ length: 500 }, (_, i) => String(i + 1)));
});

test("scenario 20 / FM-11: the # header cannot be sorted, filtered or dragged onto", async ({
  page,
}) => {
  await openPipeline(page, [
    stubRow("sd-11a", { company: "Aaa", progress_stage: "applied" }),
    stubRow("sd-11b", { company: "Bbb", progress_stage: "applied" }),
  ]);
  const head = page.getByTestId("col-row_number");
  await expect(head.locator("button")).toHaveCount(0);
  await expect(head).not.toHaveAttribute("draggable", "true");
  const before = await table(page)
    .locator("thead th")
    .evaluateAll((ths) => ths.map((th) => th.getAttribute("data-testid")));
  await head.click();
  await expect(head).not.toHaveAttribute("aria-sort", /.+/);
  await expect(page.getByText("Clear sort")).toHaveCount(0);
  await page.getByTestId("col-company").dragTo(head);
  const after = await table(page)
    .locator("thead th")
    .evaluateAll((ths) => ths.map((th) => th.getAttribute("data-testid")));
  expect(after).toEqual(before);
  expect(after[0]).toBe("col-row_number");
  expect(await numbers(page)).toEqual(["1", "2"]);
});

test("scenario 6 / FM-7a: a second search renumbers from the top of the new results", async ({
  page,
}) => {
  const x = stubRow("sd-7x", { position: "X Role" });
  const y = stubRow("sd-7y", { position: "Y Role" });
  const z = stubRow("sd-7z", { position: "Z Role" });
  let calls = 0;
  await page.route(SEARCH_URL, (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    calls += 1;
    return route.fulfill({
      status: 200,
      contentType: "application/x-ndjson",
      body: ndjson(calls === 1 ? [x, y, z] : [z, y]),
    });
  });
  await page.getByTestId("search-button").click();
  await expect(rows(page)).toHaveCount(3);
  expect(await numbers(page)).toEqual(["1", "2", "3"]);
  await page.getByTestId("search-button").click();
  await expect(rows(page)).toHaveCount(2);
  expect(await positions(page)).toEqual(["Z Role", "Y Role"]);
  expect(await numbers(page)).toEqual(["1", "2"]);
});

test("scenario 21 / FM-7b: a tab switch keeps the Search numbers", async ({ page }) => {
  const jobs = [stubRow("sd-21a"), stubRow("sd-21b"), stubRow("sd-21c")];
  await stubPipeline(page, []);
  await searchStubbed(page, jobs);
  const before = await positions(page);
  await nav(page, "Pipeline");
  await expect(page.getByRole("heading", { name: "Pipeline", exact: true })).toBeVisible();
  await nav(page, "Search");
  await expect(rows(page)).toHaveCount(3);
  expect(await positions(page)).toEqual(before);
  expect(await numbers(page)).toEqual(["1", "2", "3"]);
});

test("scenario 8 / FM-8: a job set to rejected leaves the kept results and the numbers close the gap", async ({
  page,
}) => {
  const jobs = ["a", "b", "c", "d"].map((s) => stubRow(`sd-8${s}`, { position: `Pos ${s}` }));
  await stubPipeline(page, jobs);
  await searchStubbed(page, jobs);
  expect(await numbers(page)).toEqual(["1", "2", "3", "4"]);

  await rows(page).nth(1).getByTestId("status-button").click();
  await page.getByTestId("details-progress").selectOption("rejected");
  await expect(page.getByTestId("details-progress")).toHaveValue("rejected");
  await nav(page, "Pipeline");
  await expect(page.getByRole("heading", { name: "Pipeline", exact: true })).toBeVisible();
  await nav(page, "Search");
  await expect(rows(page)).toHaveCount(3);
  expect(await positions(page)).toEqual(["Pos a", "Pos c", "Pos d"]);
  expect(await numbers(page)).toEqual(["1", "2", "3"]);
});
