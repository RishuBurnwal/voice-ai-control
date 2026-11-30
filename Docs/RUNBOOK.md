## Integrated phone/persona checkpoint - 2026-10-18
This checkpoint supersedes earlier statements about optional worker startup, pending LiveKit,
and unchanged root profile configuration. The original full master feature list remains unfinished.

- `python main.py` starts API, built dashboard, Pipecat voice worker and pinned native LiveKit
  (or configured external LiveKit), retaining existing database settings and data.
- `/phone` works without a number: dashboard embeds the final voice origin with microphone
  permission; API loopback `/phone` redirects to the direct client. Remote access is restricted.
- AI Persona combines one master prompt, editable rules, company profile/document knowledge and
  enabled memory. Structured mode remains available. Uploads preserve unsaved form edits.
- New calls load saved persona/profiles. Bounded relevant excerpts inform answers; anonymous
  browser calls exclude caller-specific private memory. No automatic conversation-memory claim.
- Native LiveKit1.13.10 ran on Windows; real browser room/audio/disconnect verified. SIP trunk,
  dispatch, consent/allowlist outbound dial and hangup endpoints implemented with official SDK.
  SDK protobuf tests are not evidence of a real carrier call; that remains unverified.
- Supplied temporary model keys now configured in private root .env profiles (Groq primary,
  Gemini fallback, NVIDIA unselected), retaining database configuration. Ignored isolated fixtures
  used for tests; no credentials committed. Historical provider observations are not new errors.
- Exact live answers: uploaded company warranty24 months and shared memory code BLUEBIRD on
  both SmallWebRTC and LiveKit, using synthetic WAV input and real Deepgram/Groq services.
- Backend319 passed/3 dependency warnings; frontend typecheck/lint passed; production build
  succeeded;7 Chromium regressions passed. Evidence: backend-integrated-final.txt,
  frontend-typecheck-integrated.txt, frontend-lint-integrated.txt, browser-integrated-regression.txt,
  fullapp-launcher.txt, fullapp-browser.json, livekit-fullapp-browser.json,
  phone-persona-live.png, livekit-persona-live.png, integrated-settings-health.json.
- Operating/setup/model/number-connection instructions: [README](../README.md).
- Still unverified: actual microphone/hardware, real carrier inbound/outbound, production load,
  offline STT/TTS failover, recording, supervisor/transfer and complete master-feature parity.

---

Historical design/checkpoint details follow; the integrated checkpoint above takes precedence.

﻿# Native Windows runbook

Use Python 3.12 and Node 22.12+ (this machine: Python 3.12.13, Node 24.22.0).
PowerShell policy on this machine blocks npm.ps1: use npm.cmd. Script commands below use
process-only ExecutionPolicy Bypass; they do not alter the machine policy.

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r backend/requirements-dev.txt
npm.cmd ci
# Fresh install only: launcher creates .env; existing .env is preserved.
.venv\Scripts\python.exe main.py --check
.venv\Scripts\python.exe main.py
```

The foreground launcher starts the API on 8000 and dashboard on 3000. Ctrl+C stops only owned
services and retains data. New installations use data/voice-agent.db (SQLite). An existing
PostgreSQL DATABASE_URL continues to use PostgreSQL; nothing automatically migrates it.
If you create .venv with uv, use `uv pip install --python .venv/Scripts/python.exe ...` because
uv-created environments may not include pip.

Managed background operation:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts/dev_up.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts/dev_down.ps1
```

PID identity is stored under .runtime/dev-process.json. Shutdown uses a cooperative stop file
so the launcher cleans up its child services. It refuses a reused PID. If startup fails,
inspect .runtime/dev.stdout.log, .runtime/dev.stderr.log and data/logs/; run dev_down to clear
its stale launcher record before retrying. A port conflict fails without stopping its owner.

Isolated startup (does not use or overwrite the existing .env):

```powershell
.venv\Scripts\python.exe -m backend.local_runner --env-file .runtime/native-dev.env --smoke-test
```

Create that private file yourself with DATABASE_URL pointing to a disposable SQLite file,
ADMIN_API_TOKEN set to a synthetic token and SESSION_SYNC_ENABLED=false. The selected file is
also used for dashboard provider saves. Never point a smoke test at a customer account.

Verification:

```powershell
.venv\Scripts\python.exe -m pytest backend/tests -q --basetemp=.runtime/tests -o cache_dir=.runtime/pytest-cache
.venv\Scripts\python.exe -m backend.verify_foundation
.venv\Scripts\python.exe -m backend.verify_safety
powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts/check_env.ps1
npm.cmd run lint
npm.cmd run typecheck
npm.cmd run build
```

verify_foundation creates a disposable SQLite database, uses real HTTP CRUD, proves rollback,
restarts the API and checks port closure. No real provider request or phone call is made.
On restricted automation, Windows process-tree cleanup may require execution outside that
sandbox; the verifier fails if cleanup cannot be proven.

SQLite baseline upgrades run with Alembic at startup. Backup the database while services are
stopped before any manual migration. Downgrade refuses automatic table deletion. SQLite
connections use foreign keys, bounded waits and WAL; arbitrary PostgreSQL SQL is not supported
by the legacy-query adapter. Add real SQLite tests for each new SQL construct.

Logs are JSON with request correlation. Bodies/transcripts/exception values are excluded;
route templates hide actual resource IDs. Common credential/numeric/email forms are masked.
This is not a universal recognizer of names or clinical content: do not log caller text.

Provider setup and presence are reported separately from service health. Missing credentials
leave the dashboard usable, and planned voice functionality remains explicitly unverified.
Real PSTN verification requires LiveKit + carrier trunk credentials and an owned test number.
RingCentral REST archive credentials are separate; RingCentral is not a LiveKit SIP trunk.

AI models: start the dashboard, disable demo data, then open Settings -> AI model profiles.
Choose OpenAI, Claude, Gemini, NVIDIA or Custom AI. Enter a display name, model ID, base URL,
API key, protocol, declared context window, maximum output and thinking effort. Save, select
Primary, and use Test to make a small real inference request. A second saved profile can be
selected as fallback. Tests may use provider credits. Never paste keys into chat.
Use the base URL through /v1 (or vendor equivalent), without the endpoint suffix.
Custom supports any of the three implemented protocols, including a local compatible server.
HTTPS is required except loopback HTTP. Custom protocols beyond these three are unsupported.
Blank edit keys retain a key at the same URL. Changing the URL requires deliberate key entry.
Keys are stored in the private backend .env and are never returned by the profile API.
Thinking values depend on the model; use default to omit the setting. Chat token parameter
can be overridden for compatible servers. The conservative byte budget may reject some inputs
before a vendor's actual tokenizer would; it prevents trusting an unknown tokenizer estimate.

Optional native browser voice (separate process; restart after model/persona configuration):

```powershell
uv pip install --python .venv/Scripts/python.exe -r backend/requirements-voice.txt
.venv\Scripts\python.exe -X utf8 -m backend.voice.local --check
.venv\Scripts\python.exe -X utf8 -m backend.voice.local
# Open http://127.0.0.1:7860 and Connect. Ctrl+C stops the worker.
```

Install command syntax uses the locally available uv; pip can also install the same lock.
Wait for the browser client's transport to initialize before clicking Connect; its initial
render can precede asynchronous device setup. Synthetic automated tests must wait explicitly.
Set DEEPGRAM_API_KEY and select a primary model first. This optional worker uses the saved
persona and existing safety rules but has no appointment, transfer, recording or PSTN tools.
It binds loopback and rejects cross-site HTTP requests. Do not expose it via a public tunnel.
Its third-party logs exclude message text, exception values and extras. A failed cloud call
uses a truthful local error response. No successful live phone call is implied by this client.

```powershell
# Opt-in: real Deepgram audio, synthetic local model, no microphone or phone call.
# Uses a small amount of speech-provider credit.
.venv\Scripts\python.exe -X utf8 -m backend.verify_voice
```

The verifier saves a synthetic response WAV in memory/evidence. Its approximate first-audio
measurement is one synthetic sample, not a production latency or capacity benchmark.
An isolated real-cloud run is recorded in local-voice-live.json and local-voice-live-browser.json;
it uses the ignored private live env, not the default root configuration. To select a private
test env for a worker, set `$env:VOICE_ENV_FILE="$PWD/.runtime/provider-live.env"` before launch.
Provider readiness is admin-only GET /readyz; it caches real probes for 60 seconds and can
use provider credits. GET /healthz is liveness. Configuration presence is not service health.
