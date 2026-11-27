# Voice AI Control

A self-hosted AI phone receptionist you can actually answer the phone with.

The browser **is** the softphone: it registers a VoIP.ms SIP subaccount over WSS, so a real
PSTN call lands in your dashboard, the AI agent joins that call, and the transcript, recording
and call history stay on your machine. No hosted voice platform, no per-minute AI vendor.

```
Caller ──PSTN──▶ VoIP.ms DID ──SIP/WSS──▶ Browser softphone ──▶ AI agent ──▶ Caller
                                              │
                                              ├─ live transcript
                                              ├─ stereo recording
                                              └─ call history (SQLite/PostgreSQL)
```

## Features

- **Real phone line, owned by the app.** A VoIP.ms DID routed to a SIP subaccount is answered
  by the dashboard (`/call`), not by a handset. Outbound calls go out on the same line.
- **The AI joins the live call.** The far party's track is forwarded to the local voice worker;
  the worker's synthesized audio replaces the microphone. The caller talks to the agent, and
  you can watch the transcript in real time.
- **Live transcription** with Deepgram (Nova-3) for both speakers, bilingual-safe, with
  timestamps tied to the call start.
- **Call history and sessions** — every call lands in `data/call-sessions/<day>/<call_id>/`
  with `session.json`, `transcript.md` and (when recording is on) a stereo `recording.wav`.
  VoIP.ms call detail records are synced in as well, so calls answered elsewhere are not lost.
- **Bring your own model.** OpenAI, Anthropic, Groq or any OpenAI-compatible endpoint, with a
  primary and a fallback profile. Keys are stored server-side only.
- **Editable agent.** System prompt, knowledge base, shared memory and business documents are
  edited from `/agent`; appointments come from an Excel/CSV file in `/appointments`.
- **Readiness that does not lie.** `GET /api/readiness` reports what is configured, what is
  missing, and what has never been verified with a real call.

## Stack

| Layer | Choice |
| --- | --- |
| Dashboard | React 19, TanStack Start/Router, Tailwind CSS 4, shadcn-style UI |
| API | FastAPI, Pydantic Settings, SQLAlchemy, Alembic |
| Database | SQLite (default) or PostgreSQL |
| Voice worker | Pipecat, Deepgram STT/TTS, optional Cartesia |
| Telephony | VoIP.ms REST API + SIP.js (WSS) in the browser |
| Tests | pytest (backend), Playwright (dashboard) |

## Requirements

- Python 3.12
- Node.js 22.12+
- A VoIP.ms account with: an API account, one DID, and one SIP subaccount
- A Deepgram API key (speech), plus one LLM key
- Windows, macOS or Linux. Windows is the primary target (`python main.py` is a single entry point).

## Quick start

```bash
git clone https://github.com/RishuBurnwal/voice-ai-control.git
cd voice-ai-control

# 1. Configure. Never commit .env.
cp .env.example .env

# 2. Start everything (creates .venv, installs deps, runs API + dashboard + voice worker)
python main.py
```

Then open:

| URL | What |
| --- | --- |
| http://localhost:3000 | Dashboard overview |
| http://localhost:3000/call | The phone line (connect, dial, answer) |
| http://localhost:3000/calls | Call history and transcripts |
| http://localhost:3000/agent | Agent prompt, knowledge, memory |
| http://localhost:3000/setup | Provider credentials |
| http://127.0.0.1:8000/docs | API reference |

`python main.py --check` validates configuration without starting anything.
`python main.py --smoke-test` starts the stack and probes the endpoints.

## Configure VoIP.ms

Three separate things in the VoIP.ms portal, and all three are required:

1. **REST API account** — *Main Menu → SOAP and REST/JSON API*. This is **not** your website
   login. Set `VOIPMS_API_USERNAME` / `VOIPMS_API_PASSWORD` from it.
2. **SIP subaccount** — *Main Menu → Sub Accounts*. Set `VOIPMS_SIP_USERNAME`,
   `VOIPMS_SIP_PASSWORD` and `VOIPMS_SIP_SERVER` (e.g. `atlanta.voip.ms`).
3. **DID routing** — set `VOIPMS_DID` to the number callers dial, and point that DID at the
   subaccount in the portal. Without this step an inbound call never reaches the app.

Verify the account read-only before dialling anything:

```bash
python -m backend.verify_voipms
```

It prints masked values, the balance, whether the DID and subaccount exist, the registration
state and the last few call detail records. It places no call and changes no setting.

## Key configuration

All of it lives in `.env`; `.env.example` documents every key.

| Variable | Purpose |
| --- | --- |
| `ADMIN_API_TOKEN` | Bearer token for the protected API. Generated on first run if empty. |
| `DATABASE_URL` | `sqlite:///data/voice-agent.db` by default, or PostgreSQL. |
| `TELEPHONY_PROVIDER` | `voipms` (the only provider). |
| `VOIPMS_API_USERNAME` / `VOIPMS_API_PASSWORD` | REST API account for balance, DIDs and CDRs. |
| `VOIPMS_DID` | The number the agent answers, `+1XXXXXXXXXX`. |
| `VOIPMS_SIP_*` | Subaccount used by the browser to register the line. |
| `DEEPGRAM_API_KEY` | Speech-to-text and default text-to-speech. |
| `LLM_PROFILES_JSON` / `LLM_PRIMARY_PROFILE` | Model profiles and which one answers. |
| `VOICE_RECORDING_ENABLED` | Store call audio and transcripts locally. |
| `CALL_SESSION_ROOT` | Where sessions are written (`data/call-sessions`). |

## How the AI joins a call

1. The page registers the SIP subaccount (`POST /api/manual-phone/register` hands it the
   subaccount credentials — loopback and admin token only).
2. On answer, the browser opens a WebRTC connection to the local voice worker
   (`http://127.0.0.1:7860`), sends it the far party's audio track and replaces the outbound
   microphone track with what the worker returns.
3. Deepgram transcribes both sides; the transcript is streamed to the UI and saved with the
   session. The recording is mixed locally.

The API account password never reaches the browser. Only the SIP subaccount's credentials are
handed out, only to a loopback request with the admin token, and only in memory.

## Project layout

```
backend/            FastAPI app: business API, call store, sessions, voice worker glue
  telephony/        Provider clients (VoIP.ms REST)
  voice/            Pipecat pipeline
  migrations/       Alembic migrations
  tests/            pytest suite
src/                Dashboard (routes, components, api client)
  lib/voipms-softphone.ts   SIP.js softphone
tests/              Playwright e2e, a11y and contract tests
scripts/            Local dev helpers
main.py             Single entry point: venv, API, dashboard, voice worker
data/               Database, sessions, logs (git-ignored)
```

## API surface

Reading, with the admin token:

```
GET  /api/calls                    GET  /api/sessions            GET  /api/readiness
GET  /api/calls/{id}               GET  /api/sessions/{day}/{id} POST /api/sessions/sync
GET  /api/appointments             GET  /api/providers           GET  /api/settings/provider
GET  /api/soul                     GET  /api/admin/token         POST /api/manual-phone/register
```

Writes are the same shapes: `PUT /api/soul`, `POST /api/soul/knowledge`,
`POST /api/calls/{id}/transcript`, `POST /api/settings/provider`, model profiles under
`/api/profiles`. `GET /api/admin/token` and `POST /api/manual-phone/register` are
loopback-only by design.

## Tests

```bash
# Backend
.venv\Scripts\python.exe -m pytest backend/tests -q      # 311 tests

# Dashboard types, lint, build
npx tsc --noEmit
npx eslint .
npm run build

# End-to-end (starts a mock provider on :8766 and drives the real UI)
npx playwright test
```

## Security notes

- `.env`, `data/`, recordings, logs and credential exports are git-ignored; nothing secret is
  tracked in this repository.
- Secrets are held as `SecretStr` server-side and never echoed in API responses or logs.
- Protected routes require the admin bearer token; the token endpoint and the SIP hand-out
  additionally refuse non-loopback callers.
- This is a local-first application. If you expose it, put it behind a reverse proxy with TLS
  and authentication, and set `CORS_ORIGINS` accordingly.

## Status and limitations

- The VoIP.ms line is implemented end to end, but a live carrier call still needs real
  credentials and one authorized test destination. Until that is run, SIP registration and
  call audio are **unverified** — `GET /api/readiness` says exactly that instead of claiming
  success.
- VoIP.ms exposes call detail records, not transcripts. A call answered outside this app
  therefore has history but no transcript.
- International dialling is off unless `VOIPMS_INTERNATIONAL_CALLING=true` and the VoIP.ms
  account allows the destination.
- Google Calendar sync and S3 recording offload are scaffolded but not active.

## License

No license file is included yet. Treat the code as all-rights-reserved until one is added.
