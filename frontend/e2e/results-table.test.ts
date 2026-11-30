import { expect, test, type Page } from "@playwright/test";

const table = (page: Page) => page.getByTestId("results-table");
const headers = (page: Page) =>
  table(page).locator("thead th").evaluateAll((ths) =>
    ths.map((th) => (th.textContent || "").replace(/[▲▼↕]/g, "").trim()).filter(Boolean)
  );

test.beforeEach(async ({ page }) => {
  await page.goto("/");
  await page.evaluate(() => localStorage.clear());
  await page.reload();
  await page.getByTestId("search-button").click();
  await expect(table(page).locator("tbody tr")).toHaveCount(2);
});

test("On LinkedIn column shows the employee count with the size bucket as a tooltip", async ({ page }) => {
  const cols = await headers(page);
  const idx = cols.indexOf("On LinkedIn") + 1; // + the checkbox column
  const cell = table(page).locator("tbody tr").nth(0).locator("td").nth(idx);
  await expect(cell).toHaveText("73");
  await expect(cell.locator("span")).toHaveAttribute("title", /51-200 employees/);
});

test("On LinkedIn sorts numerically", async ({ page }) => {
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
  // Cells follow their header.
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

test("details panel opens on a position and closes with × or Esc", async ({ page }) => {
  await expect(page.getByTestId("details-panel")).toHaveCount(0);
  const position = table(page).locator("tbody tr").nth(0).locator(".link-btn");
  await position.click();
  await expect(page.getByTestId("details-panel")).toBeVisible();
  await page.getByTestId("details-close").click();
  await expect(page.getByTestId("details-panel")).toHaveCount(0);

  await position.click();
  await expect(page.getByTestId("details-panel")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByTestId("details-panel")).toHaveCount(0);
});
