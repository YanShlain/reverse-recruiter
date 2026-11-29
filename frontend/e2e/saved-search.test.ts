import { expect, test, type Request } from "@playwright/test";

const isSave = (r: Request) =>
  r.method() === "POST" && /\/api\/v1\/search\/saved\/?$/.test(new URL(r.url()).pathname);

test("save sends the same filters as Search and re-run applies them (scenario 5)", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByTestId("search-keywords").fill("saved-e2e-hybrid");
  await page.getByTestId("max-days").fill("3");
  await page.getByTestId("min-score").fill("0");
  await page.getByTestId("work-onsite").uncheck();
  await page.getByTestId("max-pages").fill("2");

  const savePromise = page.waitForRequest(isSave);
  await page.getByTestId("save-search-button").click();
  const saveBody = (await savePromise).postDataJSON() as {
    filters: Record<string, unknown>;
  };
  expect(saveBody.filters.keywords).toBe("saved-e2e-hybrid");
  expect(saveBody.filters.max_days_old).toBe(3);
  expect(saveBody.filters.min_match_score).toBe(0);
  expect(saveBody.filters.work_type).toEqual(["hybrid"]);
  expect(saveBody.filters.max_pages).toBe(2);

  const savedButton = page.getByRole("button", { name: "saved-e2e-hybrid" });
  await expect(savedButton).toBeVisible();

  // Re-run: the server applies the stored filters, not the current form values.
  await page.getByTestId("min-score").fill("100");
  await savedButton.click();
  const rows = page.getByTestId("results-table").locator("tbody tr");
  await expect(rows).toHaveCount(2);
  await expect(rows.nth(0)).toContainText("1001");
  await expect(rows.nth(1)).toContainText("1003");
});

test("cleared fields are saved as null and re-run without those restrictions", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByTestId("search-keywords").fill("saved-e2e-open");
  await page.getByTestId("max-days").fill("");
  await page.getByTestId("min-score").fill("");
  await page.getByTestId("work-onsite").uncheck();
  await page.getByTestId("work-hybrid").uncheck();

  const savePromise = page.waitForRequest(isSave);
  await page.getByTestId("save-search-button").click();
  const saveBody = (await savePromise).postDataJSON() as {
    filters: Record<string, unknown>;
  };
  expect(saveBody.filters.max_days_old).toBeNull();
  expect(saveBody.filters.min_match_score).toBeNull();
  expect(saveBody.filters.work_type).toEqual([]);

  await page.getByRole("button", { name: "saved-e2e-open" }).click();
  await expect(page.getByTestId("results-table").locator("tbody tr")).toHaveCount(5);
});
