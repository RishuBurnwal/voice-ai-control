import { test, expect } from "@playwright/test";

const API_BASE = "http://127.0.0.1:8766";
const PROVIDER_BUTTONS = [
  "ChatGPT (OpenAI)",
  "Groq",
  "Claude (Anthropic)",
  "Perplexity",
  "Gemini",
  "NVIDIA",
  "Other",
];

test("AI Agents API fetches live models, saves the chosen one, and selects a primary", async ({
  page,
}) => {
  await page.addInitScript(() => {
    localStorage.setItem("ivr_api_base_url", "http://127.0.0.1:8766");
    localStorage.setItem("ivr_demo_mode", "0");
  });
  await page.goto("/settings");
  await expect(page.getByRole("heading", { name: "AI Agents API", exact: true })).toBeVisible();

  // The default provider row covers the four headline APIs plus the custom escape hatch.
  const providers = page.getByRole("group", { name: "Provider" });
  for (const name of PROVIDER_BUTTONS) {
    await expect(providers.getByRole("button", { name, exact: true })).toBeVisible();
  }
  await providers.getByRole("button", { name: "NVIDIA", exact: true }).click();
  await expect(page.getByText("https://integrate.api.nvidia.com/v1")).toBeVisible();

  // A custom endpoint exercises the "Other" section end to end.
  await providers.getByRole("button", { name: "Other", exact: true }).click();
  await page.getByLabel("Key name", { exact: true }).fill("Protocol test");
  await page.getByLabel("Model API base URL").fill(`${API_BASE}/v1`);
  await page.getByLabel("Model API key", { exact: true }).fill("synthetic-model-key");
  await page.getByLabel("Model API protocol", { exact: true }).click();
  await page.getByRole("option", { name: "OpenAI Chat Completions", exact: true }).click();

  // The model list comes from the provider itself, not from the form.
  await page.getByRole("button", { name: "Fetch models", exact: true }).click();
  await expect(page.getByText(/Fetched \d+ live models/)).toBeVisible();
  await page.getByLabel("Model", { exact: true }).click();
  await page.getByRole("option", { name: "synthetic-model-mini", exact: true }).click();

  const saveResponse = page.waitForResponse(
    (response) =>
      response.url().endsWith("/api/llm/profiles") && response.request().method() === "POST",
  );
  await page.getByRole("button", { name: "Save model", exact: true }).click();
  expect(JSON.stringify(await (await saveResponse).json())).not.toContain("synthetic-model-key");
  await expect(page.getByText("Saved Protocol test with model synthetic-model-mini.", { exact: true })).toBeVisible();
  await expect(page.getByLabel("Model API key", { exact: true })).toHaveValue("");

  // The stored key is reused, so an operator never has to paste it twice.
  await page.getByRole("button", { name: "Fetch models", exact: true }).click();
  await expect(page.getByText(/Fetched \d+ live models/)).toBeVisible();

  // All three wire protocols still run through the real API.
  for (const protocol of ["OpenAI Chat Completions", "Anthropic Messages", "OpenAI Responses"]) {
    await page.getByLabel("Model API protocol", { exact: true }).click();
    await page.getByRole("option", { name: protocol, exact: true }).click();
    await page.getByRole("button", { name: "Save model", exact: true }).click();
    await expect(
      page.getByText("Saved Protocol test with model synthetic-model-mini.", { exact: true }),
    ).toBeVisible();
    await page.getByRole("button", { name: "Test Protocol test", exact: true }).click();
    await expect(
      page.getByText("Connection verified: Connection verified.", { exact: true }),
    ).toBeVisible();
  }

  await page.getByRole("button", { name: "Use Protocol test as primary", exact: true }).click();
  await expect(page.getByText("Primary", { exact: true })).toBeVisible();

  await page.reload();
  await page.getByRole("button", { name: "Edit Protocol test", exact: true }).click();
  await expect(page.getByLabel("Model", { exact: true })).toHaveValue("synthetic-model-mini");
  await expect(page.getByLabel("Model API base URL")).toHaveValue(`${API_BASE}/v1`);
  await expect(page.getByLabel("Model API key", { exact: true })).toHaveValue("");

  await page.screenshot({
    path: "memory/evidence/FEATURE-ai-agents-api-after.png",
    fullPage: true,
  });
  await page.setViewportSize({ width: 375, height: 812 });
  await expect
    .poll(() => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth))
    .toBe(true);
  await page.screenshot({
    path: "memory/evidence/FEATURE-ai-agents-api-mobile.png",
    fullPage: true,
  });
});
