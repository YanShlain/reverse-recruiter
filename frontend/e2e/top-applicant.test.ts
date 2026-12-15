import { expect, test } from "./fixtures";

test("tagged jobs show Top applicant in the results table", async ({ page }) => {
  await page.goto("/");
  await page.getByTestId("min-score").fill("");
  await page.getByTestId("search-button").click();

  const row = (title: string) => page.getByRole("row").filter({ hasText: title });
  await expect(row("Role 1001").getByTestId("top-applicant-tag")).toBeVisible();
  await expect(row("Role 1001").getByTestId("top-applicant-tag")).toHaveCSS(
    "background-color",
    "rgb(212, 237, 218)"
  );
  await expect(row("Role 1003")).toBeVisible();
  await expect(row("Role 1003").getByTestId("top-applicant-tag")).toHaveCount(0);
});
