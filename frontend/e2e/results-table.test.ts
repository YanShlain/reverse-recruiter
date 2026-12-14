import type { Page } from "@playwright/test";
import { expect, test } from "./fixtures";

const table = (page: Page) => page.getByTestId("results-table");
// The first header row only: the second one holds the column filters.
// The fixed "#" header (status-date-row-numbers FR-6) is skipped: it is not a data column.
const headers = (page: Page) =>
  table(page).locator("thead tr").first().locator("th").evaluateAll((ths) =>
    ths.map((th) => (th.textContent || "").replace(/[▲▼↕]/g, "").trim()).filter((t) => t && t !== "#")
  );

test.beforeEach(async ({ page }) => {
  await page.goto("/");
  await page.evaluate(() => localStorage.clear());
  await page.reload();
  await page.getByTestId("search-button").click();
  await expect(table(page).locator("tbody tr")).toHaveCount(2);
});

test("Employees column shows the LinkedIn count; Company size and Salary are gone", async ({ page }) => {
  const cols = await headers(page);
  expect(cols).not.toContain("Company size");
  expect(cols).not.toContain("Salary");
  await expect(page.getByTestId("col-company_size")).toHaveCount(0);
  await expect(page.getByTestId("col-salary")).toHaveCount(0);
  const row = table(page).locator("tbody tr").nth(0);
  // The fixed "#" cell comes first (status-date-row-numbers FR-6), hence + 1.
  await expect(row.locator("td").nth(cols.indexOf("Employees") + 1)).toHaveText("73");
});

test("Employees sorts numerically", async ({ page }) => {
  await page.getByTestId("col-employees_on_linkedin").click(); // ascending
  const rows = table(page).locator("tbody tr");
  await expect(rows.nth(0)).toContainText("1001"); // 73
  await expect(rows.nth(1)).toContainText("1003"); // 7,046
  await page.getByTestId("col-employees_on_linkedin").click(); // descending
  await expect(rows.nth(0)).toContainText("1003");
});

test("dragging a header reorders the columns, remembers it, and Reset restores it", async ({ page }) => {
  const before = await headers(page);
  expect(before.slice(0, 2)).toEqual(["Company", "Position"]);
  await page.getByTestId("col-match_score").dragTo(page.getByTestId("col-company"));
  const after = await headers(page);
  expect(after[0]).toBe("Score");
  // Cells follow their header (no checkbox column before them).
  const firstCell = table(page).locator("tbody tr").nth(0).locator("td").nth(1);
  await expect(firstCell).toHaveText(/^\d+\.\d$/);

  await page.reload();
  await page.getByTestId("search-button").click();
  await expect(table(page).locator("tbody tr")).toHaveCount(2);
  expect((await headers(page))[0]).toBe("Score");

  await page.getByTestId("reset-columns").click();
  expect(await headers(page)).toEqual(before);
  await expect(page.getByTestId("reset-columns")).toHaveCount(0);
});

test("details panel opens on a Status button and closes with × or Esc", async ({ page }) => {
  await expect(page.getByTestId("details-panel")).toHaveCount(0);
  // progress-status-column FR-8: the Status button opens the panel, the position is a link.
  const status = table(page).locator("tbody tr").nth(0).getByTestId("status-button");
  await status.click();
  await expect(page.getByTestId("details-panel")).toBeVisible();
  await page.getByTestId("details-close").click();
  await expect(page.getByTestId("details-panel")).toHaveCount(0);

  await status.click();
  await expect(page.getByTestId("details-panel")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByTestId("details-panel")).toHaveCount(0);
});
