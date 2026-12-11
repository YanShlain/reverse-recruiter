import { test as base, expect } from "@playwright/test";

/**
 * Shared Playwright fixture (docs/jobs-table-sqlite/design.md, Trap 36).
 *
 * The backend keeps one DATA_DIR for the whole `npm test` run, so a search in one spec would
 * pre-fill the Search form in the next one. Every spec except last-search.test.ts imports `test`
 * from here: `GET /api/v1/search/last` always answers `null`, so the form starts with defaults.
 */
export const test = base.extend({
  page: async ({ page }, use) => {
    await page.route(/\/api\/v1\/search\/last$/, (route) =>
      route.request().method() === "GET"
        ? route.fulfill({ status: 200, contentType: "application/json", body: "null" })
        : route.fallback()
    );
    await use(page);
  },
});

export { expect };
