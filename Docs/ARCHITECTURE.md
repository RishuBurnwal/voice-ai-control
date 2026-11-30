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

﻿# Native runtime design

## Compatibility and data flow

```mermaid
flowchart LR
  UI[Existing React dashboard] --> API[FastAPI compatible routes]
  API --> Store[Existing stores / pool contract]
  Store --> SQLite[SQLAlchemy SQLite + Alembic: new installs]
  Store --> PG[Optional existing PostgreSQL]
  API --> Archive[Local session files]
  Archive --> RC[RingCentral REST archive]
  Voice[Planned Pipecat worker] --> LK[Planned LiveKit rooms and carrier SIP]
```

The first gate preserves dashboard routes and implements native storage, startup and presence
checks. SQLite uses one transaction per store connection, foreign keys, busy timeout, WAL,
and an Alembic baseline. Existing PostgreSQL installations retain their pool and data.
A narrow SQL compatibility adapter handles the existing store statements; parameter values
are always bound separately, never interpolated. New SQL requires SQLite integration coverage.
No automatic data migration. Backup before manual migration/legacy retirement.

Planned worker: VAD -> Deepgram/Moonshine -> context -> configurable LLM ->
Deepgram/Kokoro -> output. Workers own media; API owns admin and persistence. Provider health
must distinguish missing configuration, unreachable service, and successful real probes.
The existing /health is DB readiness, /health/live is liveness; these meanings stay stable.

## Failure modes

| Failure | Required behavior |
|---|---|
| DB unavailable | startup fails closed; readiness 503 without credentials |
| Missing provider key | dashboard still starts; feature explicitly unavailable |
| RingCentral sync failure | scheduler records class, retries next interval |
| Unsupported fallback language | planned degraded response + handoff/callback |
| Deepgram outage | planned bounded failover and health-based failback |
| Missing calendar | planned ICS fallback; never claim remote booking |
| Missing LiveKit/SIP | no phone-call claim; local test adapters only |

## Dograh spike decision

Mode C (patterns only), provisional pending workflow implementation. Current official deployment
index documents Docker and remote server paths; no native SQLite-only Windows instructions were
established. Its documented build-from-source route also uses Docker. That documented route
would contradict native foundation requirements. No Dograh service was installed or run and no integration success
is claimed. Mode B remains an optional future account-backed integration; no paid service enabled.
Sources: https://docs.dograh.com/llms.txt and https://docs.dograh.com/deployment/docker.md.
Evidence: memory/evidence/P2-dograh-docs.txt. Local from-source execution remains UNVERIFIED.

## Gates and measurements

Never treat fake audio or synthetic transcripts as actual STT/TTS. The local voice gate needs
playable speech input/output, real transcripts and monotonic timing; latency/capacity targets
remain unmeasured until that pipeline exists. No PSTN calls without an owned verified number.
API schema is generated by FastAPI /openapi.json and the legacy contract is in LEGACY_AUDIT.md.

Current optional worker: backend/voice/local.py, Pipecat 1.12.0, WebRTC loopback client.
Real streaming Deepgram STT/TTS reached a loopback model emulator and produced a playable WAV
(memory/evidence/local-voice-audio.txt). Subsequent user-authorized live tests verified Groq and
Gemini inference, real Deepgram/Groq voice and a connected synthetic-microphone browser
conversation (local-voice-live.json and local-voice-live-browser.json). NVIDIA requested-model
inference returned403. This is not a LiveKit, telephony, offline-failover or full business-tool implementation.
