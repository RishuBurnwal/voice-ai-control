import { test, expect } from "../fixtures";

test("live page offers same-page calling, not a phone iframe", async ({ page }) => {
  await page.goto("/live");
  await expect(page.getByRole("heading", { name: "Live AI call", exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: /Start calling/i })).toBeVisible();
  await expect(page.locator("iframe")).toHaveCount(0);
});
