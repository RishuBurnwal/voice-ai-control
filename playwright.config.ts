import { defineConfig, devices } from "@playwright/test";
import { resolve } from "node:path";

const production = process.env["QA_PRODUCTION"] === "1";
const port = production ? 4174 : 4173;
const baseURL = `http://127.0.0.1:${port}`;

export default defineConfig({
  testDir: "./tests",
  testMatch: "**/*.spec.ts",
  outputDir: "test-results/runs",
  timeout: 30000,
  expect: { timeout: 10000 },
  fullyParallel: true,
  workers: 3,
  retries: 1,
  forbidOnly: !!process.env["CI"],
  reporter: [
    ["list"],
    ["html", { open: "never" }],
    ["json", { outputFile: "test-results/results.json" }],
  ],
  use: {
    baseURL,
    locale: "en-US",
    timezoneId: "UTC",
    viewport: { width: 1440, height: 900 },
    trace: "on-first-retry",
    screenshot: "only-on-failure",
    video: "retain-on-failure",
  },
  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } },
    },
    {
      name: "webkit",
      use: { ...devices["Desktop Safari"], viewport: { width: 1440, height: 900 } },
    },
    {
      name: "firefox",
      use: { ...devices["Desktop Firefox"], viewport: { width: 1440, height: 900 } },
    },
  ],
  webServer: [
    {
      command: production
        ? "node .output/server/index.mjs"
        : `node node_modules/vite/bin/vite.js --host 127.0.0.1 --port ${port} --strictPort`,
      // A static asset can be ready before the Nitro SSR worker exists.
      url: `${baseURL}/`,
      env: production ? { HOST: "127.0.0.1", PORT: String(port) } : { HOST: "127.0.0.1" },
      stdout: "pipe",
      reuseExistingServer: false,
      timeout: 120000,
    },
    {
      command: `"${resolve(process.platform === "win32" ? ".venv/Scripts/python.exe" : ".venv/bin/python")}" tests/provider_server.py`,
      url: "http://127.0.0.1:8766/api/providers",
      reuseExistingServer: false,
      timeout: 30000,
    },
  ],
});
