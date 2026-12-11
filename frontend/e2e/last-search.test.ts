import { expect, test, type Page } from "@playwright/test";

// The Search form is filled with the most recent search when the page opens
// (docs/jobs-table-sqlite/design.md, scenario 16, User Flow 1, FR-9).
// This spec talks to the real `GET /api/v1/search/last` (no shared fixture), but stubs it to
// `null` until its own search has finished, so React's double effect in dev mode or a search
// stored by another spec can never overwrite what the test typed.

const LAST = /\/api\/v1\/search\/last$/;

async function stubLastAsNull(page: Page) {
  await page.route(LAST, (route) =>
    route.fulfill({ status: 200, contentType: "application/json", body: "null" })
  );
}

async function searchAndWait(page: Page) {
  await page.getByTestId("search-button").click();
  await expect(page.getByTestId("results-count")).toBeVisible();
}

async function reloadWithRealLastSearch(page: Page) {
  await page.unroute(LAST);
  const loaded = page.waitForResponse(
    (r) => LAST.test(new URL(r.url()).pathname) && r.request().method() === "GET"
  );
  await page.reload();
  expect((await loaded).status()).toBe(200);
}

test("scenario 16 / Flow 1: after a reload the form shows exactly the last search", async ({
  page,
}) => {
  await stubLastAsNull(page);
  await page.goto("/");
  await page.getByTestId("search-keywords").fill("last-search-e2e");
  await page.getByTestId("search-location").fill("Haifa");
  await page.getByTestId("max-days").fill("3");
  await page.getByTestId("min-score").fill("25");
  await page.getByTestId("work-onsite").uncheck();
  await page.getByTestId("work-hybrid").check();
  await page.getByTestId("max-pages").fill("2");
  await searchAndWait(page);

  await reloadWithRealLastSearch(page);

  await expect(page.getByTestId("search-keywords")).toHaveValue("last-search-e2e");
  await expect(page.getByTestId("search-location")).toHaveValue("Haifa");
  await expect(page.getByTestId("max-days")).toHaveValue("3");
  await expect(page.getByTestId("min-score")).toHaveValue("25");
  await expect(page.getByTestId("max-pages")).toHaveValue("2");
  await expect(page.getByTestId("work-onsite")).not.toBeChecked();
  await expect(page.getByTestId("work-hybrid")).toBeChecked();
  await expect(page.getByRole("button", { name: "Save search" })).toHaveCount(0);
});

test("Flow 1: cleared age, score and location come back empty, both work types checked", async ({
  page,
}) => {
  await stubLastAsNull(page);
  await page.goto("/");
  await page.getByTestId("search-keywords").fill("last-search-e2e-nulls");
  await page.getByTestId("search-location").fill("");
  await page.getByTestId("max-days").fill("");
  await page.getByTestId("min-score").fill("");
  await page.getByTestId("work-onsite").check();
  await page.getByTestId("work-hybrid").check();
  await page.getByTestId("max-pages").fill("1");
  await searchAndWait(page);

  await reloadWithRealLastSearch(page);

  await expect(page.getByTestId("search-keywords")).toHaveValue("last-search-e2e-nulls");
  await expect(page.getByTestId("search-location")).toHaveValue("");
  await expect(page.getByTestId("max-days")).toHaveValue("");
  await expect(page.getByTestId("min-score")).toHaveValue("");
  await expect(page.getByTestId("max-pages")).toHaveValue("1");
  await expect(page.getByTestId("work-onsite")).toBeChecked();
  await expect(page.getByTestId("work-hybrid")).toBeChecked();
});

test("Flow 1: a failing last-search call keeps the defaults and shows no error", async ({ page }) => {
  let calls = 0;
  await page.route(LAST, (route) => {
    calls += 1;
    return route.fulfill({
      status: 500,
      contentType: "application/json",
      body: JSON.stringify({ error: "internal_error", message: "An unexpected error occurred" }),
    });
  });
  await page.goto("/");
  await expect.poll(() => calls).toBeGreaterThan(0);

  await expect(page.getByTestId("max-days")).toHaveValue("7");
  await expect(page.getByTestId("min-score")).toHaveValue("60");
  await expect(page.getByTestId("max-pages")).toHaveValue("3");
  await expect(page.getByTestId("work-onsite")).toBeChecked();
  await expect(page.getByTestId("work-hybrid")).toBeChecked();
  await expect(page.locator(".error")).toHaveCount(0);
});
