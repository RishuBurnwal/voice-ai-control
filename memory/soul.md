# SOUL - Voice AI Control

## Identity
Native Windows voice-agent dashboard, Python FastAPI backend and React/TypeScript frontend.
Operating rules: memory/RULES.md. Original master scope remains active, not fully complete.

## Current verified state (2026-10-18)
- Branch rebuild/voice-agent; legacy-snapshot protects committed HEAD only.
- Existing extensive dirty worktree preserved; no broad commit, reset or push.
- SQLite native foundation, Alembic, launch scripts, auth, request IDs and redacted logs.
- Named private model profiles and explicit Chat Completions, Messages and Responses protocols.
- 313 backend tests, frontend build/lint/typecheck, 7 production Chromium browser checks passed.
- Real Deepgram STT -> Groq -> Deepgram TTS and Gemini error fallback verified with authorized keys.
- Connected Chromium synthetic microphone conversation, audio reception and disconnect verified.
- P4.2 local voice verified; offline failover and all LiveKit/PSTN/business-tool gates pending.
- Live credentials/profiles only in ignored .runtime/provider-live.env; root configuration preserved.
- NVIDIA catalog accessible but requested-model inference403; cause unresolved.
- Semantic graph enrichment lacks valid credential; structural graph refreshed, not full semantic audit.

## Hard rules
Never commit credentials or .env. Preserve published history and existing data/worktree.
Require real evidence and manual proof. Presence, fake-vendor tests and actual calls differ.

## Bug patterns
Integer-count contract changes must be tested through the real caller/callee path.
Windows venv launchers may spawn children; parent exit is not proof of socket closure.
SDK runners may reset logging sinks or override dotenv; audit their startup side effects.
Lexical safety gates are limited; passing selected examples is not a complete clinical guarantee.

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

Windows occupied application ports now offer explicit runtime Yes/No consent (defaultNo); No leaves owner alive. Real synthetic native-dialog tests and327 backend regressions pass. PostgreSQL conflicts remain manual.

## Startup recovery, RingCentral configuration and local call recording ? 2026-10-19
User's real main.py failure reproduced: executing native LiveKit raises Windows Application
Control WinError4551. Launcher now catches only policy-block codes4551/1260/577, clearly marks
LiveKit/PSTN unavailable and continues with allowed SmallWebRTC. Other launch failures remain
fatal with safe class/code diagnostics. No security policy bypass, renamed binary or trust
change. Real PostgreSQL configuration/data preserved. Main started default API8000/UI3000/
voice7860 successfully; demo kept running in hidden owned process for requested user test.
Imported app clientId/clientSecret/server from root rc-credentials.json into ignored .env;
added exact credential export to .gitignore. Export has no personal JWT or owned number:
actual RingCentral login, recording retrieval, number routing and PSTN remain unverified.
An async request asks user to set JWT locally; never fabricated account access. RingCentral
REST archive credentials alone do not connect a telephone number into this AI pipeline.
VOICE_RECORDING_ENABLED=true in private .env/template; default Settings off for explicit
configuration. SDK bounded audio buffer stores16kHz stereo WAV (caller left/AI right), heard
STT/TTS transcript and metadata in existing data/call-sessions archive. Spoken notice precedes
greeting. Transcript taps separate speakers; snapshots exclude system prompt/credentials.
Normal disconnect flushes audio and marks ended; WAV MP3-aware authenticated MIME/range and
frontend download extension support retained with existing archive format. Sessions browser
played/decode and downloaded actual synthetic call WAV successfully. Physical mic untested.
Live synthetic input through actual STT/model/TTS recorded both non-silent tracks; first final
artifact1090300bytes, download200/seek206. Existing final record report updated per last demo.
Demo exposed unsupported transfer then message-forwarding offers. Runtime capability prompt
and local explicit-offer guard added; no user persona overwritten. Backend332passed/3dependency
warnings (7.54s), frontend typecheck/lint pass; actual main production build succeeded.
Evidence: demo-startup-policy-fallback.txt, demo-startup-health.json, ringcentral-demo-config.json,
demo-recording-browser.json, demo-recording-artifacts.json, demo-recording-live.png,
demo-recording-sessions.json/png, recording-final-regression.txt, recording-typecheck/lint.txt,
recording-secret-scan.json. Source/docs/evidence scan263files found0 supplied-secret matches.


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


2026-10-21 clarified target: app runs locally with internet/cloud APIs allowed, no public hosting needed.
BUG-023 structured identity routing fixed in local.safe_reply: narrow routine unclassified
identity questions pass to persona/model; human/clinical/emergency/fail-closed protection retained.
342 backend tests pass (3 dependency warnings). Exact failing browser question now answers
I am Avatar. I represent Mythica Cloud Services. Active archive status active, caller transcript
exists and WAV grows during call; disconnect finalizes. Proof local-final-persona-after-20261021.json/png.
Private harness first failed directory scan of calls.csv, fixed harness filtering only; no product defect.
Direct RingCentral eligibility: VoipCalling/WebSocket granted, WSS provisioning and actual
secure WebPhone registration PASS. OtherPhone device absent; existing WebRTC device can register.
Private SDK2.6.0 prototype bridges RingCentral WebRTC audio to existing local Pipecat pipeline.
Actual requested outbound attempt and explicit user-requested retry both logged by RingCentral
as Not Allowed, duration0. User confirms first call never received. SIP answered signaling is
not target pickup: never claim successful PSTN conversation from it. Definitive current feature:
InternationalCalling enabled=false, reason AccountLimitation; VoipCalling enabled=true.
Account owner/admin must enable eligible international calling/India destination with RingCentral;
no code retry/bypass can grant that entitlement. No account billing or calling restrictions changed.
Proof ringcentral-call-retry-20261021.json and ringcentral-extension-calling-features-20261021.json.
Direct calling remains a private prototype, not product-integrated or inbound/end-to-end verified.
Existing browser voice/recording/transcript and saved persona verified; real mobile calling NOT complete.


FEATURE-024 manual Call page2026-10-21: implemented /call and sidebar entry; existing shared
header shows current outbound number. Account eligibility and SIP registration APIs local+admin,
no-store; only allowlisted SIP session fields returned, no OAuth/JWT/app secrets. Browser official
WebPhone2.6.0 uses human microphone/output directly; no AI transport, auto-answer or recording.
Registration/dial/hangup/mute/disconnect states, E.164 validation, international-disabled destination
block and browser lifecycle cleanup implemented. Current +91 account restriction preserved.
Actual registration/disconnect/navigation cleanup +desktop/mobile screenshot and noAIrequests PASS.
347backendpass/3warnings, typecheck/build/lintpass. Real answered person-to-person conversation
and active-call mute/hangup not claimed tested; no new outbound carrier attempt from these UI checks.
Proof memory/evidence/manual-call-{browser,regression,typecheck,lint,build}-20261021.*
and manual-call-desktop/mobile-20261021.png. README explains operation and explicit limitations.
