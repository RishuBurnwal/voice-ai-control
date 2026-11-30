# FIX PLAN

No confirmed fixes are planned yet. The repository baseline is currently dirty; bootstrap
documentation and audit artifacts must not overwrite existing work.

## 2026-10-18 rebuild scope and doubt check

- Goal: requested master-prompt rebuild; preserve all current UI contracts and private data.
- Before feature edits: establish audit/design, native dependencies and real baseline.
- Graph query: database/create_pool/config/schema/local_runner/business_api (1,363-node graph),
  checked against actual SQL callers; graph is structural, not runtime proof.
- Foundation files: config.py, database.py, schema.py, local_runner.py, foundation tests,
  .env.example, dependency locks, native scripts and verification.
- Out of scope for foundation: UI redesign, legacy deletion, existing .env/database mutation,
  phone calls, provider credential checks and claims of working audio.
- Approach: retain current persistence contract and add a SQLite adapter with real SQL tests.
- Alternative: rewrite every store to ORM now; rejected because it expands API regression scope
  and discards the existing PostgreSQL compatibility before parity is demonstrated.
- New files: native scripts and dedicated SQLite adapter/test need independent responsibilities;
  database.py remains factory, schema.py remains migrations. Audit/control docs are required
  deliverables and do not fit the existing master prompt or progress log.
- Honest doubt: SQL dialect translation could conceal incompatible semantics. Prove real
  SQLite CRUD, rollback, FK enforcement, restart and provider reconciliation before accepting.
- Decision: proceed sequentially; no next voice feature before foundation gate.

### BUG-001 scope and pre-execution doubt check
- Fix scheduler count contract; touch session_scheduler.py and test_session_media.py only.
- Graph queried again immediately before edit; code confirms sync returns integer synced.
- Approach: assign returned integer directly; test through real _tick with provider substitution.
- Alternative: change sync result into a list; rejected because API clients consume integer count.
- New file? No; existing scheduler tests are the right location.
- Edge cases: zero syncs and provider exceptions; retain previous count on failed tick.
- Doubt: a provider may return another shape; actual sync_sessions and its tests establish int.
- Decision: proceed. No credentials or external calls needed.

### BUG-002 scope and pre-execution doubt check
- CONFIRMED: memory/evidence/lint-before.json has 868 prettier errors only.
- Disproof: identical ESLint run with printWidth=100 returns files=0, errors=0, rules=[].
- Root cause: deleted .prettierrc supplied 100 columns; Prettier now defaults to 80.
- Scope: eslint.config.js only, current graph rechecked against lint script and original config.
- Approach: set printWidth=100 explicitly in existing ESLint formatting rule.
- Alternative: mass-format 63 UI/config/test files; rejected because no source defect exists.
- New file? No; existing ESLint config holds its formatting rule; do not restore user deletions.
- Doubt: could other rules be failing? Machine report shows only prettier; override passes all.
- Decision: proceed, no lint suppression and no test weakening.

### BUG-003 scope and doubt check
- Files: local_runner.stop_process, verify_foundation lifecycle and focused process test.
- Approach: stop the owned Windows process tree, wait and verify socket closure before restart.
- Alternative: stop only the venv parent; rejected by WinError 32 and a still-listening server.
- New file? No: central stop_process exists and verification can reuse it.
- Doubt: PID reuse or killing user services. Only use the live Popen PID created by this run;
  never kill by executable name, port, or a guessed PID. Reject verification on cleanup failure.
- Decision: proceed; no data-directory deletion to work around the lock.

## Foundation logging scope and doubt check
- Target: structured logging and request correlation required by master prompt P3.
- Graph: main/create_app and logging.json checked against launcher log-config argument.
- Files: new backend/logging_config.py, existing logging.json and main.py, foundation tests.
- New module reason: JSON config cannot implement formatter/contextvars; database and safety
  modules are unrelated and should not own logging infrastructure.
- Approach: validated generated/request ID, route-template logs, JSON records, bounded fields,
  common secret/numeric/email masking, exception class only.
- Alternative: serialize request bodies and exception repr; rejected because they can expose PII.
- Doubt: redaction cannot recognize arbitrary human names. Never log request bodies, transcript
  text or credentials; route templates exclude real path identifiers. Verify representative masks.

## P4.1 provider-health scope and pre-execution doubt check
- Prerequisite: P3 native SQL/HTTP/process tests pass; regression 282 passed.
- Scope: new backend/provider_health.py, additive /healthz and authenticated /readyz in main,
  settings for future providers, dedicated tests; old health/readiness/UI contracts unchanged.
- Graph: create_app, readiness, require_admin and provider settings queried; SQL/HTTP paths read.
- Approach: actual synthetic Deepgram TTS->STT, tiny configured LLM inference, LiveKit room-list
  probe, live DB check. Cache external probes for 60s; admin-only to prevent credit abuse.
- Alternative: presence-only readiness; rejected because it cannot show invalid keys/outages.
- New file: preflight explicitly promises no network; keep that read-only contract and place
  network probes in a separate module. No external probe is run on ordinary dashboard requests.
- Doubt: successful auth is not usable speech. Require valid WAV and retranscribed test phrase;
  never claim verified calls. Missing config is unavailable, never silently healthy or mocked.
- No next voice feature is marked complete until its own real gate passes.

## User steering — multiple model profiles (2026-10-18)
- User requests OpenAI, Claude, Gemini, NVIDIA and arbitrary custom AI profiles, with API key,
  base URL, display name, model ID, context window, thinking effort, maximum output and explicit
  OpenAI Chat Completions / Anthropic Messages / OpenAI Responses protocol.
- This extends P4.1 configuration before the local voice gate; original rebuild remains active.
- Scope: existing provider_settings atomic .env helper, new llm_profiles.py (profile validation,
  secret-safe storage + protocol request adapter), additive admin routes, existing Settings page
  containing a focused model-profile card, src/lib/api helpers, protocol/storage/browser tests.
- Graph rechecked agent/settings/soul/config/API callers. Keep persona and telephony independent.
- New files reason: telephony provider_settings should not become a mixed telephony/model
  monolith; separate LLM profile module and UI card fit their own responsibilities.
- Approach: named profiles stored as SecretStr JSON in private .env using existing atomic lock;
  public API returns metadata and key_present only. Blank key on edit retains the saved key.
- Alternative: plaintext keys in DB/localStorage; rejected. Existing .env is the credential store.
- Chosen protocol drives real endpoint/body/auth/response parsing. Do not infer protocol from
  provider label; custom servers may implement any of the three.
- Context limit is operator-declared, not vendor-verified; conservative text-budget guard.
- Doubt: thinking knobs differ between providers/models. Omit when default; map by protocol;
  reject unsupported combinations rather than silently ignore settings. Live vendor compatibility
  stays unverified without its own configured key/model and real inference.
- Validation: local HTTP fake vendors assert exact auth/body for all three protocols, API CRUD
  persists/reloads without key exposure, real browser save/edit/activate/probe and screenshots.

### BUG-005 pre-execution doubt check
- First dev route can be requested while Nitro SSR is unavailable because Playwright probes
  robots.txt only. Static readiness cannot prove SSR readiness.
- Scope: playwright.config.ts readiness URL only; no dependency upgrade without evidence.
- Approach: poll root SSR response before testing; preserve page-error/network assertions.
- Alternative: arbitrary sleep or ignoring 503s; rejected because those hide startup failures.
- New file: no. Doubt: dependency optimization may restart SSR; rerun dev after production control.

### BUG-005 re-scope after failed readiness-only attempt
- Attempt 1: polling SSR instead of static correctly detects failure but does not cure it;
  Nitro's dev worker never obtains its entry. Production SSR passes all six smoke pages after
  the independent fixture repair. Do not call the dev app healthy on a static 200.
- Code proof: installed TanStack dev-server plugin has native RunnableDevEnvironment SSR;
  Nitro replaces that with a worker whose entry remains unavailable on this Windows runtime.
- Approach: use TanStack's own dev SSR middleware; keep Nitro for production builds only.
- Alternative: upgrade an entire dependency chain or patch vendor node_modules; rejected
  before a configuration-only supported path is tested.
- Files: vite.config.ts and existing Playwright SSR readiness check. No UI/runtime APIs changed.
- New file: no. Doubt: native SSR may expose a separate dependency error; exact browser smoke
  remains the gate. Restore only this session's config change if it does not resolve the cause.

## P4.2 local voice implementation scope and doubt check
- P4.1 actual Deepgram TTS/STT roundtrip healthy; LLM/LiveKit missing account configuration is
  explicitly unverified. User steering adds local profile protocol emulators for software tests.
- Scope: shared selected-profile completion, new backend/voice/local.py Pipecat worker, optional
  requirements-voice lock and tests. Keep UI styling, PSTN, recording, Calendar and SIP untouched.
- Chosen approach: Pipecat 1.12 worker with browser WebRTC, Silero VAD, Deepgram STT/Aura TTS,
  universal context aggregators and one custom frame processor using the tested model adapter.
  This reaches all three selected protocols without duplicating their auth/request logic.
- Alternative: one SDK per provider; rejected because it would split saved-profile behavior
  and still fail custom endpoints with a different protocol.
- New file reason: conversation.py is a pure prompt/config helper; optional media imports must
  not make ordinary dashboard startup require large native audio dependencies.
- Safety: use existing classification/quality gates before speech, no provider bodies/transcript
  logs; local loopback only with Host/Origin checks. No public phone endpoint is created.
- Doubt: a constructed pipeline is not a proven audio conversation. Test frame flow separately,
  then actual synthetic audio/browser transport; keep real cloud LLM/PSTN UNVERIFIED until used.

## BUG-008 medication output gate
- Scope graph reconfirmed check_response_quality -> _VIOLATION_PATTERNS, voice caller, existing safety tests.
- Approach: reject dosage instructions with numeric medical units in the existing treatment rule, including decimals and plural units.
- Alternative: reject every occurrence of take/use; rejected because administrative speech uses those verbs.
- New file: no; extend safety.py and its existing parameterized regression table.
- Doubt: lexical rules are limited and cannot certify all clinical outputs; add both harmful variants and harmless numeric administrative text.

### P4.2 audio evidence harness
- Existing provider_health probes REST services separately; they cannot verify Pipecat frame flow.
- Add backend/verify_voice.py as a runnable opt-in synthetic-only pipeline check: real Deepgram audio, explicit loopback model emulator, bounded lifetime, playable response artifact and measured first audio.
- No user microphone, calls, customer data, or real cloud model inference. Preserve root .env bytes.
- Alternative just mocking audio services would not establish the audio gate; rejected.
- Graph nodes voice/config/LLM/safety rechecked. Keep browser transport and PSTN explicitly unverified.

## BUG-009 voice logging
- Rechecked runner and TTS log path; app stdlib formatter cannot intercept Loguru.
- Approach: Loguru global record patcher strips messages/exceptions/extras, preserving source location and severity even when runner replaces sinks.
- Alternative: remove sink once; rejected because runner immediately recreates DEBUG sink.
- New file: no, optional local module owns its startup policy. Test sink reset and exception masking.
- Doubt: this limits diagnostics; exact location still identifies failing vendor stage without transcript/secret content.

## BUG-011 truthful local fallback
- Refreshed graph local.safe_reply -> check_response_quality.
- Reject clinical output with a local truthful message; shared safety fallback remains unchanged for legacy callers.
- Alternative adding unverified transfer tools is outside this gate. No new file.
- Doubt: ensure both rejection and explicit human request avoid false completion or connection promises.

## BUG-012 profile-aware CLI presence
- runtime_configuration only understands legacy LLM_PROVIDER; graph preflight/config/model callers checked.
- Approach: validate selected profile with existing ModelProfile type; emit setting names only, never JSON or keys.
- Alternative migrate legacy variables implicitly; rejected because it loses multi-profile protocol semantics.
- No new file. Doubt: malformed/missing selection must fail closed and still allow legacy mode when no profile selected.

## User-authorized live provider verification (2026-10-18)
- User supplied temporary Gemini/Groq/NVIDIA/Deepgram keys and explicitly authorized testing.
- Private test credentials stored only in ignored .runtime/provider-live.env; root env unchanged.
- Real requested-model probes: Gemini/Groq inference pass, NVIDIA catalog200/inference403.
- Scope: use existing profile adapter and audio verifier.verify with real saved profiles, plus temporary browser script if feasible. No need to edit production protocol code based on 403.
- Approach: Groq primary + Gemini fallback in isolated env; synthetic English speech through real STT/model/TTS; record model-call success counts and audio artifact.
- Alternative: mark text inference as voice success; rejected because audio may silently use error speech.
- No new production file required: existing verifier accepts registry/audio/output; private harness extends it with success counters.
- Doubt: voice catches inference errors into speech, so assert at least one completed model request and a real user-context message.

### Browser audio evidence refinement
- Connection, greeting audio and disconnect passed (53849 received bytes). Screenshot shows only greeting, so it is transport proof, not browser model-response proof.
- Synthetic microphone clip was consumed during device initialization before agent ready.
- Add12s silent prefix and wait for visible synthetic transcription before response screenshot. No production change or real microphone use.

## Requested phone/LiveKit/persona integration (2026-10-18)
- User explicitly requests LiveKit/PSTN now, integrated startup, /phone without a number, and unified AI Persona. This reorders the older master gates by direct user instruction.
- Static reality: main.py delegates only API/dashboard; local_runner linecommands has no voice worker. /phone route absent. Persona already has fields/knowledge/memory but no document upload or single-prompt mode. Existing live tests remain evidence; no API-error fix assumed.
- Scope: main/local_runner/config, voice/local + native LiveKit bootstrap and SIP routes/poller, backend main lifespan, soul_store/business API + additive migration, frontend agent/phone/sidebar/api, tests, locks, docs.
- Approach: reuse tested Pipecat runner for browser; /phone opens that client with no PSTN number. Main starts API/dashboard/voice plus pinned native LiveKit when no cloud credentials; hosted LiveKit uses supplied settings. Existing PostgreSQL/data preserved.
- SIP: official SDK trunk provisioning, dispatch prefix and bounded room worker, validated consented outbound targets; no real number/carrier means actual PSTN verification unavailable.
- Persona: retain structured legacy configuration, add explicit single-prompt mode with editable general rules; company notes/documents stored in existing knowledge and scoped memory. Retrieve bounded reference snippets per turn; caller-specific memory must not leak across callers.
- Alternative bespoke media stack rejected: installed prebuilt client/runner already verified. Alternative replacing all stored persona data rejected: preserve user records and offer explicit mode.
- New files justified: SIP service has different lifecycle/trust boundary from RingCentral archive; file extraction belongs in focused documents helper; frozen SQLite migration must remain immutable. Existing agent route reused for UI.
- Doubt: prebuilt client initializes asynchronously, LiveKit callbacks differ, copied clinic defaults may block generic business facts, PDF parsing may exceed resource budget. Verify actual browser, real SDK protocol shapes, upload failures and fresh/reopened DB.

### Company context refinement
- Re-scope build_system_prompt retrieval and local ConfiguredModelProcessor history, existing persona tests and private live fixture.
- Use bounded recent-user query, ignore common stop words and deduplicate snippets. Preserve saved data; exclude exact bundled stock knowledge only when single-prompt company differs from stock.
- Alternative delete stock DB records rejected; alternative unbounded full-doc context breaks declared limits. New helper inside soul_store, not a new retrieval service.

Integrated scope closed with319 backend checks,7 browser checks and exact company+memory answers on both transports. Shutdown/secret scan verified. External PSTN proof remains dependent on carrier credentials and owned number; full original master parity is not claimed. README supersedes historical startup details.

## UI-017 scoped credential help
Graph setup.tsx -> api field definitions and existing ui/tooltip. Add four RingCentral explanations in existing setup route, render Info button next to label with existing Radix tooltip. Translucent blurred panel, hover/focus and touch toggle; no backend/credential persistence changes. Existing tooltip module reused, no new production file/dependency. Alternative native title rejected because it cannot provide styled multiline help. Verify actual four hover/focus interactions, mobile bounds, untouched password masking and labels. Official RingCentral app/JWT docs checked for source steps.

## FEATURE-018 consented port recovery
Graph local_runner require_free_port -> main and start_database, launcher tests/scripts/README reviewed. Add Windows port-owner discovery plus native Yes/No dialog defaultNo, hold native process handles across consent to prevent PID reuse, revalidate current owners, terminate only confirmed owner handles and rebind before startup. No auto-yes CLI. No/cancel/discovery errors fail closed. Main requests consent; PG free-port calls retain no-kill default. New backend/port_conflicts.py justified: native Windows process handles/dialog/discovery trust boundary separate from supervisor/database; alternative taskkill/PID-only rejected for identity race and tree collateral. Existing tests file will cover consent/race/UDP; manual dedicated synthetic listeners only, never kill user port8000.

## GRAPH-019 scope
Only graphify-out outputs, private orchestration and evidence/progress records. Full scan339 files incl167code99docs2PDF69images2audio, ignored.env/runtime/data. AST structural pass; host-agent semantic chunks, no network data transfer. Use stock library NetworkX fallback via optional-module unavailability for this process to avoid known native crash, without modifying installed library/project source. Read graph health; label communities, export HTML, benchmark, verify output references. Cache/manifests stamp only represented semantic files. No application code changes.

## BUG-020 and requested recording scope
Evidence WinError4551 executing local LiveKit; respect OS policy. Catch only known application-control launch failures and start allowed SmallWebRTC without local LiveKit; explicit unavailable message, no trust-policy changes/renaming/bypass. Other errors still fail. Add safe error class/code diagnostics. Private RC JSON appcredentials saved, JWT missing; no fake login or live-carrier claim. Record browser/LiveKit Pipecat sessions through bounded SDK audio buffer + heard transcript processor into existing private session archive; extend existing media handling for real WAV MIME/range support. User expressly requested recording, add automatic spoken disclosure before questions; preserve no-recording switch. No external transcript API needed beyond existing STT. Existing session file module owns persistence; new voice recording helper justified to isolate Pipecat callbacks from general store, no new dependency. Tests real frames, WAV decoding and authenticated playback; demo synthetic mic/live services if allowed.

BUG-021: local model may offer I can transfer despite no tool. Use small explicit offer guard and runtime capability statement, not a new generic safety framework. Alternative changing saved persona rejected (user customization must remain intact); global clinical checker change outside this local transport scope.

## BUG-022 scope (2026-10-21)
Graph AccessToken/acquire_token/refresh_token links shared client and client tests; source grep confirms only TOKEN_PATH and one expected URL contain incorrect path. Change shared constant and assert official endpoint for both grant types. Preserve account/resource URLs, credentials, startup and phone routing. Graph source delta pending and CLI older than skill; traversal used only as map, code + live404 and official docs are proof. Alternative changing base URL rejected because resource endpoints need versioned paths. No new product file needed. Doubt: valid endpoint may expose separate JWT/account errors; verify actual response rather than mocks.

BUG-022 expanded within same auth scope: _token_from + access_token expiry branch and existing client tests. Accept omitted/empty refresh; reject wrong non-string refresh types. Re-acquire with JWT when no refresh credential, preserve legacy refresh flow. Alternative fabricated refresh token rejected. No new files beyond verification evidence. Independently check real token response field presence without printing values.

2026-10-21 localhost LiveKit request: graph local_runner/livekit_service/transport plus real runtime status prove native local room server already implemented and healthy. Reuse existing private browser harness with LiveKit selected; no production source change/new service needed for browser audio. Alternative duplicate local server rejected because it would conflict with existing7880 and not supply SIP bridge. No new harness file: transform existing test in memory. SIP bridge cannot be marked implemented/running without its dependencies, public media reachability and carrier credentials; do not silently turn off require_sip protection.

BUG-023 scope: existing local.safe_reply and test_local_voice.py only, graph safe_reply/classify_turn confirms low-confidence unclassified identity query triggers legacy clinical handoff. Allow narrowly fullmatched agent name/company identity questions in structured mode only when classification is unclassified, routine/no clinical escalation and no classifier error. Preserve emergency/human request/uncertain clinical/failure paths and response quality gate. Alternative global classifier change rejected because this specific local persona issue does not justify changing shared clinical contract. No new source file. Doubt: mixed or hostile requests must not use identity exception; fullmatch and targeted regression verify. User confirms localhost with internet APIs is intended; no public hosting work.

Direct RingCentral alternative investigation: live token grants VoipCalling/WebSocket and WSS sip-provision succeeds for existing account. Headless SIP OtherPhone absent, so use official WebPhone SDK only in private prototype before source integration. Reuse existing Pipecat browser transport and local archive; prototype audio routing entirely in installed Chrome with in-memory SIP credentials. Alternative another carrier/trunk rejected as unnecessary if existing WebRTC route works. No paid provisioning, policy bypass or credential output. New private helper files justified as verification orchestration; do not change public/API contracts until media proof.

FEATURE-024 manual Call page: user explicitly requests operator mic-to-PSTN without AI. Reality: existing AppShell only Calls(history)/Phone test(AI), no dialer. Graph AppShell/api/provider/client reviewed; registered RingCentral SDK prototype already proved provider access. Scope new src/routes/call.tsx, existing AppShell/api, new small backend/ringcentral_phone.py mounted main.py, auth/provision/capability tests, official WebPhone2.6.0 package/lock and generated route tree, README/evidence. Reuse header working number, admin request helper and RingCentralClient. Keep existing history/AI/recording untouched. New route justified separate operator lifecycle; new backend module isolates short-lived SIP credentials from general settings/history. Alternative tel link rejected: cannot put browser microphone into RingCentral call. SIP.js already installed but RingCentral challenge/registration specifics are owned by official SDK; free dependency justified instead of custom SIP stack. APIs localhost+admin only, no-store provisioning, no client secret/JWT sent to browser, SIP password only authorized in-memory SDK session. No AI/Deepgram/voice-worker call from this flow. No inbound auto-answer. Explicit user dial only, cancellation/hangup/mute/cleanup; fail closed on unknown eligibility, provider restrictions shown without promising all destinations.

FEATURE-025 number pad/country formatting: scope existing manual Call route plus small src/lib/phone-number.ts for shared pure input normalization/format/validation and tests. New helper justified as testable phone parsing; reuse libphonenumber-js metadata (no hand-maintained country list). Existing SDK/API/auth/AI untouched. Country auto-detect immediately on known calling code; +1 shared numbering zone defaultsUS until national digits identify another country when unrestricted. Current international-disabled+1 account locks selector and prefix; reject pasted foreign international numbers instead of silently changing destination. Canonical E.164 stays separate from display. Both keyboard/pad feed same logic, selection-aware delete and bounded US10digits. Alternative storing punctuation and regex-only validation rejected as malformed SDK target risk. Verify actual keyboard/paste/pad/country switches, +1 lock and mobile, no carrier calls.
