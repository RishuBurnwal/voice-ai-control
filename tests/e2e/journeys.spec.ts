import { test, expect, visit, assertClean } from "../fixtures";

test("calls pagination, filtering and transcript navigation", async ({ page, audit }) => {
  await visit(page, "/calls", "Calls");
  await page.getByRole("button", { name: "Next", exact: true }).click();
  await expect(page.getByText("Page 2 of 2")).toBeVisible();
  await expect(page.locator("tbody tr")).toHaveCount(2);
  await page.getByRole("combobox", { name: "Outcome", exact: true }).click();
  await page.getByRole("option", { name: "Completed", exact: true }).click();
  await expect(page.getByText("Page 1 of 2")).toBeVisible();
  await expect(page.locator("tbody tr")).toHaveCount(4);
  await page.locator("tbody a").first().click();
  await expect(page.getByRole("heading", { name: "Transcript", exact: true })).toBeVisible();
  await page.getByRole("link", { name: "Back to calls" }).click();
  await expect(page.getByRole("heading", { name: "Calls", exact: true })).toBeVisible();
  assertClean(audit);
});

test("provider form validates, masks and clears saved credentials", async ({
  page,
  contract,
  audit,
}) => {
  await visit(page, "/setup", "Provider setup");
  await page.getByRole("combobox", { name: "Provider", exact: true }).click();
  await page.getByRole("option", { name: "VoIP.ms", exact: true }).click();
  await expect(page.getByRole("button", { name: "Save & connect" })).toBeDisabled();
  await page.getByLabel("API Username", { exact: true }).fill("synthetic-api-user");
  await page.getByLabel("API Password", { exact: true }).fill("synthetic-secret");
  await page.getByLabel("Phone Number", { exact: true }).fill("+15550100123");
  await page.getByLabel("SIP Subaccount Username", { exact: true }).fill("100001_agent");
  await page.getByLabel("SIP Subaccount Password", { exact: true }).fill("synthetic-sip-secret");
  await page.getByLabel("SIP Server", { exact: true }).fill("atlanta.voip.ms");
  await expect(page.getByLabel("API Password", { exact: true })).toHaveAttribute("type", "password");
  await page.getByRole("button", { name: "Show VOIPMS_API_PASSWORD" }).click();
  await expect(page.getByLabel("API Password", { exact: true })).toHaveAttribute("type", "text");
  await page.getByRole("button", { name: "Save & connect" }).click();
  await expect.poll(() => contract.saves.length).toBe(1);
  await expect(page.getByLabel("API Password", { exact: true })).toHaveValue("");
  await expect(page.getByLabel("API Password", { exact: true })).toHaveAttribute(
    "type",
    "password",
  );
  assertClean(audit);
});

test("settings rejects unsafe URL schemes", async ({ page, audit }) => {
  await visit(page, "/settings", "Settings");
  await page.getByLabel("API base URL").fill("javascript:alert(1)");
  await page.getByRole("button", { name: "Save URL" }).click();
  await expect(page.getByRole("alert")).toContainText(/https?|URL/i);
  expect(await page.evaluate(() => localStorage.getItem("ivr_api_base_url"))).not.toBe(
    "javascript:alert(1)",
  );
  assertClean(audit);
});

test("demo setting persists across navigation without hydration errors", async ({
  page,
  audit,
}) => {
  await visit(page, "/settings", "Settings");
  await page.getByRole("switch").click();
  await expect(page.getByLabel("Using demo data")).toBeChecked();
  await page.getByRole("link", { name: "Overview", exact: true }).click();
  await page.getByRole("link", { name: "Settings", exact: true }).click();
  await expect(page.getByLabel("Using demo data")).toBeChecked();
  assertClean(audit);
});

test("appointment date filters and download transport", async ({ page, audit }) => {
  await visit(page, "/appointments", "Appointments");
  await page.getByLabel("Requested from").fill("2026-09-20");
  await expect(page.getByText("Test Caller 1", { exact: true })).toBeHidden();
  await page.getByRole("button", { name: "Clear filters" }).click();
  await expect(page.getByText("Test Caller 1", { exact: true })).toBeVisible();
  const downloading = page.waitForEvent("download");
  await page.getByRole("button", { name: "Export to Excel" }).click();
  const download = await downloading;
  expect(download.suggestedFilename()).toBe("appointments.xlsx");
  expect(await download.failure()).toBeNull();
  assertClean(audit);
});

test("duration rounds across the minute boundary", async ({ page }) => {
  await visit(page, "/calls", "Calls");
  await expect(page.locator("tbody tr").first().locator("td").nth(3)).toHaveText("1:00");
});

test("invalid fractional pagination is normalized", async ({ page }) => {
  await page.goto("/calls?page=1.5");
  await expect(page.getByText("Page 1 of 2")).toBeVisible();
});
