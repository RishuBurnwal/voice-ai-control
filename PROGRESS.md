# Verification log

## 2026-11-25 — Telephony moved from RingCentral to VoIP.ms

RingCentral could not be made to work for this product: both numbers on the account are
answered by people, so every call the AI "took" was really a person taking it, and the
WebPhone bridge only put the AI in the same room as a handset. The number has to belong to
the agent for any of this to be true, so the provider changed.

### What changed

- Removed `backend/telephony/ringcentral_client.py`, `backend/ringcentral_phone.py`,
  `backend/ringcentral_sessions.py`, `backend/verify_ringcentral.py` and their tests.
- Added `backend/telephony/voipms_client.py` (balance, DIDs, subaccounts, registration, CDR),
  `backend/voipms_phone.py` (loopback + admin-token hand-out of the SIP subaccount),
  `backend/voipms_sessions.py` (CDR row to session folder) and `backend/verify_voipms.py`
  (read-only account probe).
- `session_sync`, the provider catalogue, preflight remediation and the readiness echo now
  name VoIP.ms; config fields are `VOIPMS_*`; `.env.example` and the working `.env` were
  updated (the running `.env` had its provider switched and empty VoIP.ms keys added).
- Browser: `src/lib/voipms-softphone.ts` registers the subaccount with SIP.js over WSS.
  `call.tsx` keeps the send/receive-track routing, live Deepgram and recording unchanged;
  only the session layer changed, so the AI still hears the far party and still replaces
  the microphone.
- `package.json` dropped `ringcentral-web-phone`; `sip.js` was already a dependency.

### Verification on this machine

- Backend: `311 passed, 3 warnings` (`pytest backend/tests`). Twelve are new VoIP.ms tests
  covering API rejections, CDR mapping, session writing and the SIP hand-out.
- Frontend: `npx tsc --noEmit` exits 0; `npm run build` built in 1.45s.
- Stack: `python main.py` starts API/dashboard/voice; `/health` →
  `{"status":"ok","database":"connected"}`; dashboard :3000 → 200.
- `/api/providers` → `voipms`; `/api/readiness` reports provider voipms and lists the five
  absent `VOIPMS_*` settings; `/api/manual-phone/status` → 409 `Set VOIPMS_DID to the number
  the agent answers on`.

### Not verified

No VoIP.ms credentials exist in this checkout, so nothing about the carrier path is claimed:
no SIP registration, no placed or received call, no CDR sync, no live Deepgram transcript.
The next gate is the same one the readiness report names.

## 2026-10-17 â€” RingCentral is the only provider, and this app no longer talks to callers

The brief was to remove every other provider's traces. Reading the code first changed what
that meant: the other providers were not the only thing left over. The hosted assistant, the
live-call controls, the browser softphone and outbound dialling were all still mounted, and
all of them existed to drive a conversation this deployment does not have.

### What was removed

- **The hosted voice agent.** `backend/vapi_agent.py`, `backend/vapi_sessions.py`,
  `backend/vapi_webhook.py`, `backend/outbound_calls.py`, `backend/live_calls.py`,
  `backend/call_safety.py` and their tests. The soul had no destination left, so
  `POST /api/soul/push` and the push timestamps went with them; `backend/schema.py` now
  drops `vapi_assistant_id` and `last_pushed_at` on upgrade rather than carrying columns
  nothing writes.
- **The live-call surface.** `GET /api/calls/live`, `POST /api/calls/{id}/control`,
  `POST /api/calls/{id}/hangup`, the `WS /api/calls/{id}/listen` socket, and the
  `GET /api/softphone/config` credentials route. RingCentral writes its call-log record
  when a call **ends**, so there is no in-progress state here to report or command.
- **The one remaining carrier.** `backend/telephony/twilio_provider.py` (the signed inbound
  TwiML plus mu-law echo WebSocket) and its tests, along with `TWILIO_*`,
  `TWILIO_AUDIO_TEST_MODE`, `AUDIO_TEST_DURATION_SECONDS` and `MAX_AUDIO_TEST_CONNECTIONS`.
  It was an audio-loopback test for a streaming path that is not implemented.
- **The frontend that offered them.** `src/components/LiveCalls.tsx`, `src/lib/liveAudio.ts`,
  `src/lib/softphone.ts`, the in-call card in the shell, the outbound dial form on Calls,
  the push button on the soul page, and the Voice/Model field group â€” which configured the
  hosted assistant and had no effect once it was gone.
- **`PUBLIC_BASE_URL` and its validator.** Both webhook routes are gone, so the setting had
  no reader left. It was required by nothing and documented as required by nothing else.

### Two things that would have broken quietly

- **`requests` was a RingCentral dependency in disguise.** `backend/telephony/ringcentral_client.py`
  imports it directly, but it only ever arrived transitively, through `twilio`. Removing
  `twilio` from `backend/requirements.in` without adding it would have produced a lock file
  that installs cleanly and then fails at the first RingCentral call. It is now declared
  directly, with a comment saying why.
- **A browser test depended on a server that did not exist.** `playwright.config.ts` starts
  `tests/provider_server.py`, which was missing â€” so the whole suite aborted before running
  a single test. It is now a real FastAPI app serving the provider routes against a
  throwaway `.env`, which is what the credential test needs to prove the bearer check and
  the secret masking are real rather than mocked.

### Verification

- `pytest backend/tests -q`: **275 passed**. The count is lower than the previous entry's
  because the suites for the removed modules are gone with them; the tests that assert the
  removals are new.
- The route-absence test asserts against the application's own route table rather than by
  calling each path. After the removal `/api/calls/live` is just an unknown call id, so a
  request to it would prove nothing about whether a live-calls endpoint still exists.
- `npm run typecheck` and `npm run lint` are clean.
- The readiness report now states the missing thing rather than omitting it: a fifth check,
  "AI voice agent (this app does not run the conversation)", is always `false`. Its tests
  assert that it is present and false on an empty config, a complete config, and an unknown
  provider â€” a report that simply does not mention the conversation reads as though
  everything is in place.

### What this does not establish

- **The browser suites were not run.** The Playwright browser binaries are not installed on
  this machine and installing them fails with `ENOSPC`. The visual, accessibility and
  end-to-end suites are unrun, not passing.
- No call was placed, and the RingCentral path was not exercised against a real account.
  `python main.py --smoke-test` starts real services, so it was deliberately not run.
- **`backend/safety.py` now has no caller.** It was always enforced through the removed
  webhook, and nothing replaced that. It is implemented, tested by `verify_safety`, and
  wired to nothing; the README says so in its own section rather than leaving it implied.

## 2026-09-16 (later still) â€” The dashboard picks up the admin token itself

The operator had to copy `ADMIN_API_TOKEN` out of `.env` and paste it into Settings in every
new tab, and every page nagged about it until they did. The token now loads for them.

### What was added

The token could not be baked into the dashboard bundle: it is per backend URL, and the URL
is chosen at runtime in Settings. So the only thing that can hand it over is the API the
browser is pointed at.

- `GET /api/admin/token` serves `ADMIN_API_TOKEN` and refuses anyone not calling from this
  machine (`403`). The check is the connection's own peer address through
  `ipaddress.is_loopback`, and it fails closed: no peer address, an unparseable one, or a
  private-but-not-loopback address such as `10.0.0.5` is a refusal. `503` when `.env` has no
  token.
- The endpoint carries no token requirement of its own, and cannot: it is the thing that
  hands the token out. The loopback check stands in for one.
- `src/lib/api.ts` gained `ensureAdminToken()`, resolved once per tab and awaited by the
  shared `request()` helper, so the first request on any page waits for the token and every
  later request resolves immediately. It resets when the API base URL or demo mode changes,
  because the token is stored per backend URL.
- The origin of the stored token is remembered (`ivr_admin_origin`) so Settings can still say
  "loaded from .env" after a reload instead of the vaguer "loaded for this tab".

### Why loopback, and not simply serving it to anyone

Arming the safety webhook needs `PUBLIC_BASE_URL`, which means the API is reachable from the
internet on any deployment that has one. An endpoint that handed the admin token to whoever
asked would, there, hand a stranger the ability to place calls and rewrite the live agent's
prompt. Anything that can reach this endpoint over loopback can already read `.env`, so
nothing is exposed locally by serving it there.

The cost is real and worth stating: **opening the dashboard from another machine still asks
for the token once.** That is the security boundary doing its job, not a defect.

### The nagging is gone

`TokenNotice` used to say "every page below stays empty until you add the admin token" on
every page, whatever the reason. It now renders nothing unless there is something the
operator can act on.

| What the API answered | What the page says |
| --- | --- |
| Served the token | nothing |
| `503`, no token in `.env` | "ADMIN_API_TOKEN is not set in .env, so every page below stays empty. Add a value to .env and restart the app." |
| `403`, not this machine | "This browser is not on the machine running the API, so the token was not loaded automatically.", with a link to Settings |

Settings now describes the field as an override rather than a required step, and reports
where the current token came from.

### Verified in a real browser, not only in tests

- A brand-new tab on `/calls` loaded eight calls with no paste and no banner, and
  `GET /api/admin/token` returned a value byte-identical to `.env`'s.
- The `503` branch was exercised by running a real tokenless API on port 8000 - a separate
  `.env` carrying `DATABASE_URL` only - against the built dashboard. The banner appeared
  exactly as written above.
- The `403` branch was exercised with a stub answering `403` on port 8000. The other banner
  appeared.
- The stack was then restored and re-verified: `/health` ok, dashboard `200`, token endpoint
  `source=env`, eight calls listed, and `ADMIN_API_TOKEN` in `.env` still 43 characters and
  unchanged.

365 backend tests pass, fourteen of them new.

## 2026-09-16 (later) â€” US-only pass, call-status reconciliation, and what is verified live

### US-only, with nothing left behind

The deployment is US-only, so every India-specific item is gone, not just the number
gates. A scan over `.py`, `.ts`, `.tsx`, `.md`, `.json`, `.toml`, `.env` and the docs for
`India`, `Indian`, `INR`, `â‚¹`, `rupee`, `lakh`, `crore`, `Aadhaar`, `Kolkata`,
`Asia/Kolkata`, `+91`, `en-IN` and `IST` now returns **zero hits**.

- `en-IN` â†’ `en-US` in 8 files: the shipped persona, the `agents.language` column default,
  the prompt compiler's fallback, the demo fixtures, the dashboard's language hint, and
  three test fixtures.
- `BUSINESS_TIMEZONE` was `Asia/Kolkata` in `.env` while `.env.example` said
  `America/New_York`. Both now say `America/New_York`. No code reads this variable, so it is
  documentation rather than behaviour.
- The stored soul still said `en-IN`, which put `- Language: en-IN` into the live
  assistant's prompt. `PUT /api/soul {"language": "en-US"}` followed by
  `POST /api/soul/push` corrected the live assistant. Re-read afterwards: the prompt is
  23471 characters and identical to the compiled soul, and the live greeting, model
  (`openai`/`gpt-4.1-mini`), voice (`vapi`/`Elliot`), transcriber (`deepgram`) and
  `recordingEnabled: true` are all unchanged.
- `project-audit/` and `PROGRESS.md` named an "India-capable Twilio number" as a
  requirement in five places. Those now say a US Twilio number, because a requirement that
  is no longer true is worse than no requirement.

### A call stored while it was live stayed live for ever

`GET /api/calls` showed a call at `status: in-progress` two days after it ended, with
`outcome: completed` â€” the row contradicting itself. The cause was
`backend/call_store.record_provider_call`: it returned early when the call was already
stored, so the provider's later report â€” the only place the ended time, the duration, the
termination reason and the transcript ever appear â€” was discarded. The session sync
mirrored calls in, but only once.

- `record_provider_call` now reconciles an existing row through `_reconcile_call` instead
  of ignoring it, and still returns `None` so the mirror stays idempotent.
- Every field is written defensively: `COALESCE` and a `prefer` helper mean a later report
  that omits a value never blanks one already known, and the transcript is only inserted
  when none is stored. Three syncs in a row leave the row unchanged.
- A call that is still up no longer gets `outcome: completed`. `outcome_for("")` returns
  `completed`, which is what produced the contradiction; a non-terminal status now stores
  an empty outcome, matching the column default.

Verified against the live database, not only the fake pool. The stuck call
`f1a667ec-c596-400b-93df-28937f0952e2` moved from `in-progress` / no termination reason /
no ended time / 0 transcript turns to `ended` / `customer-ended-call` /
`2026-09-14T22:31:21+05:30` / 11 turns, and a forced `POST /api/sessions/sync` afterwards
changed nothing further.

Three tests were added in `backend/tests/test_vapi_sessions.py`, and the fake pool grew the
`UPDATE calls`, four-column `SELECT` and `SELECT 1 FROM transcript_turns` paths the new code
needs. 351 tests pass.

### The end-to-end check was wrong about transcripts

`verify_e2e` asserted that the newest logged call carries a transcript. A call that never
connected has no transcript, and that is correct â€” three blocked outbound attempts are
exactly that. The check now counts how many logged calls carry a transcript and reads one
of those back through the detail endpoint, so it tests the archive instead of asserting that
every call connected. `verify_e2e` went from 28/29 to **30/30**.

### The `vapi-llm-failed` calls were a stale assistant, not a defect

Two inbound calls on 2026-09-14 died with
`call.in-progress.error-providerfault-vapi-llm-failed`. Their stored payloads explain it:
the transcript begins with a `bot` turn and carries **no** system message, and the greeting
is "Hi. Name is Avatar. I am a calling agent made by Rishi Bernwal" â€” not this project's
greeting. The live assistant at that moment was not the one this dashboard builds. A later
call the same day, with the soul properly pushed, opened with the full system prompt and the
project's greeting and completed normally.

`backend/vapi_agent.py` already documents and guards that failure mode: a model object with
a provider and no model name connects, fails the first LLM request and ends the call within
seconds, which is why `PROVIDER_DEFAULT_MODELS` exists. No code change was needed.

### Armed what could be armed

`VAPI_WEBHOOK_SECRET` was absent from `.env`, so the safety webhook route would have refused
every request even once a public URL existed. A 43-character secret was generated and
written to `.env`. `python main.py --check` now reports a single gap for live-call safety
enforcement â€” `PUBLIC_BASE_URL` â€” where it previously reported two.

### What was run, and what passed

| Check | Result |
| --- | --- |
| `pytest backend/tests -q` | 351 passed |
| `python -m backend.verify_safety` | PASS, exit 0 |
| `python -m backend.verify_e2e` | **30/30**, exit 0 |
| `python main.py --check` | exit 0; live-call safety short of `PUBLIC_BASE_URL` only |
| `npm run lint`, `npm run typecheck`, `npm run build` | exit 0 |
| Stale call reconciled in Postgres | confirmed |
| Live assistant matches the saved soul | confirmed, 23471 characters identical |
| India-specific references remaining | 0 |
| `npx playwright test tests/visual` | **could not run** â€” see below |

### Still not verified

- No call has been carried to completion from this build. Outbound is refused by Vapi's
  daily limit on numbers it sells, and the three attempts are archived with
  `call.start.error-vapi-number-outbound-daily-limit`.
- The in-call controls have not been exercised on a live call.
- The safety webhook has never received a real event, because `PUBLIC_BASE_URL` is empty, so
  the assistant keeps `server: null`.
- The browser suites (`npx playwright test`: visual, accessibility and end-to-end) cannot run
  on this machine at all. The browsers are installed â€” `chrome-headless-shell.exe` is 211 MB
  and present â€” but Windows Application Control blocks them from launching: invoking the
  binary directly fails with "An Application Control policy has blocked this file", and
  Playwright reports `browserType.launch: spawn UNKNOWN` for all 54 visual tests before any
  page loads. This is a host policy, not a project defect and not a consequence of any
  change here, but it does mean those suites are **unrun rather than passing**, and the
  three snapshot files that the US-only scan matched are binary false positives that were
  not regenerated.

## 2026-09-16 â€” Phase 2: outbound placement and live-call safety enforcement

Phase 2 of `project-audit/06-action-plan.md` is a feature blocker with one gate: one real
inbound and one real outbound call. That gate cannot be reached from here, because it needs
a verified US phone number and a public HTTPS endpoint. Everything in Phase 2 that is
code was completed, and nothing claims the live call was verified.

**Outbound placement (item 7).** `POST /api/calls` was a 503 stub that refused to dial. It
now places one call through Vapi behind `ADMIN_API_TOKEN`:

- `backend/outbound_calls.py` â€” `validate_destination` normalises to E.164, `place_call`
  posts to `api.vapi.ai/call`, `summarize_outbound` reports the call.
- Placement goes through Vapi, not the Twilio REST API. Vapi owns the voice stack and the
  numbers in this deployment (`backend/vapi_agent.attach_number` binds a provider number to
  an assistant), and `backend/telephony/twilio_provider.py` is a signed inbound audio test
  that makes no AI or paid REST calls. There is no streaming STT/LLM pipeline in this
  repository to place a call into.
- The number id and assistant id come from `.env`, never from the request body, so the
  endpoint cannot be used to dial from an arbitrary number.
- A 200 requires a call id back from the provider. A response without one is a 502 saying
  no call is confirmed, because telling an operator a call is running when nothing dialled
  is worse than the error.
- `POST /api/calls/{call_id}/hangup` now sends `end` through `live_calls.send_control`, and
  deliberately does no database lookup: a call placed seconds ago is live in Vapi but not
  yet synced to Postgres.

**Safety enforcement (Phase 1 â†’ the live path).** The Phase 1 controls were implemented and
tested but nothing invoked them. They are now reachable from a live call:

- `backend/call_safety.py` â€” `CallSafetySupervisor` takes the classifier's verdict and acts.
  An `emergency` turn speaks the emergency script and ends the call; a required handoff
  transfers to the softphone or clinic number, or gives the approved non-answer when no
  target is configured. Every command fails safe: a failed `end` transfers instead, and a
  failed action is recorded rather than raised, because a safety control that throws takes
  the call handler down with it.
- `backend/vapi_webhook.py` â€” `POST /webhooks/vapi/events`, the route Vapi posts each turn
  to. Vapi cannot send an `Authorization` header, so it is authenticated by a shared secret
  compared in constant time; an unset secret disables the route rather than opening it. One
  supervisor is kept per live call, bounded at 200 and evicted least-recently-used.
- `backend/vapi_agent.assistant_payload` attaches `server.url`/`server.secret` to the
  assistant and `POST /api/soul/push` supplies them, so the assistant actually posts its
  turns once `PUBLIC_BASE_URL` and `VAPI_WEBHOOK_SECRET` are set.

**Readiness (item 8).** `/api/readiness` now carries a `remediation` list and a "Live-call
safety enforcement" check that fails when the webhook is not configured. A configured voice
agent is not a supervised one, and readiness should not blur the two. `python main.py
--check` prints the same hints.

Verification, all on the current tree:

- `python -m pytest backend/tests -q` using `.venv`: **348 passed**, 2 dependency
  deprecation warnings. 283 before this change.
- `python -m backend.verify_safety`: **exit 0**.
- `python main.py --check`: **exit 0**, and it reports the live-call safety webhook as
  missing on this machine, which is correct there.
- `npm run lint`, `npm run typecheck` (`tsc --noEmit`) and `npm run build`: **exit 0** each.
  No frontend file was changed for Phase 2; this was the Phase 0 gate being closed.
- The webhook route was confirmed against the real app factory, not only the router: no
  header â†’ 401, wrong secret â†’ 401, correct secret â†’ 200 with a classification, secret
  unset â†’ 503.

Honest limits:

- **No real call has been placed, inbound or outbound.** The Phase 2 gate is still open.
- **The safety layer is inert until the webhook is configured.** Without `PUBLIC_BASE_URL`
  and `VAPI_WEBHOOK_SECRET` the assistant posts nothing and every enforcement path is dead
  code at runtime. That is exactly why readiness reports it rather than assuming it holds.
- **The quality gate cannot rewrite speech.** Vapi cannot replace an utterance already in
  progress, so a violating reply is recorded and the safe replacement returned; the caller
  may still have heard the original. `Docs/receptionist-safety-prompts.md` says this plainly
  instead of calling it enforced.
- **No Python linter is configured** in this repository (only eslint for the frontend), so
  the new modules were checked by tests and imports, not by a linter.
- Not run, and not claimed: `--smoke-test`, `GET /health` against a running server, SIP
  registration, or any provider round-trip.

## 2026-09-16 â€” Phase 1: software-layer safety controls

Working from `project-audit/06-action-plan.md`, Phase 0 first. The audit's W10 claim that
`.venv` is broken does **not** reproduce: `.venv` (Python 3.12.10) and
`.runtime/audit-python` (3.14.0) both import fastapi 0.141.1, psycopg 3.3.5, pydantic
2.13.5 and pytest 9.1.1. The venv was left alone; no database or `.env` was touched.

Phase 1 adds the three controls that `Docs/receptionist-safety-prompts.md` specified but
no code enforced:

- `backend/safety.py` â€” `classify_turn`, `build_handoff_summary`, `check_response_quality`,
  all pure functions. No call is placed, no socket is opened, no database is touched.
- `backend/tests/test_safety.py` â€” 103 tests over the trigger, handoff, quality, and
  fail-closed paths.
- `backend/verify_safety.py` â€” readable dry run: `python -m backend.verify_safety`.

Verification:

- `python -m pytest backend/tests -q` using `.venv`: **283 passed**, 2 dependency
deprecation warnings, 2.61 seconds. The audit baseline was 170 on 2026-09-14; 180 before
this change, so the safety layer accounts for 103 of the 283.
- `python -m backend.verify_safety`: **exit 0**, every expectation held.
- `npm run lint` and `npm run typecheck` (`tsc --noEmit`): clean.

The harness found two real defects while being written, both fixed: dead-end phrasing
("no one can help you", "we have got nothing available") passed the quality gate although
persona rule 27 forbids it, and bare past-tense action claims ("I checked your chart and
sent it over") were not recognised as unconfirmed claims under rule 23.

Honest limits:

- **These controls are not wired into a live call.** Nothing in the call path invokes them
  yet, so a real call is still governed only by the persona text. Wiring is Phase 2.
- `backend/persona.py` was not modified, per the Phase 1 gate.
- Not run, and not claimed to work: `python main.py --check`, `--smoke-test`, `GET /health`,
  any live call or SIP registration. `--smoke-test` starts real
  services and can mutate the local database and the live Vapi assistant, so it is not a
  harmless check and was deliberately not run here.

## 2026-09-14 â€” Dashboard edit requests

- Reviewed the current Vapi, session archive, and agent configuration implementation before continuing.
- Reproduced browser CORS preflight failures for PUT and DELETE: two regression tests failed with HTTP 400.
- Added those methods to the existing configured-origin CORS policy. Both authorized-origin checks now pass; untrusted origins remain rejected.
- Verification: `python -m pytest backend/tests -q` using `.venv`: **170 passed**, 2 dependency deprecation warnings, 2.84 seconds.
- Live phone calls, full browser-suite convergence, and production parity are not established by these backend tests.

This entry records the current follow-up; previously removed logs have not been reconstructed.
## 2026-10-18 â€” Rebuild kickoff, P0/P1

Read Docs/voice-agent-master-prompt.md and the bootstrap attachment as requirements/context;
read project memory and mapped database/API/launcher dependencies with graphify.
Created rebuild/voice-agent and legacy-snapshot without rewriting history.
Preserved the extensive dirty worktree. No credentials printed or committed.

Baseline: `.venv/Scripts/python.exe -m pytest backend/tests -q` -> 275 passed,
2 dependency warnings; raw output: memory/evidence/baseline-tests.txt.
Default Python 3.15 lacks dependencies; project Python 3.12 environment provisioned.
Native frontend dependency installation in progress. No ffmpeg/ffprobe/lk found on PATH.

P1 deliverables: Docs/LEGACY_AUDIT.md and Docs/KEEP_VS_REPLACE.md.
P2 next: native storage/compatibility architecture, official stack docs and Dograh mode spike.
P3 prediction: new SQLite install starts without PostgreSQL; existing PostgreSQL configuration
is unchanged; real HTTP CRUD retains the documented shapes. Full voice rebuild is not complete.


## 2026-10-18 - Native foundation and multi-provider voice continuation

Implemented native SQLite SQLAlchemy/Alembic compatibility, JSON request logging and IDs,
isolated .env-aware launch scripts, process cleanup and authenticated service probes.
Real HTTP CRUD, rollback, API restart, launcher start/stop and untouched root .env are recorded
in memory/evidence/native-foundation-manual.txt and native-launcher-manual.txt.

User-requested model profiles now support OpenAI, Claude, Gemini, NVIDIA and custom endpoints,
all requested fields, three explicit protocols, private atomic credential persistence,
primary/fallback selection and real connection testing. Browser tests used loopback vendor
emulators. Actual hosted model compatibility requires the operator's key/model selection.

Verification: 312 backend tests passed (3 dependency warnings); typecheck, lint and production
build exit 0. Production Chromium: 7 passed, including real profile API save/edit/reload and
all three protocols. Development Chromium smoke: 6 passed. Raw reports and desktop/mobile
screenshots are under memory/evidence/. Installed dependency check: 109 compatible packages.

Optional Pipecat 1.12.0 local worker constructs and serves a loopback browser client. Synthetic
speech traversed real Deepgram streaming STT -> synthetic loopback model -> real streaming TTS:
113282 reply audio bytes; playable memory/evidence/local-voice-synthetic-reply.wav.
One approximate first-audio measurement: 0.203s after submitted speech, not a performance SLA.
Real browser client HTTP/security/shutdown checked; connected browser audio is UNVERIFIED.
No cloud LLM or PSTN call is claimed. Model selection is currently missing in local config.

P3 foundation verified. P4.1/P4.2 remain verifying until real cloud-model/browser audio evidence.
P4.3 onward remains gated: offline failover/recovery, LiveKit/SIP, campaigns, live state,
recordings, business tools, Calendar, supervisor controls, Dograh workflow and full parity.
Existing RingCentral archive/safety functionality remains covered by regression tests.
Do not label the whole project complete. No broad dirty-worktree commit was made: unrelated
pre-existing edits and untracked modules cannot safely be represented as this change's commit.

Final follow-up: profile-aware CLI diagnostics added; final regression now **313 passed**,
3 warnings (8.69s), memory/evidence/backend-regression.txt. The bugs verification index names
the superseding evidence; original failed attempts remain in chronological notes.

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
- Operating/setup/model/number-connection instructions: [README](README.md).
- Still unverified: actual microphone/hardware, real carrier inbound/outbound, production load,
  offline STT/TTS failover, recording, supervisor/transfer and complete master-feature parity.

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

Final follow-up:334 backend tests passed in7.57s (3dependency deprecations +1cache permission warning). Narrow output regex was disproved by live paraphrase; deterministic pre-model office-contact routing gate now supplements output checks. Tests preserve legacy human/escalation response and ensure unsupported routing never calls model. Earlier332 counts and regex-only verification superseded.

Final actual demo with deterministic gate PASS; audio+caller/AI transcript finalized; API/UI/voice200 and owned background demo left running for user. demo-recording-artifacts.json updated to latest call. RingCentral JWT remains missing, no external login/phone claim.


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
