/**
 * API client for the AI Voice IVR backend.
 *
 * Product decisions made autonomously (see CHANGELOG.md):
 * - The base API URL is editable at runtime and stored in localStorage
 *   (key: `ivr_api_base_url`), seeded from VITE_IVR_API_URL when present.
 * - "Demo data" mode (localStorage key `ivr_demo_mode`) serves mock responses
 *   that match the documented contract exactly, so the dashboard is usable
 *   before the backend is deployed. Turn it off to hit the real backend.
 * - The active provider is reported by GET /api/settings/provider when the
 *   backend supports it; if that route 404s we fall back to a locally cached
 *   value written after a successful save.
 */

export const API_URL_KEY = "ivr_api_base_url";
export const DEMO_KEY = "ivr_demo_mode";
const ACTIVE_PROVIDER_CACHE = "ivr_active_provider";

export type CredentialField = {
  name: string;
  label?: string;
  type?: string;
  secret?: boolean;
  placeholder?: string;
};

export type Provider = {
  id: string;
  name: string;
  description?: string;
  /**
   * What this provider can actually do. Providers are independent, so a panel is shown
   * only when the active provider declares the capability behind it - never because some
   * other provider happens to be configured.
   */
  capabilities?: string[];
  fields: CredentialField[];
};

export type CallOutcome = "completed" | "transferred" | "dropped" | string;

export type Call = {
  id: string;
  from_number: string;
  to_number: string;
  duration: number;
  provider: string;
  outcome: CallOutcome;
  started_at: string;
  direction?: string;
  status?: string;
  kind?: string;
  provider_call_id?: string;
  session_date?: string;
  session_call_id?: string;
  recording_available?: boolean;
};

export type TranscriptTurn = {
  speaker: "caller" | "ai" | "human_agent" | string;
  text: string;
  at?: string;
  start?: number;
};

export type CallDetail = Call & { transcript: TranscriptTurn[] };

export type Appointment = {
  id: string;
  caller_name: string;
  phone: string;
  requested_at: string;
  purpose: string;
  call_id: string;
};

export type Paginated<T> = {
  items: T[];
  page: number;
  total_pages: number;
  total: number;
};

/* ------------------------------ config ------------------------------ */

export function getApiBaseUrl(): string {
  if (typeof window === "undefined") return "";
  const stored = window.localStorage.getItem(API_URL_KEY);
  if (stored) return stored;
  return (import.meta.env["VITE_IVR_API_URL"] as string | undefined) ?? "http://127.0.0.1:8000";
}

export function setApiBaseUrl(url: string) {
  const value = url.trim();
  if (value) {
    let parsed: URL;
    try {
      parsed = new URL(value);
    } catch {
      throw new ApiError("Enter a valid HTTP or HTTPS URL.");
    }
    if (
      !["http:", "https:"].includes(parsed.protocol) ||
      parsed.username ||
      parsed.password ||
      parsed.search ||
      parsed.hash
    )
      throw new ApiError(
        "Use an HTTP or HTTPS URL without credentials, query parameters or a fragment.",
      );
  }
  window.localStorage.setItem(API_URL_KEY, value.replace(/\/+$/, ""));
  // The token is stored per backend URL, so a new URL needs a fresh lookup.
  bootstrap = null;
}

function adminTokenKey(): string {
  return `ivr_admin:${getApiBaseUrl()}`;
}

/** Remembers where the stored token came from, so Settings can say so after a reload. */
const ADMIN_ORIGIN_KEY = "ivr_admin_origin";

function storedOrigin(): "typed" | "env" | null {
  if (typeof window === "undefined") return null;
  const value = window.sessionStorage.getItem(ADMIN_ORIGIN_KEY);
  return value === "typed" || value === "env" ? value : null;
}

/**
 * Where this tab's admin token came from.
 *
 * - `session`: already here, with no record of where it came from.
 * - `typed`: the operator entered one by hand, which overrides everything else.
 * - `env`: fetched from the backend, which read it out of `.env`.
 * - `missing-env`: the backend is reachable but `ADMIN_API_TOKEN` is not set.
 * - `remote`: the backend refused to hand it out, because this browser is not local.
 * - `unavailable`: no API URL configured, demo data on, or the backend is unreachable.
 */
export type AdminTokenSource =
  "session" | "typed" | "env" | "missing-env" | "remote" | "unavailable";

let bootstrap: Promise<AdminTokenSource> | null = null;

export function getAdminToken(): string {
  return typeof window === "undefined"
    ? ""
    : (window.sessionStorage.getItem(adminTokenKey()) ?? "");
}

export function setAdminToken(token: string) {
  const value = token.trim();
  window.sessionStorage.setItem(adminTokenKey(), value);
  if (value) window.sessionStorage.setItem(ADMIN_ORIGIN_KEY, "typed");
  else window.sessionStorage.removeItem(ADMIN_ORIGIN_KEY);
  // A token the operator typed is the answer for this tab; stop looking for another one.
  bootstrap = value ? Promise.resolve("typed") : null;
}

async function loadAdminToken(): Promise<AdminTokenSource> {
  if (typeof window === "undefined") return "unavailable";
  if (getAdminToken()) return storedOrigin() ?? "session";
  const base = getApiBaseUrl();
  if (!base || isDemoMode()) return "unavailable";
  let response: Response;
  try {
    response = await fetch(`${base}/api/admin/token`, {
      headers: { Accept: "application/json" },
    });
  } catch {
    // The backend is down or the URL is wrong; the page says so on its own.
    return "unavailable";
  }
  if (response.status === 503) return "missing-env";
  if (!response.ok) return "remote";
  const body = (await response.json().catch(() => null)) as {
    token?: string;
  } | null;
  if (!body?.token) return "missing-env";
  window.sessionStorage.setItem(adminTokenKey(), body.token);
  window.sessionStorage.setItem(ADMIN_ORIGIN_KEY, "env");
  return "env";
}

/**
 * Resolve the admin token once, from `.env` through the API, before the first request.
 *
 * The token is deliberately not baked into the bundle, so the only thing that can hand it
 * over is the backend - and it will only do that for a caller it can see is on this
 * machine. Without this the operator has to paste a secret out of `.env` into every tab.
 */
export function ensureAdminToken(): Promise<AdminTokenSource> {
  bootstrap ??= loadAdminToken();
  return bootstrap;
}

function authHeaders(): Record<string, string> {
  const token = getAdminToken();
  return token ? { Authorization: `Bearer ${token}` } : {};
}

export function isDemoMode(): boolean {
  if (typeof window === "undefined") return false;
  return window.localStorage.getItem(DEMO_KEY) === "1";
}

export function setDemoMode(on: boolean) {
  window.localStorage.setItem(DEMO_KEY, on ? "1" : "0");
  // Leaving demo data means the real backend may have a token to hand over.
  bootstrap = null;
}

export function getCachedActiveProvider(): { provider: string } | null {
  if (typeof window === "undefined") return null;
  const raw = window.localStorage.getItem(ACTIVE_PROVIDER_CACHE);
  return raw ? { provider: raw } : null;
}

export function cacheActiveProvider(provider: string) {
  window.localStorage.setItem(ACTIVE_PROVIDER_CACHE, provider);
}

/* ------------------------------ fetch ------------------------------ */

export class ApiError extends Error {}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const base = getApiBaseUrl();
  if (!base) {
    throw new ApiError(
      "No backend API URL is configured. Add it in Settings, or switch on demo data.",
    );
  }
  let res: Response;
  try {
    // The token comes from `.env` via the API, so the very first call waits for it.
    // Every later call resolves immediately.
    await ensureAdminToken();
    res = await fetch(`${base}${path}`, {
      ...init,
      signal: init?.signal ?? AbortSignal.timeout(8000),
      headers: {
        "Content-Type": "application/json",
        ...authHeaders(),
        ...(init?.headers ?? {}),
      },
    });
  } catch {
    throw new ApiError(`Could not reach the backend at ${base}. Check the URL in Settings.`);
  }
  if (!res.ok) {
    let detail = "";
    try {
      detail = (await res.text()).slice(0, 300);
    } catch {
      /* ignore */
    }
    throw new ApiError(`Backend returned ${res.status} for ${path}${detail ? `: ${detail}` : ""}`);
  }
  return (await res.json()) as T;
}

/* --------------------------- mock backend --------------------------- */

export type ManualPhoneStatus = {
  from_number: string;
  inbound_number?: string;
  registration?: string;
  voip_calling: boolean;
  international_calling: boolean;
  international_reason?: string | null;
  domestic_prefix: string | null;
};

export function fetchManualPhoneStatus() {
  return request<ManualPhoneStatus>("/api/manual-phone/status");
}

export type SipCredentials = {
  username: string;
  password: string;
  server: string;
  websocket: string;
  caller_id?: string;
  stun?: string[];
};

export function registerManualPhone() {
  return request<{
    permissions: ManualPhoneStatus;
    sip_info: SipCredentials;
  }>("/api/manual-phone/register", { method: "POST", body: "{}" });
}

const MOCK_PROVIDERS: Provider[] = [
  {
    id: "twilio",
    name: "Twilio",
    fields: [
      { name: "account_sid", label: "Account SID" },
      { name: "auth_token", label: "Auth Token", secret: true },
      {
        name: "phone_number",
        label: "Phone Number",
        placeholder: "+15551234567",
      },
    ],
  },
];

const OUTCOMES: CallOutcome[] = ["completed", "transferred", "dropped"];

const MOCK_CALLS: Call[] = Array.from({ length: 43 }, (_, i) => {
  const started = new Date(Date.now() - i * 3.7 * 3600 * 1000);
  return {
    id: `call_${1000 + i}`,
    from_number: `+1555${String(2000000 + i * 7919).slice(0, 7)}`,
    to_number: "+15550101999",
    duration: 45 + ((i * 37) % 400),
    // Index by the array's real length: a hardcoded modulus goes out of range the moment
    // the provider list changes, and the non-null assertion would hide the undefined.
    provider: MOCK_PROVIDERS[i % MOCK_PROVIDERS.length]!.id,
    outcome: OUTCOMES[i % 3]!,
    started_at: started.toISOString(),
    direction: i % 2 === 0 ? "inbound" : "outbound",
    kind:
      i % 5 === 0 ? "test" : i % 7 === 0 ? "unanswered" : i % 4 === 0 ? "disconnected" : "ended",
    recording_available: i % 2 === 0,
  };
});

const MOCK_APPOINTMENTS: Appointment[] = Array.from({ length: 17 }, (_, i) => ({
  id: `appt_${200 + i}`,
  caller_name: ["Dana Reed", "Luis Ortega", "Priya Nair", "Sam Whitfield", "Ada Kim"][i % 5]!,
  phone: MOCK_CALLS[i]!.from_number,
  requested_at: new Date(Date.now() + (i + 1) * 26 * 3600 * 1000).toISOString(),
  purpose: ["Dental cleaning", "Consultation", "Follow-up visit", "Estimate walkthrough"][i % 4]!,
  call_id: MOCK_CALLS[i]!.id,
}));

function mockTranscript(call: Call): TranscriptTurn[] {
  const turns: TranscriptTurn[] = [
    {
      speaker: "ai",
      text: "Thanks for calling Northside Clinic. How can I help you today?",
    },
    {
      speaker: "caller",
      text: "Hi, I'd like to book an appointment for next week.",
    },
    { speaker: "ai", text: "Of course. What day works best for you?" },
    { speaker: "caller", text: "Tuesday afternoon if you have anything." },
  ];
  if (call.outcome === "transferred") {
    turns.push(
      {
        speaker: "ai",
        text: "Let me bring in a team member who can confirm that for you.",
      },
      {
        speaker: "human_agent",
        text: "Hi there, this is Marcy. I can get Tuesday at 3pm booked.",
      },
      { speaker: "caller", text: "Perfect, thank you." },
    );
  } else if (call.outcome === "dropped") {
    turns.push({ speaker: "caller", text: "[call disconnected]" });
  } else {
    turns.push(
      {
        speaker: "ai",
        text: "You're booked for Tuesday at 3:00 PM. Anything else?",
      },
      { speaker: "caller", text: "That's all, thanks." },
    );
  }
  const t0 = new Date(call.started_at).getTime();
  return turns.map((turn, i) => ({
    ...turn,
    at: new Date(t0 + i * 9000).toISOString(),
  }));
}

function paginate<T>(items: T[], page: number, perPage = 10): Paginated<T> {
  const start = (page - 1) * perPage;
  return {
    items: items.slice(start, start + perPage),
    page,
    total_pages: Math.max(1, Math.ceil(items.length / perPage)),
    total: items.length,
  };
}

const delay = (ms = 350) => new Promise((r) => setTimeout(r, ms));

/* ------------------------------- API ------------------------------- */

export async function fetchProviders(): Promise<Provider[]> {
  if (isDemoMode()) {
    await delay();
    return MOCK_PROVIDERS;
  }
  const data = await request<Provider[] | { providers: Provider[] }>("/api/providers");
  return Array.isArray(data) ? data : data.providers;
}

export async function saveProvider(provider: string, credentials: Record<string, string>) {
  if (isDemoMode()) {
    await delay(600);
    cacheActiveProvider(provider);
    return { ok: true };
  }
  const res = await request<{ ok?: boolean }>("/api/settings/provider", {
    method: "POST",
    body: JSON.stringify({ provider, credentials }),
  });
  cacheActiveProvider(provider);
  return res;
}

export type ActiveProvider = { provider: string; phone_number: string };

export async function fetchActiveProvider(): Promise<ActiveProvider | null> {
  if (isDemoMode()) {
    await delay(200);
    const cached = getCachedActiveProvider();
    return cached ? { ...cached, phone_number: "" } : null;
  }
  try {
    const res = await request<{
      provider?: string | null;
      phone_number?: string | null;
    }>("/api/settings/provider");
    if (res?.provider) {
      cacheActiveProvider(res.provider);
      return { provider: res.provider, phone_number: res.phone_number ?? "" };
    }
    return null;
  } catch {
    // Backend may not expose a GET for this; fall back to the local cache.
    const cached = getCachedActiveProvider();
    return cached ? { ...cached, phone_number: "" } : null;
  }
}

export async function fetchCalls(page = 1): Promise<Paginated<Call>> {
  if (isDemoMode()) {
    await delay();
    return paginate(MOCK_CALLS, page);
  }
  const data = await request<Paginated<Call> | Call[]>(`/api/calls?page=${page}`);
  return Array.isArray(data)
    ? { items: data, page, total_pages: 1, total: data.length }
    : { ...data, items: data.items ?? [] };
}

export async function logManualCall(session: {
  call_id: string;
  from_number: string;
  to_number: string;
  status: string;
  duration_seconds?: number;
  ended_reason?: string;
  created_at?: string;
  ended_at?: string;
}): Promise<void> {
  if (isDemoMode()) return;
  await request("/api/calls/log", {
    method: "POST",
    signal: AbortSignal.timeout(20000),
    body: JSON.stringify({
      ...session,
      provider: "voipms",
      direction: "outbound",
    }),
  });
}

export async function saveLiveTranscript(
  callId: string,
  turns: { speaker: string; text: string; start: number }[],
): Promise<void> {
  if (isDemoMode() || !turns.length) return;
  await request(`/api/calls/${encodeURIComponent(callId)}/transcript`, {
    method: "POST",
    body: JSON.stringify({ turns }),
  });
}

export async function uploadCallRecording(callId: string, blob: Blob): Promise<void> {
  if (isDemoMode()) return;
  const base = getApiBaseUrl();
  if (!base) return;
  await ensureAdminToken();
  const res = await fetch(`${base}/api/calls/${encodeURIComponent(callId)}/recording`, {
    method: "POST",
    headers: authHeaders(),
    body: blob,
    signal: AbortSignal.timeout(60000),
  });
  if (!res.ok) throw new ApiError("Could not store the call recording");
}

export async function deleteCalls(ids: string[]): Promise<{ deleted: number }> {
  if (isDemoMode()) {
    await delay();
    return { deleted: ids.length };
  }
  return request<{ deleted: number }>("/api/calls/delete", {
    method: "POST",
    body: JSON.stringify({ ids }),
  });
}

export async function fetchCall(id: string): Promise<CallDetail> {
  if (isDemoMode()) {
    await delay();
    const call = MOCK_CALLS.find((c) => c.id === id);
    if (!call) throw new ApiError(`Call ${id} was not found.`);
    return { ...call, transcript: mockTranscript(call) };
  }
  const data = await request<CallDetail>(`/api/calls/${encodeURIComponent(id)}`);
  return { ...data, transcript: data.transcript ?? [] };
}

export async function fetchAppointments(page = 1): Promise<Paginated<Appointment>> {
  if (isDemoMode()) {
    await delay();
    return paginate(MOCK_APPOINTMENTS, page);
  }
  const data = await request<Paginated<Appointment> | Appointment[]>(
    `/api/appointments?page=${page}`,
  );
  return Array.isArray(data)
    ? { items: data, page, total_pages: 1, total: data.length }
    : { ...data, items: data.items ?? [] };
}

export type AgentConfig = {
  id: string;
  name: string;
  company_name: string;
  role: string;
  language: string;
  personality: string;
  system_prompt: string;
  greeting: string;
  instructions: string;
  objectives: string;
  fallback_message: string;
  closing_message: string;
  compiled_prompt?: string;
};

export async function fetchAgent(): Promise<AgentConfig> {
  if (isDemoMode()) {
    await delay();
    return {
      id: "default",
      name: "Demo agent",
      company_name: "Demo clinic",
      role: "receptionist",
      language: "en-US",
      personality: "calm",
      system_prompt: "Demo prompt only. Demo mode does not place calls.",
      greeting: "Hello, this is a demo.",
      instructions: "Collect name and purpose.",
      objectives: "Demonstrate the form.",
      fallback_message: "Please repeat that.",
      closing_message: "Goodbye.",
    };
  }
  return request<AgentConfig>("/api/agent");
}

export async function saveAgent(payload: Partial<AgentConfig>): Promise<AgentConfig> {
  if (isDemoMode()) {
    await delay();
    throw new ApiError("Turn off demo data to save agent configuration to the backend.");
  }
  return request<AgentConfig>("/api/agent", {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export async function fetchReadiness() {
  if (isDemoMode()) {
    return { configuration_only: true, live_call_verified: false, checks: [] };
  }
  return request<{
    configuration_only: boolean;
    live_call_verified: boolean;
    checks: { name: string; configured: boolean; implemented: boolean }[];
  }>("/api/readiness");
}

export async function downloadAppointmentsExport() {
  if (isDemoMode()) {
    throw new ApiError("Excel export is served by the backend; turn off demo data to download it.");
  }
  const base = getApiBaseUrl();
  if (!base) throw new ApiError("No backend API URL is configured. Add it in Settings.");
  const res = await fetch(`${base}/api/appointments/export`, {
    headers: authHeaders(),
  });
  if (!res.ok) throw new ApiError(`Export failed (${res.status}).`);
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "appointments.xlsx";
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

/* ---------------------------- sessions ---------------------------- */

export type SessionItem = {
  date: string;
  call_id: string;
  from_number: string | null;
  to_number: string | null;
  created_at: string | null;
  ended_reason: string | null;
  duration_seconds: number | null;
  speech_preview: string;
  transcript: string;
  recording_url: string;
  recording_available: boolean;
  path: string;
};

export type SessionStatus = {
  enabled: boolean;
  running: boolean;
  interval_seconds?: number;
  last_run_at: string | null;
  last_result: string;
  last_synced?: number;
  run_count?: number;
};

const MOCK_SESSIONS: SessionItem[] = Array.from({ length: 6 }, (_, i) => {
  const call = MOCK_CALLS[i]!;
  const started = new Date(call.started_at);
  return {
    date: started.toISOString().slice(0, 10),
    call_id: `vapi_${call.id}`,
    from_number: call.from_number,
    to_number: call.to_number,
    created_at: call.started_at,
    ended_reason: "customer-ended-call",
    duration_seconds: call.duration,
    speech_preview: "Hi, I'd like to book an appointment for next week.",
    transcript: mockTranscript(call)
      .map((turn) => `${turn.speaker}: ${turn.text}`)
      .join("\n"),
    recording_url: i % 2 === 0 ? "https://example.invalid/recording.mp3" : "",
    recording_available: false,
    path: `data/call-sessions/${started.toISOString().slice(0, 10)}/vapi_${call.id}`,
  };
});

export async function fetchSessions(): Promise<SessionItem[]> {
  if (isDemoMode()) {
    await delay();
    return MOCK_SESSIONS;
  }
  const data = await request<{ items: SessionItem[]; total: number }>("/api/sessions");
  return data.items ?? [];
}

export async function fetchSessionStatus(): Promise<SessionStatus> {
  if (isDemoMode()) {
    await delay(150);
    return {
      enabled: false,
      running: false,
      last_run_at: null,
      last_result: "demo-mode",
    };
  }
  return request<SessionStatus>("/api/sessions/status");
}

export async function syncSessions(): Promise<{
  synced: number;
  recordings_downloaded: number;
}> {
  if (isDemoMode()) throw new ApiError("Turn off demo data to sync real call sessions.");
  return request<{ synced: number; recordings_downloaded: number }>("/api/sessions/sync", {
    method: "POST",
  });
}

export async function deleteSessions(
  sessions: { date: string; call_id: string }[],
): Promise<{ deleted: number; missing?: number }> {
  if (isDemoMode()) {
    await delay();
    return { deleted: sessions.length, missing: 0 };
  }
  return request<{ deleted: number; missing?: number }>("/api/sessions/delete", {
    method: "POST",
    body: JSON.stringify({ sessions }),
  });
}

export async function fetchSessionDetail(day: string, callId: string): Promise<SessionItem> {
  if (isDemoMode()) {
    await delay();
    const found = MOCK_SESSIONS.find((s) => s.call_id === callId && s.date === day);
    if (!found) throw new ApiError(`Session ${callId} was not found.`);
    return found;
  }
  return request<SessionItem>(
    `/api/sessions/${encodeURIComponent(day)}/${encodeURIComponent(callId)}`,
  );
}

async function authenticatedBlob(path: string): Promise<Blob> {
  const base = getApiBaseUrl();
  if (!base) throw new ApiError("No backend API URL is configured. Add it in Settings.");
  const res = await fetch(`${base}${path}`, { headers: authHeaders() });
  if (!res.ok) {
    const detail = await res.text().catch(() => "");
    throw new ApiError(
      res.status === 404
        ? "No recording is stored for this call yet."
        : `Recording request failed (${res.status}).${detail ? ` ${detail.slice(0, 160)}` : ""}`,
    );
  }
  const buffer = await res.arrayBuffer();
  const type = res.headers.get("content-type") || "audio/webm";
  return new Blob([buffer], { type: type.split(";")[0] ?? "audio/webm" });
}

/**
 * Fetch a recording and return a local object URL.
 * The admin token travels in an Authorization header, so it never appears in a URL.
 * Callers must revoke the returned URL when finished.
 */
export async function fetchRecordingObjectUrl(day: string, callId: string): Promise<string> {
  if (isDemoMode()) throw new ApiError("Demo mode has no recordings.");
  const blob = await authenticatedBlob(
    `/api/sessions/${encodeURIComponent(day)}/${encodeURIComponent(callId)}/recording/stream`,
  );
  return URL.createObjectURL(blob);
}

export async function downloadRecording(day: string, callId: string): Promise<void> {
  if (isDemoMode()) throw new ApiError("Demo mode has no recordings.");
  const blob = await authenticatedBlob(
    `/api/sessions/${encodeURIComponent(day)}/${encodeURIComponent(callId)}/recording`,
  );
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `${callId}${blob.type.includes("wav") ? ".wav" : blob.type.includes("webm") ? ".webm" : ".mp3"}`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

/* ------------------------------ soul ------------------------------ */

export type KnowledgeEntry = { id: string; topic: string; content: string };
export type MemoryEntry = {
  id: string;
  caller_number: string;
  note: string;
  created_at?: string;
};

export type SoulConfig = AgentConfig & {
  prompt_mode?: "structured" | "single_prompt";
  identity_statement: string;
  purpose: string;
  tone: string;
  rules: string;
  limitations: string;
  escalation_policy: string;
  knowledge_notes: string;
  memory_enabled: boolean;
  voice_provider?: string;
  voice_id?: string;
  llm_provider?: string;
  llm_model?: string;
  temperature?: number;
  vapi_assistant_id?: string;
  last_pushed_at?: string | null;
  knowledge: KnowledgeEntry[];
  memory: MemoryEntry[];
};

const DEMO_SOUL: SoulConfig = {
  id: "default",
  name: "Demo agent",
  company_name: "Demo clinic",
  role: "receptionist",
  language: "en-US",
  personality: "calm",
  system_prompt: "Demo prompt only. Demo mode does not place calls.",
  greeting: "Hello, this is a demo.",
  instructions: "Collect name and purpose.",
  objectives: "Demonstrate the form.",
  fallback_message: "Please repeat that.",
  closing_message: "Goodbye.",
  identity_statement: "I am the demo front desk agent.",
  purpose: "Show how the soul editor works.",
  tone: "Neutral.",
  rules: "Never claim a booking is confirmed.",
  limitations: "Demo mode cannot place calls.",
  escalation_policy: "Hand off to a human on request.",
  knowledge_notes: "",
  memory_enabled: true,
  knowledge: [{ id: "demo-1", topic: "Hours", content: "9am to 5pm, Monday to Friday." }],
  memory: [
    {
      id: "demo-2",
      caller_number: "+15550100",
      note: "Prefers morning slots.",
    },
  ],
};

export async function fetchSoul(): Promise<SoulConfig> {
  if (isDemoMode()) {
    await delay();
    return DEMO_SOUL;
  }
  return request<SoulConfig>("/api/soul");
}

export async function saveSoul(payload: Partial<SoulConfig>): Promise<SoulConfig> {
  if (isDemoMode()) throw new ApiError("Turn off demo data to save the soul to the backend.");
  // Knowledge and memory have dedicated endpoints; they are not part of the agent update.
  const body: Record<string, unknown> = { ...payload };
  delete body["knowledge"];
  delete body["memory"];
  return request<SoulConfig>("/api/soul", {
    method: "PUT",
    body: JSON.stringify(body),
  });
}

export async function addKnowledge(topic: string, content: string): Promise<SoulConfig> {
  if (isDemoMode()) throw new ApiError("Turn off demo data to store knowledge.");
  const data = await request<{ soul: SoulConfig }>("/api/soul/knowledge", {
    method: "POST",
    body: JSON.stringify({ topic, content }),
  });
  return data.soul;
}

export async function deleteKnowledge(id: string): Promise<SoulConfig> {
  if (isDemoMode()) throw new ApiError("Turn off demo data to manage knowledge.");
  return request<SoulConfig>(`/api/soul/knowledge/${encodeURIComponent(id)}`, {
    method: "DELETE",
  });
}

export async function uploadCompanyDocument(file: File): Promise<SoulConfig> {
  if (isDemoMode()) throw new ApiError("Turn off demo data to upload documents.");
  if (file.size > 5 * 1024 * 1024) throw new ApiError("Document must be 5MB or smaller.");
  const result = await request<{ soul: SoulConfig }>("/api/soul/documents", {
    method: "POST",
    body: file,
    headers: {
      "Content-Type": "application/octet-stream",
      "X-Filename": encodeURIComponent(file.name),
    },
  });
  return result.soul;
}

export async function fetchPhoneConnection(): Promise<{
  url: string;
  number_required: boolean;
}> {
  return request("/api/phone/connection");
}

export async function addMemory(note: string, callerNumber = ""): Promise<SoulConfig> {
  if (isDemoMode()) throw new ApiError("Turn off demo data to store memory.");
  const data = await request<{ soul: SoulConfig }>("/api/soul/memory", {
    method: "POST",
    body: JSON.stringify({ note, caller_number: callerNumber }),
  });
  return data.soul;
}

export async function deleteMemory(id: string): Promise<SoulConfig> {
  if (isDemoMode()) throw new ApiError("Turn off demo data to manage memory.");
  return request<SoulConfig>(`/api/soul/memory/${encodeURIComponent(id)}`, {
    method: "DELETE",
  });
}

/* ----------------------------- helpers ----------------------------- */

export function formatDuration(seconds: number): string {
  const total = Number.isFinite(seconds) ? Math.max(0, Math.round(seconds)) : 0;
  const m = Math.floor(total / 60);
  const s = total % 60;
  return `${m}:${String(s).padStart(2, "0")}`;
}

export function normalizePage(value: unknown): number {
  const page = Number(value);
  return Number.isSafeInteger(page) && page > 0 ? page : 1;
}

export function isSecretField(f: CredentialField): boolean {
  if (typeof f.secret === "boolean") return f.secret;
  if (f.type === "password") return true;
  return /token|secret|password|key/i.test(f.name);
}

export function humanizeFieldName(name: string): string {
  return name
    .replace(/[_-]+/g, " ")
    .replace(/\b\w/g, (c) => c.toUpperCase())
    .replace(/\bSid\b/, "SID")
    .replace(/\bApi\b/, "API");
}

export function outcomeLabel(outcome: CallOutcome): string {
  switch (outcome) {
    case "completed":
      return "Completed";
    case "transferred":
    case "transferred_to_human":
      return "Transferred to human";
    case "dropped":
      return "Dropped";
    case "unanswered":
      return "Unanswered";
    case "disconnected":
      return "Disconnected";
    case "live":
      return "Live";
    default:
      return humanizeFieldName(String(outcome));
  }
}

export function speakerLabel(speaker: string): string {
  switch (speaker) {
    case "caller":
      return "Caller";
    case "ai":
    case "assistant":
      return "AI";
    case "human_agent":
    case "agent":
      return "Human Agent";
    default:
      return humanizeFieldName(speaker);
  }
}

export type ModelProvider =
  | "openai"
  | "anthropic"
  | "google"
  | "nvidia"
  | "groq"
  | "perplexity"
  | "custom";
export type ModelProtocol = "openai_chat_completions" | "anthropic_messages" | "openai_responses";
export type ModelProfileDraft = {
  name: string;
  provider: ModelProvider;
  protocol: ModelProtocol;
  base_url: string;
  model_id: string;
  api_key?: string;
  context_window: number;
  max_output_tokens: number;
  thinking_effort: string;
  output_token_parameter: "auto" | "max_tokens" | "max_completion_tokens";
};
export type ModelProfile = Omit<ModelProfileDraft, "api_key"> & {
  id: string;
  key_present: boolean;
};
export type ModelProfileList = {
  items: ModelProfile[];
  primary_id: string;
  fallback_id: string;
  presets: {
    provider: ModelProfileDraft["provider"];
    name: string;
    base_url: string;
    protocol: ModelProtocol;
  }[];
};

export async function fetchModelProfiles(): Promise<ModelProfileList> {
  if (isDemoMode()) return { items: [], primary_id: "", fallback_id: "", presets: [] };
  return request<ModelProfileList>("/api/llm/profiles");
}

export async function saveModelProfile(
  profile: ModelProfileDraft,
  id?: string,
): Promise<ModelProfile> {
  if (isDemoMode()) throw new ApiError("Turn off demo data to save model credentials.");
  return request<ModelProfile>(
    id ? `/api/llm/profiles/${encodeURIComponent(id)}` : "/api/llm/profiles",
    {
      method: id ? "PUT" : "POST",
      body: JSON.stringify(profile),
    },
  );
}

export async function selectModelProfiles(
  primary_id: string,
  fallback_id = "",
): Promise<ModelProfileList> {
  if (isDemoMode()) throw new ApiError("Turn off demo data to select models.");
  return request<ModelProfileList>("/api/llm/selection", {
    method: "PUT",
    body: JSON.stringify({ primary_id, fallback_id }),
  });
}

export async function testModelProfile(id: string): Promise<{ ok: boolean; reply: string }> {
  if (isDemoMode()) throw new ApiError("Turn off demo data to test a model.");
  return request<{ ok: boolean; reply: string }>(
    `/api/llm/profiles/${encodeURIComponent(id)}/test`,
    { method: "POST" },
  );
}

export type ProviderModels = {
  models: string[];
  source: "live" | "suggested";
  note?: string;
};

export async function fetchProviderModels(input: {
  provider: ModelProvider;
  base_url: string;
  protocol: ModelProtocol;
  api_key?: string;
  profile_id?: string;
}): Promise<ProviderModels> {
  if (isDemoMode()) throw new ApiError("Turn off demo data to list provider models.");
  return request<ProviderModels>("/api/llm/models", {
    method: "POST",
    body: JSON.stringify(input),
  });
}
