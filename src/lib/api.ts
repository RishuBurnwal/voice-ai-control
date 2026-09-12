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
};

export type TranscriptTurn = {
  speaker: "caller" | "ai" | "human_agent" | string;
  text: string;
  at?: string;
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
  if (stored !== null) return stored;
  return (import.meta.env["VITE_IVR_API_URL"] as string | undefined) ?? "";
}

export function setApiBaseUrl(url: string) {
  window.localStorage.setItem(API_URL_KEY, url.replace(/\/$/, ""));
}

export function isDemoMode(): boolean {
  if (typeof window === "undefined") return false;
  return window.localStorage.getItem(DEMO_KEY) === "1";
}

export function setDemoMode(on: boolean) {
  window.localStorage.setItem(DEMO_KEY, on ? "1" : "0");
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
    res = await fetch(`${base}${path}`, {
      ...init,
      headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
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

const MOCK_PROVIDERS: Provider[] = [
  {
    id: "twilio",
    name: "Twilio",
    fields: [
      { name: "account_sid", label: "Account SID" },
      { name: "auth_token", label: "Auth Token", secret: true },
      { name: "phone_number", label: "Phone Number", placeholder: "+15551234567" },
    ],
  },
  {
    id: "plivo",
    name: "Plivo",
    fields: [
      { name: "auth_id", label: "Auth ID" },
      { name: "auth_token", label: "Auth Token", secret: true },
      { name: "phone_number", label: "Phone Number" },
    ],
  },
  {
    id: "exotel",
    name: "Exotel",
    fields: [
      { name: "sid", label: "SID" },
      { name: "api_key", label: "API Key" },
      { name: "api_token", label: "API Token", secret: true },
      { name: "phone_number", label: "Phone Number" },
    ],
  },
  {
    id: "vonage",
    name: "Vonage",
    fields: [
      { name: "api_key", label: "API Key" },
      { name: "api_secret", label: "API Secret", secret: true },
      { name: "phone_number", label: "Phone Number" },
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
    provider: MOCK_PROVIDERS[i % 4]!.id,
    outcome: OUTCOMES[i % 3]!,
    started_at: started.toISOString(),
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
    { speaker: "ai", text: "Thanks for calling Northside Clinic. How can I help you today?" },
    { speaker: "caller", text: "Hi, I'd like to book an appointment for next week." },
    { speaker: "ai", text: "Of course. What day works best for you?" },
    { speaker: "caller", text: "Tuesday afternoon if you have anything." },
  ];
  if (call.outcome === "transferred") {
    turns.push(
      { speaker: "ai", text: "Let me bring in a team member who can confirm that for you." },
      { speaker: "human_agent", text: "Hi there, this is Marcy. I can get Tuesday at 3pm booked." },
      { speaker: "caller", text: "Perfect, thank you." },
    );
  } else if (call.outcome === "dropped") {
    turns.push({ speaker: "caller", text: "[call disconnected]" });
  } else {
    turns.push(
      { speaker: "ai", text: "You're booked for Tuesday at 3:00 PM. Anything else?" },
      { speaker: "caller", text: "That's all, thanks." },
    );
  }
  const t0 = new Date(call.started_at).getTime();
  return turns.map((turn, i) => ({ ...turn, at: new Date(t0 + i * 9000).toISOString() }));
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

export async function fetchActiveProvider(): Promise<{ provider: string } | null> {
  if (isDemoMode()) {
    await delay(200);
    return getCachedActiveProvider();
  }
  try {
    const res = await request<{ provider?: string | null }>("/api/settings/provider");
    if (res?.provider) {
      cacheActiveProvider(res.provider);
      return { provider: res.provider };
    }
    return null;
  } catch {
    // Backend may not expose a GET for this; fall back to the local cache.
    return getCachedActiveProvider();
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

export async function downloadAppointmentsExport() {
  if (isDemoMode()) {
    throw new ApiError("Excel export is served by the backend; turn off demo data to download it.");
  }
  const base = getApiBaseUrl();
  if (!base) throw new ApiError("No backend API URL is configured. Add it in Settings.");
  const res = await fetch(`${base}/api/appointments/export`);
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

/* ----------------------------- helpers ----------------------------- */

export function formatDuration(seconds: number): string {
  const m = Math.floor(seconds / 60);
  const s = Math.round(seconds % 60);
  return `${m}:${String(s).padStart(2, "0")}`;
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
