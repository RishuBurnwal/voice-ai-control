# VERIFIED COMMANDS

| Purpose | Command | Actual result | Date |
|---|---|---|---|
| Python version | `python --version` | `Python 3.15.0` | 2026-10-18 |
| Node version | `node --version` | `v24.22.0` | 2026-10-18 |
| Graphify version | `graphify --version` | `graphify 0.9.67` | 2026-10-18 |
| Local graph extraction | `graphify extract . --force --code-only --no-cluster` | Wrote graph with 1,310 nodes and 3,151 edges | 2026-10-18 |
| Graph clustering | `graphify cluster-only . --no-label` | Wrote report with 1,363 nodes, 3,058 edges, 68 communities | 2026-10-18 |
| HTML export | `graphify export html` | `graph.html written` | 2026-10-18 |

## Native rebuild verification, 2026-10-18

- `.venv/Scripts/python.exe -X utf8 -m pytest backend/tests -q --basetemp=.runtime/pytest-final-proof -o cache_dir=.runtime/pytest-cache` -> 313 passed, 3 warnings; evidence/backend-regression.txt.
- `node node_modules/typescript/bin/tsc --noEmit` -> exit 0; evidence/frontend-typecheck-final.txt.
- `node node_modules/eslint/bin/eslint.js .` -> exit 0; evidence/frontend-lint-final.txt.
- `node node_modules/vite/bin/vite.js build` -> exit 0; evidence/frontend-build-final.txt.
- With QA_PRODUCTION=1 and PLAYWRIGHT_BROWSERS_PATH=.runtime/playwright: `node node_modules/@playwright/test/cli.js test tests/e2e/smoke.spec.ts tests/e2e/model-profiles.spec.ts --project=chromium` -> 7 passed (8.2s); evidence/browser-production-final.txt.
- Development smoke -> 6 passed; evidence/browser-dev-after.txt.
- `.venv/Scripts/python.exe -X utf8 -m backend.verify_voice` -> PASS real speech streams, synthetic model; evidence/local-voice-audio.txt.
- `.venv/Scripts/python.exe -X utf8 -m backend.voice.local --check` -> missing primary selection; evidence/voice-configuration-check.txt. Exit 2 is intentional, not healthy.
- Real worker `--port 7861`, synthetic VOICE_ENV_FILE -> browser 200, cross-site 403, Host 400, owned process stopped and port closed; evidence/local-voice-host-manual.txt.
- `uv --cache-dir .runtime/uv-cache pip check --python .venv/Scripts/python.exe` -> 109 packages compatible.
- `graphify extract . --force --code-only --no-cluster` -> AST extracted 145 files. With PYTHONUTF8=1, `graphify cluster-only . --no-label` -> 1574 nodes, 3615 edges, 80 communities; evidence/graph-refresh.txt.
- Always read/write UTF-8 explicitly in Python on this Windows host; cp1252 is the default console/file encoding. Use npm.cmd where a PowerShell npm command is needed.

Final structural graph refresh: graphify extract -> native exit 0, 1575 nodes, 3739 edges.
Final cluster-only -> native exit 3221225477 (Windows access violation); latest HTML is not refreshed.
Earlier clustering proof remains graph-refresh.txt. Structural data is usable; semantic coverage unavailable.

Live verification (2026-10-18, user authorized):
- `.venv/Scripts/python.exe -X utf8 .runtime/live_verify.py` -> real fallback and cloud audio PASS; provider/model keys loaded from ignored env only.
- PLAYWRIGHT_BROWSERS_PATH=.runtime/playwright, `node .runtime/live_browser.cjs` -> connected synthetic input/reply/audio/disconnect PASS; local-voice-live-browser.json/png.
- Owned worker on7862 stopped; socket closure and reply WAV independently checked.

## Integrated runtime verification - 2026-10-18
- `.venv/Scripts/python.exe -X utf8 main.py --env-file .runtime/fullapp.env --api-port 8014 --dashboard-port 3014 --voice-port 7864 --livekit-port 7884 --stop-file .runtime/fullapp.stop`: built production UI, started API/dashboard/voice/native LiveKit. Actual browser flows used those services. Cooperative stop -> launcher exit0 and all owned TCP8014/3014/7864/7884/7885 and UDP7886 released (integrated-shutdown.json). Default8000 unrelated service left alone.
- With PLAYWRIGHT_BROWSERS_PATH=.runtime/playwright: `node .runtime/fullapp_browser.cjs` then `node .runtime/livekit_fullapp_browser.cjs` -> both PASS. Actual UI upload/save/reload + exact24-month warranty/BLUEBIRD replies, real STT/LLM/TTS, synthetic microphone. Native LiveKit received64026 audio bytes/342 packets. JSONs and screenshots independently inspected.
- `.venv/Scripts/python.exe -X utf8 -m pytest backend/tests -q --basetemp=.runtime/tests -o cache_dir=.runtime/pytest-cache`: final integrated report319 passed,3 warnings (24.03s). Same verified workspace basetemp pattern used; see backend-integrated-final.txt.
- `node node_modules/typescript/bin/tsc --noEmit` and `node node_modules/eslint/bin/eslint.js .`: exit0; integrated output files. Production Vite build completed by actual launcher.
- With QA_PRODUCTION=1 and PLAYWRIGHT_BROWSERS_PATH=.runtime/playwright: `node node_modules/@playwright/test/cli.js test tests/e2e/smoke.spec.ts tests/e2e/model-profiles.spec.ts --project=chromium`:7 passed (8.2s), browser-integrated-regression.txt.
- `.venv/Scripts/python.exe -X utf8 main.py --check`: exit0, browser voice configured/implemented; presence-only, does not claim actual PSTN call. integrated-main-check.txt.
- `graphify extract . --force --code-only --no-cluster` with PYTHONUTF8=1: exit0;162 code files,1635 nodes/3921 edges. graph-integrated-final.txt. HTML clustering remains earlier snapshot.
- Exact supplied-key byte scan of341 source/docs/evidence text files:4 supplied keys checked,0 matches; integrated-secret-scan.json. git check-ignore confirms root .env and private runtime envs ignored.
- `git diff --check -- README.md .env.example main.py backend/config.py backend/local_runner.py backend/main.py src/components/AppShell.tsx src/lib/api.ts src/routeTree.gen.ts`: exit0; only expected CRLF normalization notices.

Credential help: `node node_modules/typescript/bin/tsc --noEmit`, `node node_modules/eslint/bin/eslint.js src/routes/setup.tsx`, `node node_modules/vite/bin/vite.js build` -> exit0. Owned production server HOST127.0.0.1 PORT4175, explicit socket readiness; PLAYWRIGHT_BROWSERS_PATH=.runtime/playwright `node .runtime/credential-help.cjs` -> PASS4 hover/focus/Escape checks, mobile bounds and masking. Owned server stopped in finally.

Final mobile screenshot: center trigger and settle resize/scroll before keyboard focus, then wait350ms for animation; production harness PASS with sustained visible tooltip. This supersedes earlier transient screenshot attempts.

Occupied-port verification: `.venv/Scripts/python.exe -X utf8 .runtime/verify_port_confirmation.py` -> real native No TCP, Yes TCP, Yes UDP PASS; disposable owners only, unrelated preserved, exact PrintWindow dialog screenshot. `.venv/Scripts/python.exe -X utf8 -m pytest backend/tests -q --basetemp=.runtime/port-final-regression -o cache_dir=.runtime/pytest-cache` ->327 passed/3 warnings/10.03s. `git diff --check -- backend/local_runner.py backend/tests/test_local_runner.py README.md` ->exit0.

Graphify full rebuild: installed tool Python C:/Users/rishu/AppData/Roaming/uv/tools/graphifyy/Scripts/python.exe; detect(.), extract(code,cache_root=.) ->1591nodes3991edges (sequential fallback); `.runtime/build_full_graph.py` + `.runtime/finish_full_graph.py` ->2380nodes4582edges226communities and3fresh outputs. `graphify query "require_free_port confirm_stop release_port" --budget 900` -> resolves new module/functions; `graphify benchmark` ->16.7x heuristic. Production local HTML checked in Chromium: canvas+search+selected node PASS. Host semantic usage unavailable, no external Gemini request. Detailed evidence full graphify prefix.

2026-10-19 startup/recording: native livekit-server.exe --version ->OSError WinError4551; pg_ctl --version ->18.4. Real main.py default ports now run via SmallWebRTC policy fallback, API/UI/client200. `.venv/Scripts/python.exe -X utf8 -m pytest backend/tests -q --basetemp=.runtime/recording-verified -o cache_dir=.runtime/pytest-cache` ->332passed3warnings7.54s. TypeScript noEmit and scoped ESLint exit0. `node .runtime/demo_recording_browser.cjs` ->real speech/model synthetic mic notice/transcription/disconnectPASS; WAV bothtracks decoded, authenticated download200/seek206. Sessions UI audio decode/download.wavPASS. Private secrets not printed; export/env gitignored.

Final backend command `.venv/Scripts/python.exe -X utf8 -m pytest backend/tests -q --basetemp=.runtime/recording-gated-final -o cache_dir=.runtime/pytest-cache` ->334passed4warnings7.57s (cache permission warning nonfatal). Final live harness now explicitly asserts cannot transfer calls, replacing earlier loose offer-absence check.

2026-10-21: .venv/Scripts/python.exe -X utf8 -m pytest backend/tests -q --basetemp=.runtime/rc-jwt-final-20261021 -o cache_dir=.runtime/pytest-cache =>336 passed,3 warnings,18.66s. Live RingCentralClient access_token/own_extension/phone_numbers/call_log probes with private Settings =>PASS, no credential output; evidence ringcentral-jwt-*-20261021.json.

2026-10-21 final demo readiness: actual main.py background startup with selected number and JWT; API/dashboard/voice all HTTP200. Evidence memory/evidence/ringcentral-demo-health-20261021.json. Owned stop marker .runtime/demo-20261021.stop; launcher record .runtime/ringcentral-demo.process.json. Syntax checks pass; selected source/evidence secret scan7files0matches. Real PSTN routing and provider recording remain unverified.


2026-10-21 requested outbound live test (target ending8036): actual authenticated
POST /api/livekit/calls with consent_confirmed=true returned HTTP409:
Local LiveKit supports browser rooms; PSTN needs LiveKit Cloud or a deployed SIP bridge and carrier trunk.
GET /api/livekit/status200 reports healthy local room service, no outbound trunk and pstn_verified=false.
Private .env has no external LiveKit credentials/outbound trunk/target allowlist. Local launcher supplies
room credentials only at runtime; not a contradiction with empty private external fields.
No carrier call was established; no new phone-call audio/transcript was produced or verified.
VOICE_RECORDING_ENABLED is true but that is configuration, not live PSTN recording proof.
Evidence memory/evidence/outbound-request-20261021.json. Existing auth/protection was preserved;
no unrelated RingOut call without AI media, no provider purchase or call-routing setting changes.
Next: approved external LiveKit/SIP bridge and eligible outbound carrier trunk with destination access,
then target allowlist, restart, dial and observe real connected-call media/transcription + finalized files.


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


2026-10-21 Deepgram STT/TTS request: existing private configuration already uses
STT deepgram/nova-3/en and TTS deepgram/aura-2-thalia-en with saved user-provided key.
No source changes, no duplicate secret, no provider migration needed. Actual synthetic
TTS POST /v1/speak200 returned126764 WAV bytes,24kHz mono; STT POST /v1/listen200
transcribed the generated sentence correctly. Result PASS. Streaming WAV header frame
count is not used as decoded-duration evidence. Proof memory/evidence/deepgram-stt-tts-20261021.json.
Existing actual localhost LiveKit browser STT/AI/TTS recording proof remains
localhost-livekit-browser-20261021.json and localhost-livekit-artifacts-20261021.json.
No new PSTN test/claim. No key or credential fragment printed or saved in evidence.


## Live readiness audit - 2026-10-21
User requested complete fixes and go-live. Current reality checks found no reproduced failure
in the checked local flows; no speculative application-code change made. Backend336passed,
3dependency warnings; frontend typecheck and scoped calling/persona/settings lint exit0.
Actual production dashboard eight routes200, no page errors/error boundary. API health/readiness,
phone connection, LiveKit status, calls, appointments, sessions/status and soul200; protected
calls/soul/sessions without bearer401. Saved real synthetic LiveKit call WAV download200,
range206/128bytes, valid16kHz stereo decoded301400frames, user+assistant transcript present.
Proof memory/evidence/live-readiness-{backend,typecheck,lint,api,browser,recording}-20261021.*
and live-readiness-dashboard-20261021.png. Earlier same-session actual local LiveKit audio and
Deepgram TTS/STT roundtrip PASS remain independent speech proof; no real PSTN proof.
Public deployment NOT performed: no chosen deployment target/domain/access supplied,
PUBLIC_BASE_URL empty. Current dev services intentionally loopback and voice client restricted
to localhost; public operation requires deliberate HTTPS/origin/auth deployment configuration.
No tunnel made public, no paid infrastructure provisioned, no carrier route guessed.
Outbound trunk absent; current local LiveKit room service healthy. User clarification pending:
public website vs real phone calls/both, existing hosting/server/domain, local-only carrier secrets.
Records only; no new product file/dependency and no additional full-source audit claim.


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
