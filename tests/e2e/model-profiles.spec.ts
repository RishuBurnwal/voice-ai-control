import { test, expect } from "@playwright/test";

test("model profiles save, select and exercise all three protocols through the real API", async ({
  page,
}) => {
  await page.addInitScript(() => {
    localStorage.setItem("ivr_api_base_url", "http://127.0.0.1:8766");
    localStorage.setItem("ivr_demo_mode", "0");
  });
  await page.goto("/settings");
  await expect(page.getByRole("heading", { name: "AI model profiles", exact: true })).toBeVisible();
  await page.getByLabel("Provider preset", { exact: true }).click();
  await page.getByRole("option", { name: "NVIDIA", exact: true }).click();
  await expect(page.getByLabel("Model API base URL")).toHaveValue(
    "https://integrate.api.nvidia.com/v1",
  );
  await page.getByLabel("Model name", { exact: true }).fill("Protocol test");
  await page.getByLabel("Model API base URL").fill("http://127.0.0.1:8766/v1");
  await page.getByLabel("Model ID", { exact: true }).fill("synthetic-model");
  await page.getByLabel("Model API key", { exact: true }).fill("synthetic-model-key");
  await page.getByLabel("Context window (tokens)").fill("8192");
  await page.getByLabel("Maximum output (tokens)").fill("512");
  await page.getByLabel("Thinking effort", { exact: true }).fill("high");
  const saveResponse = page.waitForResponse(
    (response) =>
      response.url().endsWith("/api/llm/profiles") && response.request().method() === "POST",
  );
  await page.getByRole("button", { name: "Save model profile", exact: true }).click();
  expect(JSON.stringify(await (await saveResponse).json())).not.toContain("synthetic-model-key");
  await expect(page.getByText("Model profile saved.", { exact: true })).toBeVisible();
  await expect(page.getByLabel("Model API key", { exact: true })).toHaveValue("");
  await page.getByRole("button", { name: "Use Protocol test as primary", exact: true }).click();
  await expect(page.getByText("Primary", { exact: true })).toBeVisible();
  for (const protocol of ["OpenAI Chat Completions", "Anthropic Messages", "OpenAI Responses"]) {
    await page.getByLabel("API protocol", { exact: true }).click();
    await page.getByRole("option", { name: protocol, exact: true }).click();
    await page.getByRole("button", { name: "Save model profile", exact: true }).click();
    await expect(page.getByText("Model profile saved.", { exact: true })).toBeVisible();
    await page.getByRole("button", { name: "Test Protocol test", exact: true }).click();
    await expect(
      page.getByText("Connection verified: Connection verified.", { exact: true }),
    ).toBeVisible();
  }
  await page.screenshot({
    path: "memory/evidence/FEATURE-model-profiles-after.png",
    fullPage: true,
  });
  await page.setViewportSize({ width: 375, height: 812 });
  await expect
    .poll(() => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth))
    .toBe(true);
  await page.screenshot({
    path: "memory/evidence/FEATURE-model-profiles-mobile.png",
    fullPage: true,
  });
  await page.reload();
  await expect(page.getByRole("button", { name: "Edit Protocol test", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Edit Protocol test", exact: true }).click();
  await expect(page.getByLabel("Model ID", { exact: true })).toHaveValue("synthetic-model");
  await expect(page.getByLabel("Model API key", { exact: true })).toHaveValue("");
});
