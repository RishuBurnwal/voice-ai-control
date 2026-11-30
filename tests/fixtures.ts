import { test as base, expect, type Page } from "@playwright/test";

export const API = "http://127.0.0.1:8765";
export const routes = [
  { path: "/", name: "overview", title: "Overview" },
  { path: "/calls", name: "calls", title: "Calls" },
  { path: "/calls/call_1000", name: "transcript", title: "Call detail" },
  { path: "/appointments", name: "appointments", title: "Appointments" },
  { path: "/setup", name: "setup", title: "Provider setup" },
  { path: "/settings", name: "settings", title: "Settings" },
];
export const viewports = [
  { name: "mobile", width: 375, height: 667 },
  { name: "tablet", width: 768, height: 1024 },
  { name: "desktop", width: 1440, height: 900 },
];

export const providers = [
  {
    id: "voipms",
    name: "VoIP.ms",
    capabilities: ["number_inventory", "session_sync"],
    fields: [
      { name: "VOIPMS_API_USERNAME", label: "API Username" },
      { name: "VOIPMS_API_PASSWORD", label: "API Password", secret: true },
      { name: "VOIPMS_DID", label: "Phone Number" },
      { name: "VOIPMS_SIP_USERNAME", label: "SIP Subaccount Username" },
      { name: "VOIPMS_SIP_PASSWORD", label: "SIP Subaccount Password", secret: true },
      { name: "VOIPMS_SIP_SERVER", label: "SIP Server" },
    ],
  },
];
export const calls = Array.from({ length: 12 }, (_, i) => ({
  id: `call_${1000 + i}`,
  from_number: `+1202555${String(1000 + i)}`,
  to_number: "+12025550100",
  duration: i === 0 ? 59.6 : 120 + i,
  provider: "voipms",
  outcome: ["completed", "transferred", "dropped"][i % 3],
  started_at: new Date(Date.UTC(2026, 8, 13, 11 - i)).toISOString(),
}));
const appointments = calls.map((call, i) => ({
  id: `appt_${i}`,
  caller_name: `Test Caller ${i + 1}`,
  phone: call.from_number,
  requested_at: new Date(Date.UTC(2026, 8, 14 + i, 14)).toISOString(),
  purpose: "Consultation",
  call_id: call.id,
}));

type Contract = { activeProvider: string; saves: unknown[] };
type Audit = { consoleErrors: string[]; pageErrors: string[]; networkErrors: string[] };

export const test = base.extend<{ contract: Contract; audit: Audit }>({
  contract: [
    async ({ page }, use) => {
      const state: Contract = { activeProvider: "voipms", saves: [] };
      await page.clock.setFixedTime(new Date("2026-09-13T12:00:00Z"));
      await page.addInitScript((api) => {
        if (localStorage.getItem("ivr_api_base_url") === null)
          localStorage.setItem("ivr_api_base_url", api);
        if (localStorage.getItem("ivr_demo_mode") === null)
          localStorage.setItem("ivr_demo_mode", "0");
      }, API);
      await page.route(`${API}/**`, async (route) => {
        const request = route.request();
        const url = new URL(request.url());
        const headers = {
          "Access-Control-Allow-Origin": "*",
          "Access-Control-Allow-Headers": "Content-Type",
          "Access-Control-Allow-Methods": "GET,POST,OPTIONS",
        };
        const fulfill = (body: unknown) => route.fulfill({ json: body, headers });
        if (request.method() === "OPTIONS") return route.fulfill({ status: 204, headers });
        if (url.pathname === "/api/admin/token")
          return fulfill({ token: "synthetic-contract-admin", source: "env" });
        if (url.pathname === "/api/llm/profiles")
          return fulfill({ items: [], primary_id: "", fallback_id: "", presets: [] });
        if (url.pathname === "/api/providers") return fulfill(providers);
        if (url.pathname === "/api/manual-phone/status")
          return fulfill({
            from_number: "+12025550100",
            inbound_number: "+12025550100",
            registration: "registered",
            voip_calling: true,
            international_calling: false,
            international_reason: null,
            domestic_prefix: null,
          });
        if (url.pathname === "/api/settings/provider") {
          if (request.method() === "POST") {
            const body = request.postDataJSON();
            state.saves.push(body);
            state.activeProvider = body.provider;
            return fulfill({ ok: true });
          }
          return fulfill({ provider: state.activeProvider });
        }
        const paginate = (items: unknown[]) => {
          const page = Number(url.searchParams.get("page") || 1);
          return {
            items: items.slice((page - 1) * 10, page * 10),
            page,
            total: items.length,
            total_pages: 2,
          };
        };
        if (url.pathname === "/api/calls") return fulfill(paginate(calls));
        if (url.pathname === "/api/appointments") return fulfill(paginate(appointments));
        if (url.pathname === "/api/appointments/export")
          return route.fulfill({
            headers,
            contentType: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            body: "QA download transport fixture; not a real workbook",
          });
        const call = calls.find((item) => url.pathname === `/api/calls/${item.id}`);
        if (call)
          return fulfill({
            ...call,
            transcript: [
              { speaker: "ai", text: "How can I help you?", at: call.started_at },
              { speaker: "caller", text: "Please book a consultation.", at: call.started_at },
            ],
          });
        return route.fulfill({
          status: 404,
          json: { detail: "Unknown contract fixture route" },
          headers,
        });
      });
      await use(state);
    },
    { auto: true },
  ],
  audit: [
    async ({ page }, use, testInfo) => {
      const audit: Audit = { consoleErrors: [], pageErrors: [], networkErrors: [] };
      page.on("console", (message) => {
        if (message.type() === "error") audit.consoleErrors.push(message.text());
      });
      page.on("pageerror", (error) => audit.pageErrors.push(error.message));
      page.on("response", (response) => {
        if (response.status() >= 400)
          audit.networkErrors.push(`${response.status()} ${response.url()}`);
      });
      page.on("requestfailed", (request) =>
        audit.networkErrors.push(`${request.failure()?.errorText} ${request.url()}`),
      );
      await use(audit);
      await testInfo.attach("browser-audit", {
        body: JSON.stringify(audit, null, 2),
        contentType: "application/json",
      });
    },
    { auto: true },
  ],
});

export { expect };
export async function visit(page: Page, path: string, title: string) {
  const response = await page.goto(path);
  expect(response?.status()).toBe(200);
  await expect(page.getByRole("heading", { name: title, exact: true })).toBeVisible();
  // Require real rendered content rather than capturing the loading skeleton.
  if (path === "/" || path === "/appointments")
    await expect(page.getByText("Test Caller 1", { exact: true })).toBeVisible();
  if (path === "/calls") await expect(page.getByRole("table")).toBeVisible();
  if (path.startsWith("/calls/"))
    await expect(page.getByText("Please book a consultation.")).toBeVisible();
  if (path === "/setup")
    await expect(page.getByRole("combobox", { name: "Provider", exact: true })).toBeVisible();
  if (path === "/settings") await expect(page.getByRole("switch")).toBeEnabled();
  await page.evaluate(() => document.fonts.ready);
}
export function assertClean(audit: Audit) {
  expect(audit.consoleErrors, "console errors").toEqual([]);
  expect(audit.pageErrors, "uncaught browser errors").toEqual([]);
  expect(audit.networkErrors, "failed network requests").toEqual([]);
}
