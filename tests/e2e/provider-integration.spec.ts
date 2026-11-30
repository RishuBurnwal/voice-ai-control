import { test, expect, visit, assertClean } from "../fixtures";

test("real provider catalog and authenticated credential save", async ({
  page,
  request,
  audit,
}) => {
  const api = "http://127.0.0.1:8766";
  const denied = await request.post(`${api}/api/settings/provider`, { data: {} });
  expect(denied.status()).toBe(401);
  await visit(page, "/settings", "Settings");
  await page.getByLabel("API base URL").fill(api);
  await page.getByRole("button", { name: "Save URL", exact: true }).click();
  await page.getByLabel("Admin API token", { exact: true }).fill("synthetic-browser-admin");
  await page.getByRole("button", { name: "Save admin token", exact: true }).click();
  await expect(page.getByLabel("Admin API token", { exact: true })).toHaveValue("");
  await page.getByRole("link", { name: "Provider setup", exact: true }).click();
  await page.getByRole("combobox", { name: "Provider", exact: true }).click();
  await page.getByRole("option", { name: "VoIP.ms", exact: true }).click();
  await page.getByLabel("API Username", { exact: true }).fill("synthetic-api-user");
  await page.getByLabel("API Password", { exact: true }).fill("synthetic-provider-token");
  await page.getByLabel("Phone Number", { exact: true }).fill("+15550100123");
  await page.getByLabel("SIP Subaccount Username", { exact: true }).fill("100001_agent");
  await page.getByLabel("SIP Subaccount Password", { exact: true }).fill("synthetic-sip-token");
  await page.getByLabel("SIP Server", { exact: true }).fill("atlanta.voip.ms");
  const saved = page.waitForResponse(
    (response) =>
      response.url() === `${api}/api/settings/provider` && response.request().method() === "POST",
  );
  await page.getByRole("button", { name: "Save & connect" }).click();
  const response = await saved;
  expect(response.status()).toBe(200);
  expect(await response.text()).not.toContain("synthetic-provider-token");
  await expect(page.getByText("VoIP.ms settings saved.")).toBeVisible();
  await expect(page.getByLabel("API Password", { exact: true })).toHaveValue("");
  await page.reload();
  await expect(page.getByText("Active: VoIP.ms")).toBeVisible();
  expect(await page.evaluate(() => localStorage.getItem("ivr_api_base_url"))).toBe(api);
  assertClean(audit);
});
