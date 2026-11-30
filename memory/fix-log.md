# FIX LOG

2026-10-18 native rebuild: memory/bugs.md current index supersedes chronological statuses.

- BUG-001: scheduler count; proof memory/evidence/BUG-001-manual-test.txt.
- BUG-002: formatter agreement; proof memory/evidence/frontend-lint-final.txt.
- BUG-003: owned Windows process cleanup; proof memory/evidence/native-foundation-manual.txt.
- BUG-004: invalid provider presence; proof memory/evidence/BUG-004-manual-test.txt.
- BUG-005: native development SSR; proof memory/evidence/browser-dev-after.txt.
- BUG-006: browser bootstrap fixture; proof memory/evidence/browser-production-final.txt.
- BUG-007: changed credential destination; proof memory/evidence/BUG-007-manual-test.txt.
- BUG-008: dosage output rejection; proof memory/evidence/BUG-008-manual-test.txt.
- BUG-009: voice log privacy; proof memory/evidence/BUG-009-manual-test.txt.
- BUG-010: selected env isolation; proof memory/evidence/BUG-010-manual-test.txt.
- BUG-011: truthful local fallback; proof memory/evidence/BUG-011-manual-test.txt.
- BUG-012: profile-aware CLI presence; proof memory/evidence/BUG-012-manual-test.txt.

Final regression: memory/evidence/backend-regression.txt, 313 passed. Frontend lint,
typecheck/build exit 0; production Chromium 7 passed, dev smoke 6 passed. Real speech services
roundtrip through synthetic model passed. Later live gates remain in Docs/WORKFLOW.yaml.

## 2026-10-18 - User-authorized real cloud tests
User explicitly authorized temporary Gemini/Groq/NVIDIA/Deepgram keys. Never copied keys into
reports/source/commits. Stored private configuration/profiles only in ignored
.runtime/provider-live.env; root .env and unrelated running services preserved.

Live requested-model results: Gemini gemini-2.5-flash PASS (1.641s); Groq qwen/qwen3.8-27b PASS
(0.375s). NVIDIA model catalog200, requested model listed, inference403; cause unresolved.
Evidence: providers-live-inference.json and nvidia-live-access.json.

Deliberately invalid Groq model triggered real Gemini fallback: PASS (providers-live-fallback.json).
Real streaming Deepgram STT -> Groq -> Deepgram TTS: PASS, two successful model requests,
426242 reply PCM bytes; WAV8.88s, approximate speech-end/first-audio sample0.984s.
Evidence: local-voice-live.json and local-voice-live-reply.wav. One sample is not a latency SLA.

Real Chromium browser with synthetic WAV microphone: user transcription and assistant reply
visible; WebRTC connected,123651 received audio bytes/987 packets; Disconnect PASS. Screenshot
independently inspected. Owned test server stopped and port7862 closed. No real microphone,
camera, PSTN call or customer data. Evidence: local-voice-live-browser.json/.png.

Initial browser harness clicked before async client initialization; after waiting for explicit
initialized state, connection worked. Added silent prefix so speech occurs after connection;
greeting playback alone was not counted as conversation success. Production code unchanged.
P4.2 local voice gate done. P4.3 offline speech failover/recovery next; LiveKit/SIP and later
master features remain pending. Prior 313-test/source/browser regressions were not rerun for
this documentation and private-harness-only continuation.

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

## Credential field help - 2026-10-18
Added Info buttons beside Client ID, Client Secret, JWT Credential and Phone Number on Provider
setup. Existing Radix tooltips provide translucent blurred panels describing purpose, use and
where to obtain each value. Keyboard focus opens help; Escape dismisses it. Existing labels,
password masking, provider save flow and credentials remain unchanged. No new dependency.
Official references: https://developers.ringcentral.com/guide/getting-started/register-app and
https://developers.ringcentral.com/guide/getting-started/create-credential .
Verified typecheck, scoped ESLint and production Vite build exit0. Actual production Chromium
UI: four hover/focus/Escape checks PASS;390px layout fits viewport; password masking preserved,
no runtime errors. Synthetic API only; no credentials submitted. Evidence:
credential-help-browser.json, credential-help-desktop.png, credential-help-mobile.png,
credential-help-typecheck.txt, credential-help-lint.txt, credential-help-build.txt.
Initial dev optimization/navigation and offscreen mobile focus harness failures are documented
in bugs.md; final production interaction passes. Real mobile touch device not tested.

## Occupied-port permission flow - 2026-10-18
Implemented Windows native Yes/No dialog for API/dashboard/voice and local LiveKit TCP/UDP
startup conflicts. Shows exact port/protocol, process name and PID, with default No. No/API
failure leaves owners running and cancels startup. Explicit Yes stops confirmed process handles,
rechecks availability and allows the new service to bind. Port ownership is revalidated after
consent; protected/unidentifiable/changed owners fail closed. Handles prevent PID reuse from
redirecting termination. No process-tree kill for user-owned conflicts; only actual confirmed
port owners. Existing PostgreSQL reuse/manual conflict handling remains unchanged.
Manual verification used disposable processes only: native No click preserved listener; native
Yes clicks stopped TCP and UDP owners, then replacement sockets bound successfully; unrelated
listener stayed alive. Exact owned-dialog PrintWindow screenshot independently inspected.
Evidence: memory/evidence/port-confirmation-dialog.png, port-confirmation-manual.json.
Regression:327 passed,3 dependency warnings (10.03s), port-confirmation-regression.txt.
Initial venv PID/screen-capture harness findings documented; actual child-PID dialog lookup and
owned-tree harness cleanup fixed. No actual user service/default port was terminated in tests.
README explains permission and interruption behavior. Non-Windows remains manual resolution.

## Full Graphify rebuild - 2026-10-18
Explicit user invocation graphify(.) completed with host semantic extraction and local graph
processing.339 detected/~344834words:167code99documents2PDF69images2audio.337 represented;
all170 semantic document/PDF/image files covered by74chunks, no skipped semantic source.
Both WAVs untranscribed: faster-whisper unavailable. AST1591nodes3991rawedges; merged758semantic
nodes/643edges plus172 literal repository-path citation bridges. Final2380nodes4582edges,
226 labeled communities. Built-in NetworkX Louvain fallback avoids known native Leiden crash.
Report/HTML/JSON refreshed together. HTML Chromium canvas/search(confirm_stop)/selection PASS,
no runtime errors; graph query resolves current port_conflicts functions and source lines.
Outputs checked locally against4 supplied API keys:0matches. No application source edited.
Automatic approval review rejected Gemini probe due private README external-transfer risk;
no external semantic request ran or alternate vendor used. Host token/cost usage unreported,
not measured zero. Cost tracker marks unmetered run explicitly. No added hook or service.
Raw health warning retained:283dangling-endpoint edges4selfloops183undirected endpoint collapses
(incl34duplicates),31additional postbuild resolution/stubnodes. These limit graph completeness;
not application defect evidence. Benchmark heuristic16.7x reduction (~9512querytokens), baseline
119000words differs from actual scan344834words; not a production performance guarantee.
Evidence graphify-full-extraction.txt, graphify-full-build.txt, graphify-full-export.txt,
graphify-full-health.json, graphify-full-query.txt, graphify-full-benchmark.txt,
graphify-full-browser.json, graphify-full-visualization.png, graphify-full-analysis.json.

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
