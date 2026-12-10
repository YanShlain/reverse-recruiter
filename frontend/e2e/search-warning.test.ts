import { expect, test } from "@playwright/test";

// The mock backend never drops filters, so the stream is faked here.
const WARNING = 'LinkedIn ignored the location filter, so "Haifa" was added to the search keywords instead.';

const ndjson = (...events: object[]) => events.map((e) => JSON.stringify(e)).join("\n") + "\n";

test("a search warning is shown and cleared by the next search", async ({ page }) => {
  let first = true;
  await page.route("**/api/v1/search/", async (route) => {
    const start = { type: "start", total: 0, ...(first ? { warnings: [WARNING] } : {}) };
    first = false;
    await route.fulfill({
      contentType: "application/x-ndjson",
      body: ndjson(start, { type: "done", total: 0 }),
    });
  });
  await page.goto("/");

  await page.getByTestId("search-button").click();
  await expect(page.getByTestId("search-warning")).toHaveText(WARNING);

  await page.getByTestId("search-button").click();
  await expect(page.getByTestId("search-warning")).toHaveCount(0);
});
