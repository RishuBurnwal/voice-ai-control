## 2026-10-19 operational update

Actual main.py startup now continues with SmallWebRTC when host Application Control blocks
native LiveKit (WinError4551); no policy bypass. API8000, dashboard3000 and voice7860 verified.
Recording enabled in private env: actual synthetic browser call saved stereo WAV, caller/AI
transcript, authenticated seek/download and playable Sessions UI. Latest backend334passed;
3 dependency warnings plus pytest cache write permission warning. Frontend lint/typecheck pass.
External RingCentral app credentials imported privately; no JWT/number in export, so real
account login and number-to-AI routing remain unverified. See README for exact prerequisites.
Local recording does not complete the broader external PSTN/egress/retention gate.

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

# Rebuild checkpoint - 2026-10-18

The project is partially rebuilt. The complete master-prompt feature list is not finished.
Root PROGRESS.md and DECISIONS.md are authoritative; WORKFLOW.yaml tracks each ordered gate.

| Area | Verified behavior | Evidence under memory/evidence/ |
|---|---|---|
| Native storage | Real SQLite migration, CRUD, auth, rollback and restart persistence | native-foundation-manual.txt |
| Windows launcher | API/dashboard start, request ID, shutdown, .env byte preservation | native-launcher-manual.txt |
| Model profiles | Private storage, all requested fields, three protocols, primary/fallback | model-profiles-tests.txt; browser-production-final.txt |
| Browser UI | Seven production Chromium tests; desktop/mobile screenshots | FEATURE-model-profiles-after.png; FEATURE-model-profiles-mobile.png |
| Development server | Six Chromium page smoke checks | browser-dev-after.txt |
| Speech services | Real Deepgram TTS/STT service health | provider-health-live.txt |
| Voice frame pipeline | Real Deepgram streaming speech, synthetic loopback model, playable reply | local-voice-audio.txt; local-voice-synthetic-reply.wav |
| Voice host | Browser client 200, cross-site 403, Host 400, owned process/port cleanup | local-voice-host-manual.txt; local-voice-client.png |
| Backend regression | 313 passed, 3 dependency warnings | backend-regression.txt |
| Source gates | Typecheck, lint, production build exit 0 | frontend-typecheck-final.txt; frontend-lint-final.txt; frontend-build-final.txt |

The voice audio result used an explicitly synthetic model endpoint. It proves actual STT and
TTS frame flow through the selected-model adapter. It does not prove any commercial model,
connected browser conversation or phone call. One approximate first-audio sample was 0.203s;
this is not a production latency, interruption or load benchmark.

Start the dashboard using `.venv\Scripts\python.exe main.py`. In Settings, disable demo data,
add a model profile, select Primary and Test it. Keys stay in the private backend .env. Use
the runbook to install the optional voice lock and run `python -m backend.voice.local` with
the project venv. Restart that worker after changing the saved model or persona.

The local worker has no booking, message persistence, transfer or recording tools. The
existing dashboard archive and business records are separate. No automatic migration of
existing PostgreSQL/customer data occurred. Unrelated pre-existing worktree changes remain.

Follow-up live verification completed with user-authorized temporary keys:

| Provider/test | Actual result | Evidence under memory/evidence/ |
|---|---|---|
| Gemini gemini-2.5-flash | Live inference PASS | providers-live-inference.json |
| Groq qwen/qwen3.8-27b | Live inference PASS | providers-live-inference.json |
| NVIDIA requested Nemotron | Catalog 200 and model listed; inference 403 | providers-live-inference.json; nvidia-live-access.json |
| Groq error -> Gemini | Deliberately invalid primary model; real fallback PASS | providers-live-fallback.json |
| Real voice pipeline | Deepgram streaming STT -> Groq -> Deepgram streaming TTS PASS | local-voice-live.json; local-voice-live-reply.wav |
| Connected browser | Synthetic user speech transcribed, model reply visible, received audio, disconnect PASS | local-voice-live-browser.json; local-voice-live-browser.png |

The real cloud audio WAV is 8.88 seconds at 24kHz. Approximate first-audio sample: 0.984s.
Browser received 123651 audio bytes / 987 packets. Screenshot independently confirms both
synthetic user text and assistant reply, rather than just greeting playback. Owned test server
stopped and its port closed. No actual microphone, camera or phone number was used.
Earlier synthetic-model results above remain historical evidence and are superseded for P4.2.
NVIDIA HTTP403 cause remains unverified; do not treat catalog access as inference permission.
Keys/profiles reside only in ignored .runtime/provider-live.env. Root .env was not modified.

P4.2 local voice gate now passes. LiveKit service verification still needs its own credentials.
Next proceed in order: Moonshine/Kokoro failover and recovery; LiveKit; SIP inbound/outbound;
campaign safeguards; persisted live state; recording; post-call; supervision/transfer;
Calendar and ICS; RingCentral integration; Dograh workflow; full legacy parity and hardening.
LiveKit/SIP requires account credentials and an owned eligible test number at its own gate.

Self-review covered new storage, migration, lifecycle, authentication, secret storage and
protocol data flow, model fallback, optional voice imports and logging side effects. It found
and repaired endpoint-key reuse, dosage output, debug speech logging, dotenv override and
legacy-only CLI model diagnostics. Regression tests and manual evidence cover those cases.
This is a local single-operator checkpoint; production concurrency, failover, webhooks, live
telephony, complete clinical safety, full parity and multi-browser coverage are not established.
