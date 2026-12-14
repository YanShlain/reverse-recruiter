import type { Locator, Page, Request } from "@playwright/test";
import { expect, test } from "./fixtures";

// Jobs table: removed columns, filter row, highlights, X buttons
// (docs/jobs-table-sqlite/design.md, scenarios 9-15, 17-19, 30-34; User Flows 1-6;
// FM-8, FM-16, FM-17, FM-20, FM-21, FM-22; Performance SLA "perf: filtering 500 rows").
//
// Mock data: 1001 Acme Corp (+88%), 1002 TechStart (+10%), 1003 BigCo (no growth),
// 1004 StartupXYZ (-12%), 1005 CloudNine (+30%). X tests only use stubbed rows whose companies
// and ids never occur in mock data (Trap 36), so real exclusions never change other specs.
//
// docs/progress-status-column/design.md removed the URL column, the row checkboxes and Apply
// (scenarios 8, 14; FR-7, FR-11, FR-12, Assumption 7); Status is the progress stage.

const HEADERS = [
  "#",
  "Company",
  "Position",
  "Published",
  "Applicants",
  "Employees",
  "Growth",
  "Score",
  "Location",
  "Work type",
  "Status",
];
const LIST_FILTERS: [string, string][] = [
  ["company", "Company"],
  ["position", "Position"],
  ["published", "Published"],
  ["applicant_count", "Applicants"],
  ["location", "Location"],
  ["work_type", "Work type"],
  ["progress_stage", "Status"],
];
const CONDITION_FILTERS: [string, string][] = [
  ["employees_on_linkedin", "Employees"],
  ["headcount_growth_pct", "Growth"],
  ["match_score", "Score"],
];
const GOOD_BG = "rgb(212, 237, 218)";
const GOOD_FG = "rgb(21, 87, 36)";
const BAD_BG = "rgb(248, 215, 218)";
const HIGHLIGHT = /\bhl-(good|bad)\b/;

type Row = Record<string, unknown> & { job_id: string; company: string; position: string };

const stubRow = (job_id: string, extra: Record<string, unknown> = {}): Row => ({
  job_id,
  company: `Stub Co ${job_id}`,
  position: `Stub Role ${job_id}`,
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
const applyButton = (page: Page) => page.getByRole("button", { name: /^Apply \(\d+\)$/ });
const menu = (page: Page) => page.getByTestId("filter-menu");
const menuValues = (page: Page) => menu(page).getByTestId("filter-values").locator("li label");

async function openMenu(page: Page, key: string) {
  await page.getByTestId(`filter-btn-${key}`).click();
  await expect(menu(page)).toBeVisible();
}

async function closeMenu(page: Page) {
  await menu(page).getByTestId("filter-done").click();
  await expect(menu(page)).toHaveCount(0);
}

/** Keep only the values that contain `text`: Clear, search, Select all (shown). */
async function onlyValues(page: Page, key: string, text: string) {
  await openMenu(page, key);
  await menu(page).getByTestId("filter-clear-all").click();
  await menu(page).getByTestId("filter-search").fill(text);
  await menu(page).getByTestId("filter-select-all").click();
  await closeMenu(page);
}

async function setCondition(page: Page, key: string, op: "gte" | "lte" | "none", value = "") {
  await openMenu(page, key);
  await menu(page).getByTestId("filter-op").selectOption(op);
  if (op !== "none") await menu(page).getByTestId("filter-value").fill(value);
  await closeMenu(page);
}

async function clearFilter(page: Page, key: string) {
  await openMenu(page, key);
  await menu(page).getByTestId("filter-reset").click();
  await closeMenu(page);
}

/** Header texts of the first header row, without the sort arrows. */
const headerTexts = (page: Page) =>
  table(page)
    .locator("thead tr")
    .first()
    .locator("th")
    .evaluateAll((ths) =>
      ths.map((th) => (th.textContent || "").replace(/[▲▼↕]/g, "").trim()).filter(Boolean)
    );

/** The cell of `row` under the column header `col-<key>`. */
async function cell(page: Page, row: Locator, key: string): Promise<Locator> {
  const index = await page
    .getByTestId(`col-${key}`)
    .evaluate((th) => Array.from(th.parentElement!.children).indexOf(th));
  return row.locator("td").nth(index);
}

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

async function searchStubbed(page: Page, jobs: Row[]) {
  await stubSearch(page, jobs);
  await page.getByTestId("search-button").click();
  await expect(rows(page)).toHaveCount(jobs.length);
  await expect(page.getByTestId("results-count")).toHaveText(`Total results: ${jobs.length}`);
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

const isPost = (path: RegExp) => (r: Request) =>
  r.method() === "POST" && path.test(new URL(r.url()).pathname);

test.beforeEach(async ({ page }) => {
  await page.goto("/");
  await page.evaluate(() => localStorage.clear());
  await page.reload();
});

test("scenario 9 / Flow 1: no Save search button and no Saved: list", async ({ page }) => {
  await expect(page.getByRole("button", { name: "Search", exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Save search" })).toHaveCount(0);
  await expect(page.getByTestId("save-search-button")).toHaveCount(0);
  await expect(page.getByText("Saved:")).toHaveCount(0);

  await searchDefault(page);
  await expect(page.getByRole("button", { name: "Save search" })).toHaveCount(0);
  await expect(page.getByText("Saved:")).toHaveCount(0);
});

test("scenario 10 / FR-1: headers are exactly the remaining columns, each with a filter button", async ({
  page,
}) => {
  await searchDefault(page);
  expect(await headerTexts(page)).toEqual(HEADERS);
  await expect(page.getByTestId("col-company_size")).toHaveCount(0);
  await expect(page.getByTestId("col-salary")).toHaveCount(0);
  for (const [key, label] of [...LIST_FILTERS, ...CONDITION_FILTERS]) {
    await expect(page.getByTestId(`col-${key}`).getByTestId(`filter-btn-${key}`)).toHaveAccessibleName(
      `Filter ${label}`
    );
  }
});

test("progress-status-column scenario 8: no URL column and no checkbox in the table", async ({
  page,
}) => {
  await searchDefault(page);
  expect(await headerTexts(page)).not.toContain("URL");
  await expect(page.getByTestId("col-url")).toHaveCount(0);
  await expect(page.getByTestId("col-lifecycle_status")).toHaveCount(0);
  await expect(page.getByTestId("col-progress_stage")).toBeVisible();
  await expect(table(page).locator("input[type=checkbox]")).toHaveCount(0);
  await expect(table(page).getByRole("checkbox")).toHaveCount(0);
});

test("progress-status-column scenario 14: no Apply (N) button; the top menu has Search and Pipeline only", async ({
  page,
}) => {
  await expect(applyButton(page)).toHaveCount(0);
  await searchDefault(page);
  await expect(applyButton(page)).toHaveCount(0);
  await expect(page.getByRole("button", { name: /^Apply\b/ })).toHaveCount(0);
  const nav = page.locator("header nav");
  await expect(nav.getByRole("link")).toHaveText(["Search", "Pipeline"]);
  await expect(nav.getByRole("link", { name: "Pipeline", exact: true })).toHaveAttribute(
    "href",
    "/pipeline"
  );
  await expect(page.getByRole("link", { name: "Review queue" })).toHaveCount(0);
});

test("Flow 3: Employees, Growth and Score filter by condition; the other columns by values", async ({
  page,
}) => {
  await searchDefault(page);
  for (const [key] of CONDITION_FILTERS) {
    await openMenu(page, key);
    await expect(menu(page).getByTestId("filter-op").locator("option")).toHaveText([
      "None",
      "Greater than or equal to",
      "Less than or equal to",
    ]);
    await expect(menu(page).getByTestId("filter-value")).toHaveCount(0); // only after picking one
    await expect(menu(page).getByTestId("filter-search")).toHaveCount(0);
    await closeMenu(page);
  }
  for (const [key] of LIST_FILTERS) {
    await openMenu(page, key);
    await expect(menu(page).getByTestId("filter-search")).toHaveAttribute("placeholder", "Search");
    await expect(menu(page).getByTestId("filter-select-all")).toBeVisible();
    await expect(menu(page).getByTestId("filter-clear-all")).toBeVisible();
    await expect(menu(page).getByTestId("filter-op")).toHaveCount(0);
    await closeMenu(page);
  }
});

test("value list: distinct values, all checked, search narrows the list, Displaying counts it", async ({
  page,
}) => {
  await searchStubbed(page, [
    stubRow("v1", { location: "Ra'anana, Central District, Israel" }),
    stubRow("v2", { location: "Kfar Saba, Central District, Israel" }),
    stubRow("v3", { location: "Ra'anana, Central District, Israel" }),
    stubRow("v4", { location: "" }),
  ]);
  await openMenu(page, "location");
  await expect(menuValues(page)).toHaveText([
    "Kfar Saba, Central District, Israel",
    "Ra'anana, Central District, Israel",
    "(Blanks)",
  ]);
  await expect(menu(page).getByTestId("filter-select-all")).toHaveText("Select all 3");
  await expect(menu(page).getByText("Displaying 3")).toBeVisible();
  await expect(menuValues(page).locator("input:checked")).toHaveCount(3);

  await menu(page).getByTestId("filter-search").fill("SABA");
  await expect(menuValues(page)).toHaveText(["Kfar Saba, Central District, Israel"]);
  await expect(menu(page).getByText("Displaying 1")).toBeVisible();
  await expect(rows(page)).toHaveCount(4); // searching alone filters nothing

  await menuValues(page).first().locator("input").uncheck();
  await expect(rows(page)).toHaveCount(3);
  await expect(rowWith(page, "Stub Role v2")).toHaveCount(0);
  await expect(page.getByTestId("filter-btn-location")).toHaveClass(/\bactive\b/);
  await expect(page.getByTestId("filtered-count")).toHaveText("Showing 3 of 4");

  await menu(page).getByTestId("filter-search").fill("");
  await menu(page).getByTestId("filter-clear-all").click();
  await expect(rows(page)).toHaveCount(0);
  await menu(page).getByTestId("filter-select-all").click();
  await expect(rows(page)).toHaveCount(4);
  await expect(page.getByTestId("filter-btn-location")).not.toHaveClass(/\bactive\b/);
});

test("filter menu closes with Done, Escape or a click outside, and the funnel never sorts", async ({
  page,
}) => {
  await searchAllFive(page);
  await openMenu(page, "company");
  await page.keyboard.press("Escape");
  await expect(menu(page)).toHaveCount(0);
  await openMenu(page, "company");
  await page.getByRole("heading", { name: "Search" }).click();
  await expect(menu(page)).toHaveCount(0);
  await openMenu(page, "company");
  await page.getByTestId("filter-btn-company").click(); // the funnel again toggles it shut
  await expect(menu(page)).toHaveCount(0);
  await expect(page.getByTestId("col-company")).not.toHaveAttribute("aria-sort", /.+/);
});

test("scenario 11: Company values narrowed to 'acme' show only 1001; clearing shows all five again", async ({
  page,
}) => {
  await searchAllFive(page);
  await onlyValues(page, "company", "acme");
  await expect(rows(page)).toHaveCount(1);
  await expect(rows(page).first()).toContainText("Role 1001");
  // Opening or using a filter does not sort.
  await expect(page.getByTestId("col-company")).not.toHaveAttribute("aria-sort", /.+/);

  await clearFilter(page, "company");
  await expect(rows(page)).toHaveCount(5);
  await expect(page.getByTestId("results-count")).toHaveText("Total results: 5");
});

test("scenario 12: Growth >= 20 keeps growth >= 20 and hides rows without growth", async ({
  page,
}) => {
  await searchAllFive(page);
  await setCondition(page, "headcount_growth_pct", "gte", "20");
  await expect(rows(page)).toHaveCount(2);
  await expect(rowWith(page, "Role 1001")).toHaveCount(1);
  await expect(rowWith(page, "Role 1005")).toHaveCount(1);
  await expect(rowWith(page, "Role 1003")).toHaveCount(0);

  await setCondition(page, "headcount_growth_pct", "none");
  await expect(rows(page)).toHaveCount(5);
});

test("scenario 13: Work type values and Score >= combine with AND", async ({ page }) => {
  await searchStubbed(page, [
    stubRow("and-a", { position: "AND Hybrid High", work_type: "Hybrid", match_score: 80 }),
    stubRow("and-b", { position: "AND Hybrid Zero", work_type: "Hybrid", match_score: 0 }),
    stubRow("and-c", { position: "AND Onsite High", work_type: "On-site", match_score: 80 }),
  ]);

  await onlyValues(page, "work_type", "hybrid");
  await expect(rows(page)).toHaveCount(2);
  await setCondition(page, "match_score", "gte", "1");
  await expect(rows(page)).toHaveCount(1);
  await expect(rows(page).first()).toContainText("AND Hybrid High");

  await clearFilter(page, "work_type");
  await expect(rows(page)).toHaveCount(2);
  await expect(rowWith(page, "AND Hybrid Zero")).toHaveCount(0);

  await page.getByTestId("clear-filters").click();
  await expect(rows(page)).toHaveCount(3);
});

test("scenario 14 / scenario 33 / FM-20a: X on a company removes its rows", async ({
  page,
}) => {
  await searchStubbed(page, [
    stubRow("e2e-x1", { company: "E2E Excl Co", position: "E2E Excl Role One" }),
    stubRow("e2e-x2", { company: "E2E EXCL CO", position: "E2E Excl Role Two" }),
    stubRow("e2e-k1", { company: "E2E Keep Co", position: "E2E Keep Role" }),
  ]);
  const x = page.getByRole("button", { name: "Exclude company E2E Excl Co", exact: true });
  await expect(x).toHaveText("X");
  await expect(x).toHaveAttribute("data-testid", "exclude-company");
  await expect(x).toHaveAttribute("title", "Hide this company now and in future searches");

  const request = page.waitForRequest(isPost(/\/api\/v1\/exclusions\/companies$/));
  await x.click();
  expect((await request).postDataJSON()).toEqual({ company: "E2E Excl Co" });

  // Both spellings share the company key: both rows go, the other company stays.
  await expect(rows(page)).toHaveCount(1);
  await expect(rows(page).first()).toContainText("E2E Keep Role");
  await expect(page.getByTestId("results-count")).toHaveText("Total results: 1");
});

test("scenario 15: X on a position removes only that row", async ({ page }) => {
  await searchStubbed(page, [
    stubRow("e2e-p1", { company: "E2E Pos Co", position: "E2E Pos One" }),
    stubRow("e2e-p2", { company: "E2E Pos Co", position: "E2E Pos Two" }),
  ]);
  const x = page.getByRole("button", { name: "Exclude position E2E Pos One", exact: true });
  await expect(x).toHaveText("X");
  await expect(x).toHaveAttribute("data-testid", "exclude-position");
  await expect(x).toHaveAttribute("title", "Hide this job now and in future searches");

  const request = page.waitForRequest(isPost(/\/api\/v1\/exclusions\/positions$/));
  await x.click();
  expect((await request).postDataJSON()).toEqual({
    position_id: "e2e-p1",
    company: "E2E Pos Co",
    position: "E2E Pos One",
  });

  await expect(rows(page)).toHaveCount(1);
  await expect(rows(page).first()).toContainText("E2E Pos Two");
  await expect(page.getByTestId("results-count")).toHaveText("Total results: 1");
});

const BOUNDARY_ROWS = [
  stubRow("b1", { position: "Bound A", match_score: 70, headcount_growth_pct: 20 }),
  stubRow("b2", { position: "Bound B", match_score: 70.1, headcount_growth_pct: 20.1 }),
  stubRow("b3", { position: "Bound C", match_score: 50, headcount_growth_pct: -5 }),
  stubRow("b4", { position: "Bound D", match_score: 49.9, headcount_growth_pct: null }),
  stubRow("b5", { position: "Bound E", match_score: 0 }),
  stubRow("b6", { position: "Bound F", match_score: 100 }),
];

test("scenarios 17, 18 / FM-17: Score and Growth highlight boundaries and colors", async ({
  page,
}) => {
  await searchStubbed(page, BOUNDARY_ROWS);
  const score = (pos: string) => cell(page, rowWith(page, pos), "match_score");
  const growth = (pos: string) => cell(page, rowWith(page, pos), "headcount_growth_pct");

  await expect(await score("Bound B")).toHaveClass(/\bhl-good\b/);
  await expect(await score("Bound F")).toHaveClass(/\bhl-good\b/);
  await expect(await score("Bound D")).toHaveClass(/\bhl-bad\b/);
  await expect(await score("Bound E")).toHaveClass(/\bhl-bad\b/);
  await expect(await score("Bound A")).not.toHaveClass(HIGHLIGHT);
  await expect(await score("Bound C")).not.toHaveClass(HIGHLIGHT);

  await expect(await growth("Bound B")).toHaveClass(/\bhl-good\b/);
  await expect(await growth("Bound A")).not.toHaveClass(HIGHLIGHT);
  await expect(await growth("Bound C")).not.toHaveClass(HIGHLIGHT);
  await expect(await growth("Bound D")).not.toHaveClass(HIGHLIGHT);

  for (const good of [await score("Bound B"), await growth("Bound B")]) {
    await expect(good).toHaveCSS("background-color", GOOD_BG);
    await expect(good).toHaveCSS("color", GOOD_FG);
    await expect(good).toHaveCSS("font-weight", "700");
  }
  await expect(await score("Bound D")).toHaveCSS("background-color", BAD_BG);
});

test("scenario 19: numeric filter bounds are inclusive", async ({ page }) => {
  await searchStubbed(page, BOUNDARY_ROWS);
  await setCondition(page, "match_score", "gte", "70");
  await expect(rows(page)).toHaveCount(3); // 70, 70.1, 100
  await expect(rowWith(page, "Bound B")).toHaveCount(1);
  await expect(rowWith(page, "Bound A")).toHaveCount(1);

  await setCondition(page, "match_score", "lte", "70");
  await expect(rows(page)).toHaveCount(4); // 70, 50, 49.9, 0
  await expect(rowWith(page, "Bound F")).toHaveCount(0);
});

test("scenario 30 / FM-16: a null Score shows a dash and no highlight; null Growth is empty", async ({
  page,
}) => {
  await searchStubbed(page, [
    stubRow("n1", { position: "Null Score Row", match_score: null, headcount_growth_pct: null }),
    stubRow("n2", { position: "Low Score Row", match_score: 10 }),
  ]);
  const nullRow = rowWith(page, "Null Score Row");
  const score = await cell(page, nullRow, "match_score");
  const growth = await cell(page, nullRow, "headcount_growth_pct");
  await expect(score).toHaveText("—");
  await expect(score).not.toHaveClass(HIGHLIGHT);
  await expect(growth).toHaveText("");
  await expect(growth).not.toHaveClass(HIGHLIGHT);
  await expect(await cell(page, rowWith(page, "Low Score Row"), "match_score")).toHaveClass(
    /\bhl-bad\b/
  );
});

test("scenario 31 / FM-22: literal text filters, null numbers and non-numbers never crash", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await searchStubbed(page, [
    stubRow("f1", { position: "C++ Developer", applicant_count: "12 applicants" }),
    stubRow("f2", { position: "Engineer (Backend)", applicant_count: null }),
    stubRow("f3", { position: "Cpp Lead", applicant_count: "30 applicants" }),
  ]);

  await openMenu(page, "position");
  await menu(page).getByTestId("filter-search").fill("(");
  await expect(menuValues(page)).toHaveText(["Engineer (Backend)"]);
  await menu(page).getByTestId("filter-search").fill("C++");
  await expect(menuValues(page)).toHaveText(["C++ Developer"]);
  await closeMenu(page);
  await onlyValues(page, "position", "C++");
  await expect(rows(page)).toHaveCount(1);
  await expect(rows(page).first()).toContainText("C++ Developer");
  await clearFilter(page, "position");
  await expect(rows(page)).toHaveCount(3);

  // A missing applicant count is a "(Blanks)" value, listed last.
  await openMenu(page, "applicant_count");
  await expect(menuValues(page)).toHaveText(["12 applicants", "30 applicants", "(Blanks)"]);
  await menuValues(page).last().locator("input").uncheck();
  await closeMenu(page);
  await expect(rows(page)).toHaveCount(2);
  await expect(rowWith(page, "Engineer (Backend)")).toHaveCount(0);
  await clearFilter(page, "applicant_count");

  await openMenu(page, "match_score");
  await menu(page).getByTestId("filter-op").selectOption("gte");
  await menu(page).getByTestId("filter-value").pressSequentially("abc");
  await closeMenu(page);
  await expect(rows(page)).toHaveCount(3);
  expect(errors).toEqual([]);
});

test("FM-8 (UI): hostile company text renders as literal text", async ({ page }) => {
  const dialogs: string[] = [];
  page.on("dialog", async (d) => {
    dialogs.push(d.message());
    await d.dismiss();
  });
  const hostile = "<img src=x onerror=alert(1)>";
  await searchStubbed(page, [
    stubRow("h1", { company: hostile, position: `O'Brien "Lead"` }),
  ]);
  const company = await cell(page, rows(page).first(), "company");
  await expect(company).toContainText(hostile);
  await expect(rows(page).first()).toContainText(`O'Brien "Lead"`);
  await expect(table(page).locator("img")).toHaveCount(0);
  expect(dialogs).toEqual([]);
});

test("FM-21: a failing X keeps the row, shows the server message and re-enables the button", async ({
  page,
}) => {
  let release!: () => void;
  const held = new Promise<void>((resolve) => (release = resolve));
  await page.route(/\/api\/v1\/exclusions\/companies$/, async (route) => {
    await held;
    await route.fulfill({
      status: 503,
      contentType: "application/json",
      body: JSON.stringify({ detail: { error: "storage_unavailable", message: "DB down" } }),
    });
  });
  await searchStubbed(page, [stubRow("e2e-f1", { company: "E2E Fail Co", position: "E2E Fail Role" })]);

  const x = page.getByRole("button", { name: "Exclude company E2E Fail Co", exact: true });
  await x.click();
  await expect(x).toBeDisabled();
  release();

  await expect(page.locator(".error")).toContainText("DB down");
  await expect(rows(page)).toHaveCount(1);
  await expect(x).toBeEnabled();
});

test("Flow 6: the Pipeline page has the filter buttons, no removed columns and no X buttons", async ({
  page,
}) => {
  await page.route(/\/api\/v1\/pipeline(\?.*)?$/, (route) =>
    route.request().method() === "GET"
      ? route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify([
            stubRow("pl-1", { position: "Pipeline Stub Role", progress_stage: "screening" }),
          ]),
        })
      : route.fallback()
  );
  await page.goto("/pipeline");
  await expect(page.locator("tbody tr")).toHaveCount(1);
  await expect(page.getByTestId("filter-btn-company")).toBeVisible();
  await expect(page.getByTestId("col-company")).toBeVisible();
  await expect(page.getByTestId("col-company_size")).toHaveCount(0);
  await expect(page.getByTestId("col-salary")).toHaveCount(0);
  await expect(page.getByTestId("exclude-company")).toHaveCount(0);
  await expect(page.getByTestId("exclude-position")).toHaveCount(0);
});

test("perf: filtering 500 rows", async ({ page }) => {
  const jobs = Array.from({ length: 500 }, (_, i) =>
    stubRow(`perf-${i}`, { company: `Perf Co ${i}`, position: `Perf Role ${i}` })
  );
  await searchStubbed(page, jobs);

  await openMenu(page, "company");
  await expect(menuValues(page)).toHaveCount(500);
  await menu(page).getByTestId("filter-clear-all").click();
  await menu(page).getByTestId("filter-search").fill("Perf Co 123");
  await expect(menuValues(page)).toHaveText(["Perf Co 123"]);
  await menu(page).getByTestId("filter-select-all").click();
  const started = Date.now();
  await expect(rows(page)).toHaveCount(1, { timeout: 2_000 });
  const elapsed = Date.now() - started;

  await expect(rows(page).first()).toContainText("Perf Role 123");
  expect(elapsed).toBeLessThan(500);
});

const SORT_ROWS = [
  stubRow("s1", { position: "Sort A", headcount_growth_pct: 50, match_score: 60 }),
  stubRow("s2", { position: "Sort B", headcount_growth_pct: 50, match_score: 90 }),
  stubRow("s3", { position: "Sort C", headcount_growth_pct: 10, match_score: 95 }),
  stubRow("s4", { position: "Sort D", headcount_growth_pct: null, match_score: 99 }),
];
const positions = (page: Page) =>
  rows(page).locator("[data-testid=position-link]").allTextContents();

test("multi-sort: Shift+click adds Score after Growth (highest growth, then highest score)", async ({
  page,
}) => {
  await searchStubbed(page, SORT_ROWS);
  const growth = page.getByTestId("col-headcount_growth_pct");
  const score = page.getByTestId("col-match_score");
  await growth.click();
  await growth.click(); // descending
  await score.click({ modifiers: ["Shift"] });
  await score.click({ modifiers: ["Shift"] }); // descending, still second
  await expect(growth).toHaveAttribute("aria-sort", "descending");
  await expect(score).toHaveAttribute("aria-sort", "descending");
  await expect(growth.getByTestId("sort-rank")).toHaveText("1");
  await expect(score.getByTestId("sort-rank")).toHaveText("2");
  // Equal growth is ordered by score; an empty growth stays last.
  expect(await positions(page)).toEqual(["Sort B", "Sort A", "Sort C", "Sort D"]);

  await score.click({ modifiers: ["Shift"] }); // a third Shift+click drops Score from the sort
  await expect(score).not.toHaveAttribute("aria-sort", /.+/);
  await expect(growth.getByTestId("sort-rank")).toHaveCount(0);

  await score.click(); // a plain click sorts by Score alone
  await expect(growth).not.toHaveAttribute("aria-sort", /.+/);
  await expect(score).toHaveAttribute("aria-sort", "ascending");

  await page.getByTestId("clear-sort").click();
  await expect(score).not.toHaveAttribute("aria-sort", /.+/);
  // Back to the page's own order: same age, so best score first.
  expect(await positions(page)).toEqual(["Sort D", "Sort C", "Sort B", "Sort A"]);
});

test("multi-sort from the menus: Sort largest first, then sort by another column", async ({ page }) => {
  await searchStubbed(page, SORT_ROWS);
  await openMenu(page, "headcount_growth_pct");
  await expect(menu(page).getByTestId("then-sort-desc")).toHaveCount(0); // nothing to follow yet
  await menu(page).getByTestId("sort-desc").click();
  await expect(menu(page)).toHaveCount(0);
  await openMenu(page, "match_score");
  await expect(menu(page).getByTestId("then-sort-desc")).toHaveText("Then sort largest → smallest");
  await menu(page).getByTestId("then-sort-desc").click();
  expect(await positions(page)).toEqual(["Sort B", "Sort A", "Sort C", "Sort D"]);

  await openMenu(page, "headcount_growth_pct");
  await menu(page).getByTestId("sort-remove").click();
  await expect(page.getByTestId("col-match_score")).toHaveAttribute("aria-sort", "descending");
  expect(await positions(page)).toEqual(["Sort D", "Sort C", "Sort B", "Sort A"]);
});

test("cells keep their value on one line and a wide table scrolls sideways", async ({ page }) => {
  const long = "Principal Backend Software Engineer, Distributed Systems and Platform Infrastructure ".repeat(3);
  await searchStubbed(page, [stubRow("w1", { position: long.trim() })]);
  const cellBox = await (await cell(page, rows(page).first(), "position")).boundingBox();
  const companyBox = await (await cell(page, rows(page).first(), "company")).boundingBox();
  expect(cellBox!.height).toBeLessThan(companyBox!.height * 1.5); // no wrapping
  const scroller = table(page).locator(".table-scroll");
  const { scrollWidth, clientWidth } = await scroller.evaluate((el) => ({
    scrollWidth: el.scrollWidth,
    clientWidth: el.clientWidth,
  }));
  expect(scrollWidth).toBeGreaterThan(clientWidth);
  await expect(scroller).toHaveCSS("overflow-x", "auto");
});
