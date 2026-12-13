import { expect, test } from "./fixtures";

// Favicon (docs/progress-status-column/design.md: scenario 7, FM-18, FR-1, Flow 1 step 1).

const ICON = 'head link[rel="icon"][type="image/svg+xml"][href="/favicon.svg"]';

test("scenario 7 / FM-18: every page links the SVG favicon and the UI serves it", async ({ page }) => {
  // The Pipeline page reads the list; answer it so the shared backend is never involved.
  await page.route(/\/api\/v1\/pipeline(\?.*)?$/, (route) =>
    route.request().method() === "GET"
      ? route.fulfill({ status: 200, contentType: "application/json", body: "[]" })
      : route.fallback()
  );
  for (const path of ["/", "/pipeline"]) {
    await page.goto(path);
    await expect(page.locator(ICON)).toHaveCount(1);
  }

  const resp = await page.request.get("/favicon.svg");
  expect(resp.status()).toBe(200);
  expect(resp.headers()["content-type"]).toContain("image/svg+xml");
  const body = await resp.text();
  expect(body).toContain("<svg");
  expect(body).toContain('xmlns="http://www.w3.org/2000/svg"');
  expect(body).toContain("viewBox");
  expect(body.toLowerCase()).not.toContain("<script");
  expect(new TextEncoder().encode(body).length).toBeLessThan(2048);
});
