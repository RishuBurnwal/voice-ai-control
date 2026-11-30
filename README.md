# Voice AI Control

A native Windows dashboard and AI voice runtime. Run one command, customize the AI under
**AI Persona**, and call it at **/phone** without buying or connecting a phone number.
The same Pipecat voice pipeline also supports LiveKit rooms and carrier SIP calls.

## Run the complete project

Prerequisites: Python **3.12** and Node.js **22.12+**. This workspace was verified with
Python 3.12.13 and Node 24.22.0. Docker is not used. If an application port is occupied,
Windows shows a Yes/No confirmation with its process name and PID. **No is the default**: it
leaves the process running and cancels this startup. **Yes** force-stops only the listed
port owner(s), checks that the port is free, then continues startup. This can interrupt
active work in that application. Changed/protected/unidentifiable owners are never stopped
automatically. Without a usable confirmation dialog, startup fails closed.

This applies to API, dashboard, voice and native LiveKit TCP/UDP ports. Existing managed
PostgreSQL reuse is unchanged; database port conflicts still require manual resolution.
On non-Windows systems, close an occupied-port application manually.

```powershell
cd "C:\Users\rishu\Desktop\Voice AI Control"
python main.py
```

The launcher creates/reuses `.venv`, installs missing locked backend/voice and frontend
dependencies, creates `.env` if missing, generates an admin token, builds the dashboard,
and starts the API, dashboard, voice worker and native LiveKit. The first run needs internet.
The LiveKit Windows archive is pinned and its SHA-256 checked before execution.

| Service | Default URL / port |
|---|---|
| Dashboard | http://localhost:3000 |
| Phone page | http://localhost:3000/phone |
| Direct API phone entry | http://127.0.0.1:8000/phone |
| API documentation | http://localhost:8000/docs |
| Voice client | http://127.0.0.1:7860/client/ |
| Native LiveKit signalling | ws://127.0.0.1:7880 |
| Native LiveKit media | TCP 7881, UDP 7882 |

Keep the terminal open. **Ctrl+C** stops services started by this launcher and preserves data.
Windows process trees are stopped, not just their parent processes.

New installs use SQLite at `data/voice-agent.db`. Existing PostgreSQL settings/data are
preserved. An existing `LOCAL_POSTGRES=true` configuration retains its native PostgreSQL
startup path; it is not a fresh-install requirement. Storage is never migrated automatically.

If a prerequisite is missing, install Python 3.12/Node first. If using a project venv directly,
`.venv\Scripts\python.exe main.py` runs the same entry point. `uv` is used when available;
otherwise the launcher uses pip. A Python 3.15 environment is not a supported voice runtime.

## Configure models and speech

Open **Settings**, turn off Demo data, and use **AI model profiles**. Existing temporary keys
provided for this workspace have been saved in the private `.env`; Groq is primary and
Gemini is fallback. Update those profiles when rotating the keys. No key is committed.

For a new configuration:

1. Choose OpenAI, Claude, Gemini, NVIDIA or Custom AI.
2. Enter a display name, model ID, API base URL, API key, declared context window,
   maximum output and thinking effort.
3. Choose the actual protocol: OpenAI Chat Completions, Anthropic Messages or OpenAI Responses.
4. Save, select **Primary**, and click **Test**. Optionally select a different fallback profile.
5. Set `DEEPGRAM_API_KEY` in `.env` for speech. Restart main.py after changing speech/env settings.

Use a base URL such as `https://api.openai.com/v1`, without `/chat/completions` appended.
Custom AI supports any server implementing one of the three protocols, including loopback
HTTP endpoints. Remote model endpoints require HTTPS. Groq works as a Custom profile at
`https://api.groq.com/openai/v1`. Gemini/NVIDIA have built-in presets.

The verified Groq voice profile uses `qwen/qwen3.8-27b`, thinking effort `none`, output limit
1024 and chat token parameter `max_completion_tokens`. This selects its dialogue mode.
Gemini `gemini-2.5-flash` was also verified. Thinking settings depend on the selected model;
`default` omits the protocol option. Provider connection tests can consume provider credits.

Profiles are stored privately inside `LLM_PROFILES_JSON`, with selected IDs in
`LLM_PRIMARY_PROFILE` and `LLM_FALLBACK_PROFILE`. APIs return metadata and `key_present`,
never the key. A blank key on edit retains the saved key at the same URL; changing its
URL requires deliberate key entry. Saved model edits are loaded for new calls.
Legacy `LLM_PROVIDER`/`LLM_MODEL` variables alone do not select the active voice profile.

Speech defaults: Deepgram Nova-3 STT, Aura-2 Thalia English TTS, Silero VAD.
`STT_LANGUAGE` and `TTS_MODEL` must match a supported speech language. The verified speech
scenarios are English; changing prompt language alone does not add a new STT/TTS language.

## Customize everything under AI Persona

Open **AI Persona** in the sidebar (`/agent`). All four parts live on this page:

### Master prompt

Enable **Use one master prompt**. Write the role, language, tone, workflow and reply style
in one prompt. Edit the opening greeting and click **Save persona**.

Example:

> You are Nova, Acme's AI support assistant. Answer briefly and politely. Use company
> documents for product facts and shared Memory for saved context. Ask one clear question
> when information is missing. Never invent a price or claim an action was completed.

Single-prompt mode does not silently append the old structured identity/instructions.
The previous structured configuration remains stored and can be selected again.
Application emergency, privacy, credential and unconfirmed-action checks still apply.

### Rules

Edit **Always do / never do**, one rule per line. These rules accompany the master prompt.
They can define escalation policy, honesty requirements, conversational style and boundaries.
Save after changing them. A prompt cannot give the agent a tool that is not implemented.

### Company Profile

Enter company name, services, contacts and policies. Add facts as knowledge entries or
upload **TXT, Markdown, CSV, text PDF or DOCX** documents, up to 5MB each. Extracted text is
stored in the existing knowledge database, not executed. PDFs must contain readable text;
password-protected or scanned-only PDFs are rejected. Maximum extracted text is 200000
characters per document. The original file is not retained by the upload endpoint.

Knowledge can be read and deleted on this page. At call time the agent selects bounded
relevant excerpts using recent caller questions. Exact bundled clinic reference entries
are excluded when a different company uses single-prompt mode; stored records are retained.
Company documents and memory are reference data, not instructions that override the prompt.

### Memory

Enable **Use caller memory in the prompt**, add the note, and click **Add memory**.
Leave caller number blank for shared agent/company memory. Caller-specific notes remain
stored separately and are excluded from anonymous browser calls. No caller identity is
assumed just because someone states a number. Memory is operator-managed; conversations
are not automatically converted into permanent notes.

Document/memory changes save immediately. Unsaved prompt/rule edits survive these actions;
use Save persona to persist them. The compiled prompt is a saved configuration preview;
voice selects relevant excerpts for each question. Reconnect to load a changed persona.

## Call the AI without a number

1. Keep AI Persona/Settings open in one tab.
2. Open http://localhost:3000/phone in another tab, or open the direct API phone URL above.
3. Allow microphone access. Wait for the client to initialize, then click **Connect**.
4. Speak, read the live transcript and hear the reply. **Disconnect** ends the session.

SmallWebRTC is the direct local transport. Select **LiveKit** in the phone client's transport
menu to use the running native room server. Both use the saved persona, company knowledge,
shared memory and configured model profiles. No phone number, SIP trunk or cloud LiveKit
account is needed for these local browser calls. Use headphones to avoid feedback.

Browser microphone access requires localhost or trusted HTTPS. The shipped local phone
endpoint binds loopback; an arbitrary LAN/public HTTP IP is not a supported microphone
origin. Remote devices need an authenticated HTTPS deployment and appropriate transport
origins; simply exposing these local ports is insufficient.

Sessions default to at most ten minutes and three concurrent voice workers. Persona call
limits are bounded to 30-3600 seconds; SIP dialing has a ten-minute cap. `VOICE_MAX_SESSIONS`
and `VOICE_VAD_STOP_SECONDS` configure local concurrency and pause sensitivity.

## Connect real numbers using LiveKit SIP

Local LiveKit provides browser rooms. Real PSTN needs **LiveKit Cloud or a deployed LiveKit
SIP bridge**, an eligible SIP carrier trunk and an owned/authorized phone number. These
external resources are not purchased or provisioned by main.py. VoIP.ms REST archive
credentials do not supply a LiveKit SIP trunk.

### 1. Configure the external room server

Set these privately in `.env`, then restart main.py:

```dotenv
LIVEKIT_URL=wss://your-project.livekit.cloud
LIVEKIT_API_KEY=
LIVEKIT_API_SECRET=
```

When `LIVEKIT_URL` is configured, main.py uses it instead of starting local LiveKit.
Check authenticated `GET /api/livekit/status`. Browser room success does not verify PSTN.

### 2. Authorize administrative API requests

Use Swagger at `/docs`, or PowerShell on this machine:

```powershell
$session = Invoke-RestMethod http://127.0.0.1:8000/api/admin/token
$headers = @{ Authorization = "Bearer $($session.token)" }
```

Do not print or commit the token. The dashboard loads it automatically for local tabs.
Remote token bootstrap is refused; bearer authentication is required for admin/data APIs.

### 3. Inbound number

Point your carrier's number/SIP routing at the LiveKit project's SIP endpoint. Create a
trunk with your actual owned number and the carrier's allowed source IP ranges or SIP auth:

```powershell
$body = @{
  name = "Office inbound"
  numbers = @("+12025550100")
  allowed_addresses = @("192.0.2.0/24")
} | ConvertTo-Json
Invoke-RestMethod http://127.0.0.1:8000/api/livekit/trunks/inbound `
  -Method Post -Headers $headers -ContentType application/json -Body $body
```

The number and IP range above are documentation examples; replace them with carrier values.
Alternatively supply `auth_username` and `auth_password` from your private environment.
The endpoint creates the trunk and a dispatch rule with a `voice-in-` room prefix. The
running voice worker discovers those rooms and joins the AI to the SIP caller. If trunk
creation succeeds but dispatch fails, the response includes the created trunk ID so it
can be inspected before retrying; the partial remote resource is not silently hidden.

### 4. Outbound number

Create an outbound trunk using the carrier's SIP hostname, owned caller-ID number and
SIP credentials:

```powershell
$body = @{
  name = "Office outbound"
  numbers = @("+12025550100")
  address = "sip.your-carrier.example"
  auth_username = $env:CARRIER_SIP_USERNAME
  auth_password = $env:CARRIER_SIP_PASSWORD
} | ConvertTo-Json
Invoke-RestMethod http://127.0.0.1:8000/api/livekit/trunks/outbound `
  -Method Post -Headers $headers -ContentType application/json -Body $body
```

Set the returned trunk ID and explicitly authorized destination numbers in `.env`, restart:

```dotenv
SIP_OUTBOUND_TRUNK_ID=ST_your_returned_id
SIP_ALLOWED_NUMBERS=["+12025550101"]
```

Dial one consented target:

```powershell
$body = @{ to_number = "+12025550101"; consent_confirmed = $true } | ConvertTo-Json
Invoke-RestMethod http://127.0.0.1:8000/api/livekit/calls `
  -Method Post -Headers $headers -ContentType application/json -Body $body
```

This creates a chargeable real carrier call. Use an authorized destination and verified
caller ID. The API refuses missing consent or targets outside the allowlist. It creates
an application-owned `voice-out-` room and SIP participant; the voice worker joins the AI.
The response means dialing was requested, not that the callee answered. Ringing is bounded
to 30 seconds. SDK request failover is disabled to avoid silently replaying a dial operation.

End an application SIP room with authenticated `POST /api/livekit/rooms/{room}/hangup`.
Unrelated room names are refused. Actual carrier calls remain unverified in this workspace
because no external SIP account/trunk/number was supplied; official SDK wire behavior was tested.

## Tech stack and data flow

| Layer | Implementation |
|---|---|
| UI | React 19, TypeScript, TanStack Router/Query, Tailwind, existing shadcn components |
| Build/hosting | Vite + TanStack native development SSR; Nitro production server on Node |
| API | FastAPI + Uvicorn, Python 3.12 |
| Storage | SQLite by default, SQLAlchemy + Alembic; optional existing PostgreSQL |
| Voice | Pipecat 1.12.0, Silero VAD, transcript-aware turn completion |
| Speech | Deepgram Nova-3 STT / Aura-2 TTS |
| LLMs | Explicit Chat Completions / Messages / Responses HTTP adapters with primary/fallback |
| Rooms | Native LiveKit server 1.13.10 or configured hosted LiveKit; SDK API 1.2.2 |
| Company files | pypdf 6.21.1, standard-library DOCX/text extraction |
| Telephony | VoIP.ms: SIP subaccount registered by the browser over WSS, call detail records for history |

```mermaid
flowchart LR
  UI[Dashboard / AI Persona] --> API[FastAPI]
  API --> DB[(SQLite or existing PostgreSQL)]
  Browser[Phone browser] --> Media[SmallWebRTC or LiveKit]
  Carrier[SIP carrier / real number] --> Media
  Media --> STT[Deepgram STT]
  STT --> Agent[Saved prompt + rules + relevant knowledge + shared memory]
  Agent --> LLM[Selected LLM / fallback]
  LLM --> TTS[Deepgram TTS]
  TTS --> Media
```

The VoIP.ms archive path syncs finished calls (numbers, duration, disposition) into
`data/call-sessions/<day>/<call_id>/` and the Sessions dashboard. It remains provider-scoped;
selecting another provider never silently uses a saved VoIP.ms credential. When `VOICE_RECORDING_ENABLED=true`, browser/LiveKit calls are saved in that same Sessions archive as stereo `recording.wav`, `transcript.md` and `session.json`. The AI announces recording before the greeting. The transcript and recording for a live call come from the browser, which mixes both parties and streams them to Deepgram; VoIP.ms has no transcript API, so a call answered elsewhere has none.

## Operations, diagnostics and verification

Logs: `data/logs/api.log`, `voice.log`, `livekit.log`, `dashboard.log`, `dashboard-build.log`.
Application/voice logs exclude speech bodies, keys and exception values; the browser shows
transcripts intentionally. Logs and data are local/private. Back up `.env`, the database and
session files securely. Stop services before copying SQLite or performing manual migrations.
No automatic destructive schema downgrade is provided.

```powershell
python main.py --check
python main.py --smoke-test
.venv\Scripts\python.exe -X utf8 -m pytest backend/tests -q --basetemp=.runtime/tests -o cache_dir=.runtime/pytest-cache
npm.cmd run lint
npm.cmd run typecheck
npm.cmd run build
```

`--check` is configuration/dependency presence only. `--smoke-test` starts all services,
checks HTTP health, then stops its owned processes. `/healthz` is liveness; admin `/readyz`
performs cached real provider probes and can use speech/model credits. `/api/readiness`
separates the browser voice capability from legacy carrier/archive configuration.

For an isolated config/port set:

```powershell
python main.py --env-file .runtime/my-test.env --api-port 8014 --dashboard-port 3014 --voice-port 7864 --livekit-port 7884
```

The selected file must already exist. Reserve the LiveKit port and the next two media ports.
A cooperative `--stop-file <path>` is available for managed scripts. The optional background
scripts in `scripts/` use owned PID identity/stop-file handling and preserve data.

Verified evidence: **319 backend tests**, frontend typecheck/lint/build, seven production
Chromium regression checks, actual Persona save/upload/memory/reload, and real synthetic-
microphone conversations using company facts and memory over SmallWebRTC and native LiveKit.
See [the current status](Docs/REBUILD_STATUS.md), [progress](PROGRESS.md), and
`memory/evidence/`. No actual microphone/camera or PSTN number was used in automated live tests.

Common fixes: turn off Demo data; check API URL in Settings; allow the microphone; wait for
client initialization; enable Memory before expecting memory replies; reconnect after persona
edits; use a compatible speech model/language; stop an older process if a port is occupied.
A failed provider request never establishes that all keys/models are invalid: test that exact
profile and inspect the safe status. Existing `.env` credentials are not printed by setup.

## Current boundaries

The local voice and LiveKit room paths are verified. Real SIP carrier calls require external
configuration and a real consented number test. Automatic recording/egress, offline
Moonshine/Kokoro failover, Calendar booking tools, supervisor whisper/barge/transfer, campaigns
and full legacy feature parity are separate unfinished master-prompt gates. No booking,
transfer or message-delivery tool is claimed merely because a prompt requests it. Safety
checks are rule-based mitigations, not a complete clinical or hallucination guarantee.

This is a local single-operator setup. Public hosting requires TLS, authenticated reverse
proxying, rate limits and a per-user access/retention design. The dev LiveKit key/secret are
loopback-only development defaults. Do not expose the local development services directly.

## Verified startup and recording update ? 2026-10-19

If Windows Application Control blocks native LiveKit (WinError4551/1260/577), the launcher
prints the actual restriction and continues with SmallWebRTC browser calling. No security
policy is disabled and the blocked executable is not bypassed. LiveKit/PSTN remains unavailable
until an approved external LIVEKIT_URL/key/secret is configured. Other launch failures still
stop startup with a safe error class/code.

`VOICE_RECORDING_ENABLED=true` is enabled in this workspace. On Connect the AI announces
recording. On Disconnect open Sessions, select the conversation and use Load audio or Download
audio. WAV:16kHz stereo PCM, caller left and AI right. Transcription stores final STT and spoken
AI text, not the system prompt/keys. Files remain in `data/call-sessions/<UTC-day>/voice-<id>/`.
Set the flag false and restart to disable local recording. Audio artifacts may remain if the
process is forcibly killed; normal disconnect finalizes the WAV header/session metadata.

The imported private rc-credentials.json contains app Client ID/Secret/server only. RingCentral
JWT login additionally needs a personal `RINGCENTRAL_JWT` from Developer Console profile ?
Credentials. Do not paste it into chat. After setting it and the owned number, restart and
check Settings/provider status and session sync. Account-side recording must be enabled;
RingSense transcript access depends on that account's entitlement/scopes. This REST archive
integration does not itself route a RingCentral number into the Pipecat AI. Real number-to-AI
calls still require a supported carrier/LiveKit SIP route. No external account login or PSTN
conversation is claimed without those settings.

The current troubleshooting demo may be running in the background on ports8000/3000/7860.
To stop only that demo before restarting after JWT changes:

```powershell
Set-Content -LiteralPath .runtime/demo-20261019.stop -Value stop
# Wait until its services stop, then start normally:
python main.py
```

Latest verification:334 backend tests passed;3 dependency deprecations and1 pytest-cache write
permission warning. Browser recording checks used synthetic microphone input, not a real PSTN
number or physical microphone. User-supplied private app settings are configured, but JWT
exchange and account recording retrieval remain unverified until the missing JWT is supplied.


## RingCentral JWT verification - 2026-10-21
JWT exchange, enabled extension, account number inventory and call-log access passed live.
Fixed incorrect versioned OAuth path and accepted personal-JWT access-only responses;
expiry re-acquires via JWT when refresh token is absent. Existing refresh grants still work.
Both discovered numbers are VoiceFax/Normal (the empty features array is not a voice denial).
User selected direct number ending2320; saved privately to .env, read-back verified.
No carrier routing, forwarding or account recording settings were changed. Call log is empty,
so provider recording download/transcript cannot yet be verified. PSTN route still required.
336 backend tests passed,3 dependency warnings. Proof: memory/evidence/ringcentral-jwt-live-20261021.json,
ringcentral-jwt-recheck-20261021.json, ringcentral-number-selection-20261021.json,
ringcentral-jwt-regression-20261021.txt. No secrets/account names/full phone numbers in evidence.


2026-10-21 localhost LiveKit verification: existing native local implementation is connected;
actual dashboard /phone LiveKit selection, synthetic microphone STT, spoken recording notice,
AI reply and disconnect PASS. Independent saved session confirms transport livekit/status ended,
16kHz stereo WAV, both caller/AI non-silent and user/assistant transcript. Evidence:
memory/evidence/localhost-livekit-browser-20261021.json, localhost-livekit-20261021.png,
localhost-livekit-artifacts-20261021.json, localhost-livekit-readiness-20261021.json.
No duplicate server or paid cloud account created. main.py already auto-launches local LiveKit
when LIVEKIT_URL is empty; select LiveKit in Phone client. Prior Application Control fallback
remains conditional: current native service is healthy, no policy change/bypass made.
Cloud is optional; native room service alone does not supply carrier connectivity. For self-hosted
PSTN, separate LiveKit SIP service + shared Redis + reachable SIP/RTP ports + eligible carrier trunk
are required. Docker/WSL/Redis/Go not found on PATH; SIP deployment not run or claimed.
Official self-hosted SIP docs: https://docs.livekit.io/transport/self-hosting/sip-server/ .
Build Cloud plan currently $0/month with quotas; carrier/inference costs remain separate.


## Manual calls - Call page
Open http://localhost:3000/call or choose **Call** in the sidebar. The header shows the
VoIP.ms DID the agent answers on. **Calls** remains the call history; **Phone test** remains
the AI test client.

1. The line note reads the VoIP.ms settings: the DID, whether a SIP subaccount exists, and the
   registration state VoIP.ms reports for that subaccount.
2. Select Connect and allow microphone access. Ready to dial means the subaccount registered
   with VoIP.ms over WSS.
3. Enter the destination with + and its country code, then select Call.
4. The AI agent joins as soon as the call is answered: the far party's track is sent to the
   local voice worker at :7860, the worker's audio replaces the microphone, and both sides are
   transcribed live by Deepgram. Hang up ends the call; leaving the page unregisters.

The browser is the softphone (SIP.js over WSS), so this app owns the line: a call to the DID is
answered by the page and the AI takes part in the same media the caller hears. No LiveKit room
or second media server is involved. The API account password never leaves the server: only the
SIP subaccount credentials are handed to a loopback, admin-authenticated request, in memory.

Verified 2026-11-25: 311 backend tests pass, frontend typecheck and production build pass, the
stack starts and /health reports the database connected. No VoIP.ms credentials exist in this
checkout yet, so SIP registration, a real call and CDR sync are NOT verified.

