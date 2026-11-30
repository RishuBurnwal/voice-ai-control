# BUGS — Voice AI Control

Status flow: NOTED -> EVIDENCE-PENDING -> CONFIRMED -> PLANNED -> IN-PROGRESS -> FIXED-VERIFIED

## Current verification index (2026-10-18)

This index supersedes statuses in the chronological investigation notes below.
Automated regression: evidence/backend-regression.txt, 313 passed, 3 dependency warnings.
Independent recheck: manual artifacts inspected against regression results and actual browser
screenshots. Phone and later feature gates remain unverified; subsequent live cloud results are recorded below.

| Bug | Status | Manual/tool proof under memory/evidence/ |
|---|---|---|
| BUG-001 scheduler count | FIXED-VERIFIED | BUG-001-manual-test.txt |
| BUG-002 formatter agreement | FIXED-VERIFIED | frontend-lint-final.txt |
| BUG-003 owned Windows process cleanup | FIXED-VERIFIED | native-foundation-manual.txt |
| BUG-004 invalid provider presence | FIXED-VERIFIED | BUG-004-manual-test.txt |
| BUG-005 native development SSR | FIXED-VERIFIED | browser-dev-after.txt |
| BUG-006 browser bootstrap fixture | FIXED-VERIFIED | browser-production-final.txt |
| BUG-007 changed credential destination | FIXED-VERIFIED | BUG-007-manual-test.txt |
| BUG-008 dosage output rejection | FIXED-VERIFIED | BUG-008-manual-test.txt |
| BUG-009 voice log privacy | FIXED-VERIFIED | BUG-009-manual-test.txt |
| BUG-010 selected env isolation | FIXED-VERIFIED | BUG-010-manual-test.txt |
| BUG-011 truthful local fallback | FIXED-VERIFIED | BUG-011-manual-test.txt |
| BUG-012 profile-aware CLI presence | FIXED-VERIFIED | BUG-012-manual-test.txt |

## Chronological investigation notes (retain original failures)


### BUG-001 — Successful archive sync reported as TypeError
- Status: CONFIRMED; Priority: High; Category: scheduler contract.
- Found: 2026-10-18 during rebuild audit.
- Reality: REALITY-CONFIRMED; memory/evidence/BUG-001-reality-check.txt.
- Evidence: real _run_once -> real _tick -> substituted provider result {synced: 2} yields
  last_result=error: TypeError, last_synced=0, run_count=0.
- Where: backend/session_scheduler.py _tick returns int; _run_once calls len(written).
- Disproof: existing test substitutes _tick with a list, bypassing the actual contract.
- Root cause: caller still expects collection after sync result changed to integer count.
- Scope: scheduler and test_session_media.py. No provider/account/media changes.
- Attempts: 0. Automated/manual verification pending.
- ELI10: do calls download ho jaate hain par counter unhe ginti ki jagah list samajhta hai.

### BUG-002 — Lint gate fails on formatter disagreement
- Status: NOTED; Priority: Medium; Category: tooling.
- Found: 2026-10-18 npm.cmd run lint -> 868 prettier/prettier errors, zero other rules.
- Scope/evidence pending captured machine-readable ESLint report; typecheck/build pass.
- Existing .prettierrc/.prettierignore were already deleted in user's dirty baseline.
- Do not mass-format UI to repair the lint gate; inspect intended formatting configuration first.

### BUG-003 — Windows launcher shutdown can leave Python server children running
- Status: CONFIRMED; Priority: High; Category: native process lifecycle.
- Evidence: memory/evidence/native-foundation-manual.txt shows WinError 32 on server.log after
  Popen.terminate()/wait(); .runtime/native-verify-kwtccz27/server.log contains Uvicorn children.
- Runtime verification exposed the same stop_process pattern in backend/local_runner.py.
- Impact: ports/log handles can remain owned; a restart check could hit an old process.
- Disproof: server.log contains an additional started child and the original server answered
  after its launcher exited. Cleanup is not proven by parent wait alone.
- Plan: Windows taskkill /PID /T for this exact owned live subprocess; POSIX terminate unchanged.
- Attempts: 1; manual verification remains FAILED until port closure and restart are proven.

### BUG-004 — New configuration check accepts an unsupported LLM provider
- Status: CONFIRMED; Priority: Medium; Found during foundation test.
- Evidence: test_runtime_configuration_never_returns_key_values failed: unsupported provider
  yielded missing=[] and configured=True. No credentials were exposed.
- Scope/doubt: preflight runtime_configuration and its new test only; use invalid setting names
  separately from missing ones. Do not invent a key mapping for an unknown provider.
- Alternative: label provider as missing; rejected because unsupported and absent differ.
- New file: no. Verify both valid presence and unsupported-provider rejection.

### BUG-005 — Development dashboard smoke fails with Nitro environment unavailable
- Status: NOTED; Priority: High; Category: dev hosting.
- Reality: six real Chromium smoke routes failed; Vite logged NitroViteError:
  Vite environment "nitro" is unavailable (503).
- Evidence: memory/evidence/browser-smoke.txt and test-results/runs/e2e-smoke-* screenshots.
- Disproof pending: production server rendered HTTP 200 in native launcher check; compare real
  browser on production before changing Vite/Nitro configuration.

### BUG-006 — Browser fixtures lack the admin-token bootstrap contract
- Status: CONFIRMED; Priority: Medium; Category: test harness.
- E2/E4: production trace test-results/runs/e2e-smoke-smoke-overview-chromium-retry1/trace.zip
  shows 404 http://127.0.0.1:8765/api/admin/token; tests/fixtures.ts has no handler while
  src/lib/api.ts loadAdminToken always calls it. All six production pages rendered but audit failed.
- Evidence: memory/evidence/browser-production-smoke.txt; real screenshot BUG-005-reality-check.png
  shows the fixture-induced remote-token banner, not a layout defect.
- Scope: fixtures.ts bootstrap + new model-profile read contract; no production auth relaxation.
- Approach: serve synthetic bootstrap token in fixture, keep all error assertions unchanged.
- Alternative: ignore 404 console errors; rejected because it would hide real failures.
- New file: no; existing browser fixture owns these routes. Graph fixture/bootstrap/API checked.
- Doubt: the UI may still fail after the fixture is corrected; rerun the same smoke suite.

### BUG-007 — A changed model endpoint silently inherits the old stored key
- Status: CONFIRMED; Priority: High; Category: credential handling.
- Reality: registry save accepted a different base URL with a blank key while retaining the old
  synthetic secret. Evidence memory/evidence/BUG-007-reality-check.txt.
- Root cause: blanket blank-key retention ignores destination change. A later test/inference
  would send the old credential to the newly selected destination.
- Disproof: all routes are admin-only, but destination changes still should require deliberate
  key entry, not silently reuse a secret the editor cannot see.
- Scope/doubt: ModelRegistry.save + profile tests + UI key help. Reject a changed URL while an
  old key exists unless a new key is explicitly supplied. Protocol-only edits on same URL keep
  keys. Alternative silently erase old key loses data; rejected. No new file.

### Model-profile browser iteration 1 — semantic title
- NOTED: browser test expected a level-2 heading; new CardTitle renders a div by default.
  Error-context AX tree shows model form is present, but no heading for its card.
- Scope: new ModelProfiles CardTitle only; add heading role/level, preserve visual design.
- Alternative: weaken the locator to text; rejected because the new region should have an
  accessible heading. Re-run browser flow before claiming feature verification.

### Editing tool encoding issue — recorded during model UI verification
- Python on this Windows host defaults to cp1252; a source read failed on UTF-8 curly quotes.
- No failed read overwrote ModelProfiles.tsx. Verify UTF-8 explicitly on all touched files;
  repair only encoding damage introduced by this session, without reverting user changes.
- Use read_text(encoding='utf-8-sig') and write_text(encoding='utf-8', newline='\n').

### BUG-008 ? Medication dosage slips through the response gate
- Status: CONFIRMED; Priority: High; synthetic speech candidate unexpectedly approved.
- Evidence: memory/evidence/BUG-008-reality-check.txt and new voice test failure.
- Disproof: user intent classification cannot protect against a model inventing clinical advice
  in response to a routine hours question. No alternate post-response checker is configured.
- Scope: existing medication rule and regression examples, local voice safety test.

### Synthetic voice harness iteration 1
- NOTED: isolated registry save returned HTTPException before audio; update_env requires an existing env file.
- Scope: initialize empty private temporary env in verify_voice.py; never create or modify root .env.

### P4.2 audio verification iteration 2
- NOTED: actual synthetic audio pipeline timed out; construction and REST provider checks alone do not prove frame flow.
- Evidence: memory/evidence/local-voice-audio.txt. Do not advance P4.2 gate.
- Next: collect frame counts and log source locations only (no transcript/provider strings), locate first stalled stage.

### P4.2 diagnostic result / approach change
- Frame counts were empty; worker.py:1201 proves StartFrame never traversed input.
- Harness input was bare FrameProcessor, whose process_frame does not forward frames (frame_processor.py:819-846).
- Replace harness input with an explicit pass-through processor; production WebRTC input already implements forwarding.
- This is an evidence-harness defect, not Deepgram network evidence. Real audio gate remains pending.

### BUG-009 ? Optional voice runner enables transcript debug logging
- Status: CONFIRMED; Priority: High; new optional worker not yet released.
- Static proof: installed runner/run.py:1961-1962 replaces sinks at DEBUG; tts_service.py:1419 logs prepared speech text.
- No existing app logging.json covers Loguru. Could log caller/model content on real use.
- Scope: local voice startup Loguru patcher and synthetic redaction test; never edit vendor source.

### BUG-010 ? Pipecat runner loads the root .env with override
- Status: CONFIRMED; source runner/run.py:169 calls load_dotenv(override=True) during import.
- Contradiction: local worker advertises VOICE_ENV_FILE isolation; runner can override process settings with unrelated root secrets.
- Scope: disable only dotenv load_dotenv side effect for optional worker; Settings still reads selected file explicitly.
- Alternative patch vendor source rejected. No new file. Verify explicit env remains unchanged through import.

### Voice host smoke iteration 1
- NOTED: loopback server did not become available within 30s; no audio service called.
- Capture direct startup with retained private synthetic env and inspect real CLI error.

### BUG-011 ? Local rejected reply promises unavailable human transfer
- CONFIRMED: local.safe_reply returns safety.SAFE_FALLBACK on rejection; this says it can connect a human, while the local worker has no transfer/message tool.
- Scope: local rejected-output response and its test. Retain shared gate result for other callers.
- Approach: truthful local-only non-answer; alternative implementing telephony early would violate ordered gates. No new file.

### BUG-012 ? CLI runtime presence ignores selected model profiles
- CONFIRMED: valid selected custom model reports missing legacy settings; evidence/BUG-012-reality-check.txt.
- Scope: runtime_configuration and its tests only; retain existing phone readiness contract.

### Tool limitation - final Graphify clustering
- Final code-only extraction succeeded: 1575 nodes, 3739 edges.
- Native cluster process exited 3221225477 (Windows access violation), without a Python error.
- Earlier clustered snapshot had 1574 nodes, 3615 edges, 80 communities.
- Final structural JSON is retained; do not claim latest HTML/communities are refreshed.
- This does not affect application runtime/tests. See graph-refresh-final.txt and graph-cluster-final.txt.

### Live provider access result - NVIDIA requested model
- NOTED: catalog HTTP200, nvidia/nemotron-3.5-lightning-30b-a3b listed, inference HTTP403 with the supplied key.
- Evidence: evidence/providers-live-inference.json. Gemini/Groq requested models both infer successfully.
- Do not infer invalid model ID or edit application protocols from access refusal. Investigate account-side error classification.

### Live browser iteration 1
- NOTED: Connect did not reach Disconnect within25s; no offer/start HTTP request appeared in voice server log.
- Evidence: evidence/local-voice-live-browser.json. Audio pipeline separately passed with real cloud inference.
- Need actual UI/error screenshot before attributing this to the worker; inspect prebuilt Connect interaction.

### Live browser iteration 2 - harness media permissions
- Actual screenshot/text shows INITIALIZED with Camera blocked; only microphone permission granted in test context.
- App requests fake video initialization before connect. Test must grant camera permission while retaining --use-fake-device-for-media-stream; real camera remains unused.
- Scope: ignored browser harness only. No production change from this evidence.

### Live browser iteration 3 / approach change
- Fake camera permission removed camera error but still no /start request; disproves camera as root cause.
- Prebuilt Connect handler silently returns when client is absent/not in allowed states; harness clicked before async transport initialization.
- Change approach: wait for explicit initialized transport state before clicking, rather than changing media permissions again.
- Keep worker untouched; limit remaining attempts per RULES failure protocol.

### Live browser issue resolution
- Harness initialization timing and early clip consumption confirmed; explicit initialized-state
  wait plus synthetic silent prefix yielded actual user text and model reply.
- Verified: local-voice-live-browser.json and inspected screenshot. No production patch needed.
- NVIDIA403 remains EVIDENCE-PENDING for cause; catalog200 is not inference verification.

### Edit correction - worker function declaration
- Own patch accidentally removed build_worker declaration; confirmed source before running tests. Restore declaration as part of intended voice integration before verification. No runtime was launched in this intermediate state.

### Persona migration verification
- Expected test fallout: real SQLite reaches new revision0002_persona_mode; old assertion expected0001_native. Storage CRUD/restart passed. Update assertion to new head and add explicit mode persistence coverage.

### Integration checks - SDK timeout and generated routes
- New LiveKit wrapper passed timedelta but actual SDK requires aiohttp.ClientTimeout (livekit_api.py:75); correct before live request.
- TypeScript cannot see new/phone until Vite regenerates routeTree.gen.ts; run build rather than hand-edit generated output.

### BUG-013 - Reference mutation discards unsaved persona edits
- Static proof: agent.tsx knowledge/memory/upload onSuccess replaces entire form with server soul; unsaved master prompt/rules are lost after uploading a company document.
- Scope: reference mutation success handlers only; merge knowledge/memory and saved preview while preserving editable form. Validate by filling prompt, uploading, then saving in real browser.

### BUG-014 - Embedded phone redirects to a different origin without microphone delegation
- Reality: fullapp browser persona/upload/memory/reload passed; phone connected/greeted but microphone blocked. Screenshot fullapp-browser-failure.png and fullapp-browser.json.
- Scope: phone iframe permission declaration. Its src is API8014/phone but redirects to voice7864/client; default src-scoped delegation does not include final origin.
- Approach: expose authenticated phone connection URL and use it as iframe src, avoiding a redirected cross-origin permission target. Alternative wildcard microphone permissions rejected. No new file; existing API/client/phone route.
- Also test runner command omitted workspace basetemp;7 tmp fixtures failed with environment permission error, while actual SIP protobuf tests passed. Re-run with existing verified command flags.

### Integrated browser retry fixture
- Persona persists correctly across runs; duplicate synthetic Memory notes made the harness strict unique-text locator fail before phone.
- Scope ignored harness: assert first matching persisted synthetic note. Do not delete user data or change product for test fixture duplication.

### BUG-015 - Legacy clinical intent classifier blocks generic company questions
- Reality: browser transcribed warranty/support-code question but replies cannot-connect-human; screenshot fullapp-browser-failure.png and classification BUG-015-reality-check.txt.
- Generic single-prompt persona must not inherit unknown-clinic-intent escalation. Keep emergency, explicit human request and privacy/credential controls; route ordinary unknown business questions to configured model.
- Scope: generic branch in safe_reply plus business regression; structured clinical behavior unchanged.

### BUG-016 - Launcher readiness still claims voice is unimplemented
- Reality: main.py --check output says this app does not run conversation, despite verified voice code and /phone flow.
- Scope: preflight readiness browser capability/report, business router supplied profile settings and tests. Keep legacy PSTN verification false; separate browser implementation from phone carrier/account readiness.

### Company voice live retry after clinical routing fix
- Transcription now reaches model path, but spoken generic request failure; fullapp-browser.json records exact flow.
- No assumption of provider defect: reproduce selected model adapter with saved persona and inspect authored error/type and budget only, never keys or raw provider bodies.

### Company and Memory live verification findings
- Actual model call returned correct warranty but no memory because the UI test had not enabled Memory; respect the toggle and enable explicitly in the scenario.
- Multi-part speech becomes multiple user turns; replacing retrieval context from only the final support-code question can discard the earlier warranty document. Query must include recent caller questions.
- Bundled legacy clinic knowledge should not inform a different company in single-prompt mode; exclude exact bundled reference entries from that mode without deleting stored data.
- Qwen default reasoning can consume a small output budget. Official Groq model docs support reasoning_effort=none for dialogue; configure tested voice profile explicitly rather than changing generic protocol behavior.

### Verification refinement - exact spoken warranty and turn pause
- Independent screenshot review: LiveKit visibly answered warranty+code; SmallWebRTC screenshot only showed code. Harness numeric /24/ could match timestamps/IDs, so strengthen to explicit warranty phrase.
- SDK default VAD stop is0.2s; synthetic compound question split mid-utterance and earlier reply was interrupted. Use configurable0.8s pause before turn end and one continuous compound question, then rerun both transports.
- No claim of SmallWebRTC company-answer verification until exact reply phrase appears.

### Turn finalization diagnosis
- Strict retry: SmallWebRTC exact warranty+memory passed; LiveKit finalized the first transcript while the remainder final arrived~0.2s later and interrupted that answer.
- Source confirms default LocalSmartTurn strategy, not just VAD stop, controls finalization. Switch to installed SpeechTimeoutUserTurnStopStrategy with explicit transcript wait and0.8s speech-resume floor; keeps final STT fragments in one caller turn.
- Typecheck found compiled_prompt optional value assigned explicitly under exactOptionalPropertyTypes; use empty-string fallback in reference merge.

## Integrated verification closure - 2026-10-18
BUG-013 FIXED-VERIFIED: actual browser filled master prompt, uploaded company document before
save, retained prompt, saved/reloaded. Evidence fullapp-browser.json/ai-persona-workspace.png.
BUG-014 FIXED-VERIFIED: iframe direct-origin connection receives synthetic mic and AI audio;
phone-persona-live.png/fullapp-browser.json. No wildcard microphone delegation.
BUG-015 FIXED-VERIFIED: ordinary single-prompt warranty question answers document facts and
memory. Structured/emergency regressions pass. Both transport screenshots independently viewed.
BUG-016 FIXED-VERIFIED: profile-aware CLI and provider readiness reflect browser capability;
integrated-settings-health.json records actual speech/model/LiveKit/DB probes healthy.
Turn finalization: explicit transcript-aware SpeechTimeout strategy combines delayed STT finals;
strict exact24-month warranty+BLUEBIRD checks pass on SmallWebRTC and native LiveKit.
Verification tooling: read attempt memory/inventory.md found no such file; use existing
memory/visual-map.md. Graph query piped to Select-Object truncated output; graph refresh below
uses complete subprocess capture. No product change required for either inspection issue.

## UI-017 credential help requested
User screenshot shows Client ID, Client Secret, JWT Credential and Phone Number labels without contextual help. src/routes/setup.tsx field loop renders only Label and Input. Screenshot supplied in conversation is reality evidence; no credential help elsewhere in that form.

UI-017 assembly check: AppShell does not wrap its content in TooltipProvider (only separate Sidebar component does). New tooltip must supply local provider before browser run; scope remains setup.tsx.

UI-017 browser verification attempt: page.goto localhost4175 timed out and no listener remained. Development server process lifetime failed before any help interaction; no product failure inferred. Retry using owned detached hidden process and DOM-content-loaded navigation, then clean up own process. Screenshot inspection attempted before harness completion found no file.

UI-017 harness retry reached connection refused because Chromium navigation raced server startup. Switch harness to explicit socket-readiness before navigation; prior timeout involved first dependency optimization, not a tooltip assertion failure.

UI-017 browser reached real form; tooltip appeared then vanished during sequential content checks while dev/build processes were active. Capture as verification failure, not pass. Switch to completed production build with no HMR to distinguish UI behavior from dev reload.

UI-017 production result: all four desktop hover/focus/Escape checks passed; mobile programmatic focus on offscreen trigger did not retain tooltip during viewport scroll. Use normal hover which scrolls target into view to verify mobile layout. Desktop screenshot independently shows requested translucent help. No product defect established by offscreen synthetic focus.

UI-017 FIXED-VERIFIED: all4 tooltip hover/focus/Escape flows and mobile viewport passed on production build. Screenshots independently reviewed. credential-help-browser.json; no real credential submission.

UI-017 screenshot review: mobile screenshot caught fade-in at near-zero opacity despite visible bounds assertion. Capture with finite animations disabled for settled visual proof; no product style change.

UI-017 mobile evidence refinement: settled check shows tooltip closes after resize/scroll, so earlier bounds PASS alone cannot establish readable mobile screenshot. Final harness centers trigger, waits for viewport scroll to settle, then focuses. Desktop hover/focus remains verified.

## FEATURE-018 occupied-port confirmation
Actual loopback listener reproduction: require_free_port raises already-in-use without offering choice. User explicitly requests click Yes to stop owner and continue, No preserves it. Scope main startup TCP API/dashboard/voice and native LiveKit TCP/UDP. PostgreSQL existing managed reuse is preserved. Initial inspection rg wildcard and python shell quote failed; rerun with glob flag/heredoc confirmed behavior.

FEATURE-018 real cross-process verification found probe bound successfully while separate synthetic listener remained alive (worker printed REPLACEMENT_BOUND without dialog). Windows bind-only is not reliable for detecting other-process listeners. Confirm occupied ports from exclusive socket bind and TCP listen, retain same requirement scope; test actual child process before closing gate. Existing same-process tests did not expose this.

FEATURE-018 diagnostic: Windows venv subprocess Popen PID22316 owns real child listener PID18068. Port probe correctly reports occupied. Dialog harness must match worker os.getpid(), not venv redirect launcher PID; cleanup must stop owned trees. Original missing-dialog result cannot prove a detection bug. Exclusive bind/listen retained as stronger availability check, independently verified occupied.

FEATURE-018 screenshot independent review found screen-region capture did not contain the owned dialog (desktop scaling/foreground mismatch). Removed incorrect image; switch private harness to PrintWindow of exact owned dialog, no desktop capture. Functional native click results remain valid.

FEATURE-018 FIXED-VERIFIED: real native No/Yes button clicks, replacement TCP/UDP binds and unrelated process survival pass;327 backend regressions pass. port-confirmation-manual.json and direct dialog PNG prove operation. No actual user port killed.

## GRAPH-019 explicit full graph rebuild
User explicitly invoked graphify for project root. Interpreter marker missing; resolved installed uv-tool Python directly. uv cache/tool-lock denied; no reinstall required. Automatic approval review rejected external Gemini semantic probe because README transfer could expose private project data. Do not retry external transfer or alternate vendor. Host extraction agents authorized by graphify skill, no external API. Prior native clustering crash known; use existing documented NetworkX fallback in isolated build runner.

GRAPH-019 complete with limitations: raw graph health warnings retained, two audio transcripts unavailable. Initial stdin multiprocessing error fell back to sequential AST successfully; private introspection script typo corrected. Final graph/HTML/query verified. External Gemini blocked by auto-review; host fallback completed without external transfer.

## BUG-020 startup and RingCentral setup (2026-10-19)
User reproduces failure after Preparing native LiveKit. Graphify.exe currently blocked by Application Control policy. rc-credentials.json unignored and contains app credentials only, no JWT. Existing startup catch hides OSError class/code; inspect binary execution before changes. No full credential values printed.

Recording integration connected fallout: Sessions Download MP3 label and api.downloadRecording hardcode .mp3 despite new valid WAV content type. Update label and derive extension from authenticated blob MIME; same media-flow scope.

## BUG-021 live demo offers unavailable transfer
Actual synthetic demo saved assistant sentence I can transfer your call or take a message for them while local worker has no transfer/message delivery tools. Current check_response_quality permits offer although earlier local runtime truthful fallback handles explicit human intent. Scope local.safe_reply model result guard and runtime capability prompt + regression. Preserve cloud account data and persona; never pretend tool action occurred.

BUG-021 same-pattern follow-up: second demo no longer offers transfer but says so I can pass that along to the appropriate team. Recording enables operator review, not automatic message delivery. Extend local capability guard to explicit send/forward/pass-along offers, same voice safety scope; retain artifact as before evidence.

BUG-020 FIXED-VERIFIED: actual main startup defaults200API/UI/voice with explicit policy fallback, no host security change. BUG-021 final real model demo no unsupported transfer/message-forward offer; both stereo tracks and final transcript persisted and decoded. Latest demo-recording-artifacts.json PASS. External RingCentral/PSTN remains unavailable until JWT/number/routing supplied.

BUG-021 final screenshot disproved narrow offer checks: model paraphrased I can help connect you / route your call correctly. Prior regex-only PASS is superseded. Change approach per retry rule: deterministically handle explicit contact/connect/reach-office requests before any model call; add optional help/route variants as output defense. No more reliance on model wording alone for unsupported routing requests. Never claim full safety from these selected examples.

BUG-021 regression caught changed legacy explicit-human response wording (1failed333passed). Preserve earlier requires_human branch first; new office-contact routing guard applies only after existing escalation behavior.

BUG-021 latest actual live request now returns deterministic cannot transfer calls response; final screenshot and stereo artifact independently verified. This supersedes previous regex-only claims. Browser recording and startup recovery FIXED-VERIFIED. Real RC account/PSTN still missing JWT/number/routing.

## BUG-022 RingCentral token endpoint (2026-10-21)
Live JWT probe returns HTTP404 for POST /restapi/v1.0/oauth/token. Official JWT flow documents /restapi/oauth/token. TOKEN_PATH in ringcentral_client.py and its mocked test repeat the same incorrect versioned path; both acquire and refresh share it. CONFIRMED runtime plus official reference https://developers.ringcentral.com/guide/authentication/jwt-flow. Initial sandbox ConnectionError is not an account rejection; escalated live request reached404. No credentials printed.

BUG-022 connected fallout: corrected endpoint returns token JSON but _token_from rejects missing refresh_token. Personal JWT response may omit refresh token per official token reference. Existing incomplete-response test incorrectly requires it. Need accept valid access-only response and re-acquire via JWT on expiry, retaining refresh support when supplied.

BUG-022 FIXED-VERIFIED: real JWT login twice PASS, extension Enabled and number inventory/call-log200; expiry/no-refresh and legacy refresh tests pass,336 backend tests pass. Proof ringcentral-jwt-live-20261021.json and ringcentral-jwt-recheck-20261021.json. Zero call records means no actual carrier recording proof.

2026-10-21 localhost verification tooling: Playwright pinned headless browser cache missing (chromium_headless_shell-1243); no product connection attempted. Check installed browser channels before downloading a browser.

## BUG-023 persona identity treated as human escalation (2026-10-21)
Actual local LiveKit browser test: What is your name, and which company do you represent? returns This local voice session cannot connect a human instead of saved Avatar/company. Active STT transcript and WAV writes work. Evidence local-final-persona-20261021.json and local-final-persona-failure-20261021.png. CONFIRMED actual UI/voice flow; inspect classifier before changing safety boundaries.

Direct RingCentral prototype outcome: SIP answered event and local media observed, but user confirms no call received on target. Never treat answered signaling as confirmed target pickup. Caller STT absent, investigate carrier announcement/early media and device eligibility; evidence ringcentral-direct-call-20261021.json, ringcentral-direct-call-artifacts-20261021.json. Prototype not production-complete.

BUG-023 FIXED-VERIFIED: exact actual browser persona question returns saved Avatar/company, live audio/transcript growth verified;342backend pass. Proof local-final-persona-after-20261021.json/png. RingCentral external blocker InternationalCalling false/AccountLimitation and actual two outbound Not Allowed0s are separate and not fixed.

FEATURE-024 verification: new route formatted with CLI default width but ESLint project uses different Prettier width;15format-only lint findings. Use project ESLint --fix on new route only. Backend347pass and frontendtypecheck pass; no functionality failure inferred.
