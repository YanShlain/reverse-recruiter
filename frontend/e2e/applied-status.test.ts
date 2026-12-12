import { expect, test } from "./fixtures";

// "applied" = CV sent. Set from the details panel's Status dropdown. Stubbed rows only
// (id "ap-1" never occurs in mock data), so the shared e2e backend is never changed.

const job = (extra: Record<string, unknown> = {}) => ({
  job_id: "ap-1",
  company: "Applied Stub Co",
  position: "Applied Stub Role",
  published: "2 hours ago",
  applicant_count: "5 applicants",
  employees_on_linkedin: 100,
  headcount_growth_pct: null,
  fast_growing: false,
  match_score: 80,
  location: "Kfar Saba, Central District, Israel",
  work_type: "Hybrid",
  salary: "—",
  url: "https://www.linkedin.com/jobs/view/ap-1/",
  lifecycle_status: null,
  progress_stage: null,
  already_applied: null,
  top_applicant: null,
  dimmed: false,
  interviews: [],
  ...extra,
});

test("Status dropdown marks a search result Applied; the row updates and is dimmed", async ({ page }) => {
  let status: string | null = null;
  const patches: unknown[] = [];
  await page.route(/\/api\/v1\/search\/?$/, (route) =>
    route.request().method() !== "POST"
      ? route.fallback()
      : route.fulfill({
          contentType: "application/x-ndjson",
          body:
            [
              { type: "start", total: 1 },
              { type: "chunk", jobs: [job()], processed: 1, total: 1 },
              { type: "done", total: 1 },
            ]
              .map((e) => JSON.stringify(e))
              .join("\n") + "\n",
        })
  );
  await page.route(/\/api\/v1\/pipeline\/ap-1$/, async (route) => {
    if (route.request().method() === "PATCH") {
      const body = route.request().postDataJSON();
      patches.push(body);
      status = body.lifecycle_status ?? status;
    }
    await route.fulfill({ contentType: "application/json", body: JSON.stringify(job({ lifecycle_status: status })) });
  });

  await page.goto("/");
  await page.getByTestId("search-button").click();
  const row = page.getByTestId("results-table").locator("tbody tr");
  await expect(row).toHaveCount(1);
  await expect(row).not.toHaveClass(/dimmed/);

  await row.locator(".link-btn").click();
  const select = page.getByTestId("details-status");
  await expect(select).toHaveValue(""); // "— not set —"
  await expect(select.locator("option:not([disabled])")).toHaveText([
    "In progress",
    "Applied (CV sent)",
    "Skipped",
    "Rejected",
  ]);

  await select.selectOption("applied");
  await expect.poll(() => patches).toEqual([{ lifecycle_status: "applied" }]);
  await expect(select).toHaveValue("applied");
  await expect(row.locator(".badge", { hasText: /^applied$/ })).toBeVisible();
  await expect(row).toHaveClass(/dimmed/);
});

test("the Pipeline page has an Applied tab listing applied jobs", async ({ page }) => {
  await page.route(/\/api\/v1\/pipeline\?/, (route) => {
    const lifecycle = new URL(route.request().url()).searchParams.get("lifecycle");
    const rows = lifecycle === "applied" ? [job({ lifecycle_status: "applied" })] : [];
    return route.fulfill({ contentType: "application/json", body: JSON.stringify(rows) });
  });
  await page.goto("/pipeline");
  const tab = page.getByRole("link", { name: "Applied", exact: true });
  await expect(tab).toBeVisible();
  await tab.click();
  await expect(tab).toHaveClass(/active/);
  await expect(page.locator("tbody tr")).toHaveCount(1);
  await expect(page.locator("tbody tr")).toContainText("Applied Stub Role");
});

test("Review queue confirms Applied; there is no Submitted tab and old links open Applied", async ({ page }) => {
  const confirms: unknown[] = [];
  const asked: (string | null)[] = [];
  await page.route(/\/api\/v1\/pipeline\?/, (route) => {
    const lifecycle = new URL(route.request().url()).searchParams.get("lifecycle");
    asked.push(lifecycle);
    const rows = lifecycle === "in_progress" ? [job({ lifecycle_status: "in_progress" })] : [];
    return route.fulfill({ contentType: "application/json", body: JSON.stringify(rows) });
  });
  await page.route(/\/api\/v1\/pipeline\/confirm$/, (route) => {
    confirms.push(route.request().postDataJSON());
    return route.fulfill({ contentType: "application/json", body: "[]" });
  });

  await page.goto("/pipeline?filter=in_progress");
  await expect(page.getByRole("link", { name: "Submitted", exact: true })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Confirm submitted" })).toHaveCount(0);
  await page.locator("tbody tr input[type=checkbox]").check();
  await page.getByRole("button", { name: "Confirm applied" }).click();
  await expect.poll(() => confirms).toEqual([{ job_ids: ["ap-1"], action: "applied" }]);

  await page.goto("/pipeline?filter=submitted");
  await expect(page.getByRole("link", { name: "Applied", exact: true })).toHaveClass(/active/);
  await expect.poll(() => asked.at(-1)).toBe("applied");
});
