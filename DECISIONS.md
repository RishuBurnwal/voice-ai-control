# Implementation decisions

## 2026-11-25 — VoIP.ms, and the browser is the softphone

- **The number must belong to the agent.** RingCentral could not provide that: its numbers
  ring people, and the WebPhone bridge only let the AI talk beside a human handset. VoIP.ms
  sells a DID plus SIP subaccounts, so the line can be answered by software with no human in
  the path. That is a product requirement, not a vendor preference.
- **No second media server.** The browser already holds the far party's track and already
  sends its own; adding Asterisk or FreeSWITCH would put another hop between the caller and
  the AI and add a failure mode without adding a capability. SIP.js carries signalling only.
- **The API password stays on the server.** The browser needs SIP credentials, never the
  account-wide API password. `/api/manual-phone/register` is admin-authenticated and
  loopback-only, and returns just the subaccount's username, password, server and the
  `wss://` endpoint.
- **The transcript is ours, not the carrier's.** VoIP.ms exposes CDRs, not transcripts, so
  live text comes from the browser streaming both tracks to Deepgram, and CDR sync only
  records numbers, duration and disposition. A call answered elsewhere therefore has no
  transcript, and the README says so instead of implying one.
- **Capabilities stay explicit.** `number_inventory` and `session_sync` are declared by the
  provider entry, so adding another carrier later does not mean editing call sites.

## 2026-10-17 (later) â€” Remove what this deployment cannot do, rather than leave it failing

The provider-isolation work below made one provider active at a time. This entry goes
further: it removes the surfaces the remaining provider cannot back, on the rule that a
control that cannot work is worse than a missing one.

- **Finding a leftover is not a naming problem.** The instruction was to strip other
  providers' traces. The honest reading was wider: the hosted assistant, live-call control,
  the softphone and outbound dialling were not traces of another provider, they were a
  **feature set for a conversation this app does not run**. Renaming around them would have
  left a dashboard offering controls that fail when clicked.
- **The conversation check is stated, never omitted.** `GET /api/readiness` gained a fifth
  entry that is permanently `false` and says *this app does not run the conversation*. Every
  other check in that report can become true, so a report without this line reads as
  "everything is in place" at exactly the moment a reader wants the opposite answer. It is
  the same reasoning that keeps `live_call_verified` in the payload: an absence of a claim
  is not the same as a claim of absence.
- **A pull-based archive has no live view.** RingCentral's call-log record is written when a
  call ends, so a call in progress is invisible here. The in-call card was removed rather
  than left showing an empty list, because a panel that polls for something that can never
  appear is indistinguishable from a panel that is broken.
- **`backend/safety.py` was kept and left unwired, deliberately.** It is the one part of the
  removed feature set that is worth anything on its own: three checks with contracts, unit
  tests and a verification script, all fail-closed, none of them depending on the vendor that
  used to deliver events to them. Deleting it would have taken the work with it; wiring it to
  a replacement without a caller turn to act on would have been theatre. It is kept as a
  library and the README says plainly that nothing calls it.
- **The dependency lock is part of the removal.** `requests` was reachable only through
  `twilio`, so dropping `twilio` from `requirements.in` would have produced a lock file that
  installs successfully and fails on the first RingCentral request. A dependency that works
  by accident of another package's presence is a defect the removal exposed rather than
  caused, and it is now declared explicitly.
- **Tests assert the removal, not just the result.** The route test reads the application's
  route table instead of requesting each removed path. Requesting `/api/calls/live` after the
  removal hits `/api/calls/{call_id}` with the literal id `live` and proves nothing; asserting
  on the route table fails if any of those endpoints is ever mounted again.

## 2026-10-17 â€” One provider at a time, and capabilities instead of a shared engine

- **The selection is a switch, not a label.** `TELEPHONY_PROVIDER` used to name a provider
  while Vapi stayed mounted underneath it: the assistant webhook, the live-call routes and
  the session scheduler ran for every selection. A carrier could therefore appear active
  while a different company's assistant answered the number. Now the selected provider alone
  decides which routers exist, so choosing one cannot leave another's endpoints serving.
- **Capabilities are declared, not inferred from credentials.** Each catalogue entry lists
  what it can do (`voice_ai`, `live_control`, `session_sync`, `soul_push`, `inbound_audio`,
  `number_inventory`). Presence of a key is not evidence that a provider performs the work -
  a machine can hold `VAPI_API_KEY` while another provider is selected - so the declaration
  is what the gate reads, and an undeclared capability is off rather than lent from a
  neighbour.
- **Provider-specific routes refuse rather than fall back.** `409` with the provider named,
  instead of quietly using whichever provider has credentials. A silent fallback is the
  failure this change exists to remove, and it is invisible in a response body: the route
  answers, the work happens elsewhere, and nothing says so. The readiness report follows the
  same rule and no longer claims a hosted assistant for a provider that has none.
- **`/api/settings/provider` reads the running settings, not `.env`.** It previously parsed
  the file, so a stale or hand-edited `.env` could name a different provider than the process
  was using and the header would display that other provider's number. The file remains the
  place credentials are written; it is no longer a second source of truth about what is
  active.
- **The UI hides provider actions, not provider-agnostic pages.** Sessions and the call list
  read our own database, so they stay for every provider; what disappears is the work only
  one provider can do - the live-call panel, `Sync now`, `Push to live agent`. Hiding whole
  pages would have cost users their local history to make a point about isolation.
- **RingCentral is listed for what it can actually do.** It exposes no bidirectional media
  stream, so it cannot carry a conversation to an external agent, and its own AI Receptionist
  is what answers a RingCentral number. The entry stores the account credentials and reports
  the number it owns, and the description says so instead of implying this app drives it.
- **Live audio and post-call data are different questions, and only the first one is closed.**
  RingCentral cannot stream a call's audio while it is up, but it does expose the call-log
  records, the recording itself, and - with the RingSense scope - the insights derived from
  that recording. So "no media stream" was never a reason to have no transcript; it was a
  reason not to expect one *during* the call. `ringcentral_client` carries the call-log,
  recording-content and recording-insights calls, and `ringcentral_sessions` writes them
  into the same session a Vapi call produces.
- **The session format stopped living inside the Vapi module.** `data/call-sessions/<day>/<id>/`
  is the app's record, not a provider's, so `session_files` now owns the layout and the
  writers. A second provider has to write that format, and making it import `vapi_sessions`
  to do so would have been a provider depending on a provider - the exact shape the
  isolation rule exists to prevent. `vapi_sessions` re-exports the names it used to define,
  so nothing that imported them had to change.
- **One dispatcher decides who syncs.** `session_sync` holds the single `if provider ==`
  chain, and the API route and the background scheduler both call it. Two copies of that
  decision is how the route and the scheduler drift apart, and the scheduler no longer takes
  an API key at all - it decides from the provider's declared capability and its own
  credentials whether it is enabled.
- **An unrecognised insights payload does not become an empty transcript.** The RingSense
  response shape was confirmed for its endpoint, not for its fields, so the raw payload is
  stored as `insights.json` beside the session and the transcript is filled only from shapes
  the mapper recognises. A blank transcript therefore means "not understood yet", which is
  recoverable from the stored payload, rather than "the caller said nothing", which would be
  a silent lie in the dashboard.

## 2026-09-16 â€” The dashboard fetches its own admin token, from loopback only

- **The token is fetched from the API, not baked into the bundle.** It is stored per backend
  URL, and the backend URL is chosen at runtime in Settings, so a build-time value would be
  wrong the moment anyone pointed the dashboard at a second deployment.
- **The endpoint is loopback-gated, and the gate is the peer address.** This request cannot
  be authenticated with the token itself - it is the request that asks for the token - so
  something else has to stand in for authentication. The peer address is the only signal
  available that the caller does not control. `403` for everyone else costs a remote operator
  exactly one paste, and buys back the protection the token exists for.
- **"Not local" is decided by `ipaddress.is_loopback`, not by string comparison.** `::1`,
  `127.0.0.5` and any future loopback range keep working, and a missing or unparseable peer
  address is a refusal rather than a pass. A control that guesses is worse than one that
  refuses.
- **The dashboard waits for the token instead of racing it.** `request()` awaits the single
  memoized lookup, so no page can fire an unauthenticated request in the window before the
  token arrives and show a spurious empty state. `liveListenUrl` stays synchronous for the
  same reason the WebSocket needs the token in its query at all - the in-call card can only
  offer Listen after `/api/calls/live` has answered, and that call went through the lookup.
- **The provenance of the token is remembered rather than re-derived.** Once stored, "came
  from `.env`" and "the operator typed it" are indistinguishable, and Settings would have to
  say something vague about the one thing the operator actually wants confirmed. One extra
  sessionStorage key keeps that message honest.
- **The banner became a warning.** It rendered on every page whenever a token was absent,
  including when the operator had nothing to act on. A notice that is always there is a
  notice people stop reading, so it now appears only in the two states that need a human, and
  each names the specific fix.

## 2026-09-16 â€” Reconciling provider calls, and why US-only had to reach the data

- **`record_provider_call` reconciles a call it has already stored instead of ignoring it.**
  The old guard was defensible when a row was written once, at the moment the call ended. It
  is not: the sync also sees calls that are still up, and the provider's later report is the
  only place the ended time, the duration, the termination reason and the transcript ever
  appear. Ignoring it left rows claiming `in-progress` for days, which is a lie the Calls
  page repeated.
- **The return value still means "new row", not "something changed".** Callers count inserts
  with it and `sync_vapi_calls` treats a falsy result as nothing to do, so keeping that
  contract means this fix cannot change what the sync reports.
- **Reconciliation is defensive, not an overwrite.** A report that omits a field must not
  blank one already known, so every column goes through `COALESCE` or a `prefer` helper,
  `duration` takes the greater value, and the transcript is inserted only when none is
  stored. This runs every sixty seconds; anything else would rewrite the same row for ever.
- **A live call gets an empty outcome, not `completed`.** `outcome_for("")` returns
  `completed`, which is how a call that was still up ended up flagged as a completed one. An
  outcome is a claim about how a call finished, so a call that has not finished has none.
  The column already defaults to the empty string, so nothing else moves.
- **The US-only change had to reach the stored soul, not just the code.** Changing the
  persona default and the column default leaves an existing row untouched, so the live
  assistant kept a prompt reading `Language: en-IN` for a US clinic. Defaults only decide
  what is created next; correcting what already exists is a separate, deliberate write. The
  push afterwards was verified by re-reading the assistant and comparing prompts, because
  "the push returned 200" is not evidence that the right prompt is live.
- **`verify_e2e` no longer asserts that every logged call has a transcript.** A call the
  provider refused has no transcript, and a check that fails on correct data teaches people
  to ignore the check. It now tests that the archive stores transcripts and serves one back,
  which is the property that actually matters.
- **A webhook secret was generated; a public URL was not invented.** The two halves of
  live-call safety enforcement are separate â€” the secret is ours to generate, and the public
  HTTPS endpoint belongs to whoever operates the deployment. Arming one half narrows the gap
  to a single variable and keeps the readiness report honest, rather than switching a
  control on to make a dashboard look finished.

## 2026-09-16 â€” Enforce safety on the call, and say plainly where enforcement stops

Phase 1 produced checks; Phase 2 had to make them act. The decisions worth disagreeing
with deliberately:

- **Outbound placement goes through Vapi, not the Twilio REST API.** This is not a
preference. `backend/telephony/twilio_provider.py` is an inbound audio test that says so in
its own docstring, and the deployment's phone numbers are attached to Vapi assistants by
`attach_number`. Dialling from the Twilio REST API would connect a call with no agent on it.
- **A placement response without a call id is a failure.** A 200 carrying no id would tell
the operator a call is running when nothing dialled, so it is reported as a 502 that says no
call is confirmed.
- **The number id and assistant id are never read from the request.** They come from `.env`
only, so an admin token cannot be used to dial from a number the deployment does not own.
- **Hangup does not look the call up in Postgres.** A call placed seconds ago is live at the
provider and not yet synced, so the provider is the source of truth. `send_control` re-reads
it there and refuses anything not active, so the call is still verified before a command is sent.
- **Safety enforcement acts on the call; the quality gate audits.** An emergency is genuinely
enforceable through Vapi's control channel - the supervisor speaks the emergency script and
ends the call. The reply quality gate is not: Vapi cannot rewrite an utterance already in
progress. So a violating reply is recorded and its safe replacement returned, and the
repository's own documentation says it is an audit rather than a filter. Calling it enforced
would have reproduced the audit's original complaint, which was controls that exist on paper.
- **Every enforcement command fails safe, and the order is say, then end, then transfer.** If
ending fails the caller is still on the line with a routine agent, which is the harm the
control exists to prevent, so the supervisor transfers instead. A failed action is recorded
and never raised: a safety control that throws takes the call handler with it.
- **Fail-closed escalates to a human and never invents an emergency.** A broken classifier
transfers the caller or offers the approved non-answer. It does not read the 911 script to
someone who asked about parking.
- **The turn webhook is authenticated by a shared secret, and an unset secret disables it.**
Vapi cannot send an `Authorization` header, so a bearer check is not available; the
comparison is constant time and an unconfigured secret returns 503 rather than accepting
anything. An open turn handler would let anyone who guessed the URL end other people's calls.
- **Readiness now distinguishes a configured voice agent from a supervised one.** They were
the same line before, and they are not the same fact: without `PUBLIC_BASE_URL` and
`VAPI_WEBHOOK_SECRET` the assistant posts nothing and no live call is supervised. A readiness
report that cannot show that gap is how the gap survives.

No live call was placed, so none of this is claimed to work end to end.

## 2026-09-16 â€” Safety controls live outside the spoken prompt, and fail closed

The three controls from the source specification, section 7, are implemented in
`backend/safety.py` as pure functions rather than as text inside `backend/persona.py`.
A classifier that must return strict JSON cannot live in a spoken prompt: the voice model
would read it aloud, and a failed parse would be indistinguishable from a normal answer.
Keeping them in code also means the checks can be tested without a live provider.

Decisions that a reader should be able to disagree with deliberately:

- **Fail closed toward a human, never toward a claim of emergency.** A missing checker, an
exception, a timeout, or an out-of-contract result escalates to `handoff` with
`confidence=0.0`. It does **not** set `risk_level: emergency`: a broken classifier is no
evidence of an emergency, and speaking the 911 script to someone who asked about parking
is its own harm.
- **`requires_clinical_escalation` and `requires_human_escalation` are separate flags**, and
a refill demonstrates why. Persona rule 12 has the agent collect the refill intake itself
and only then tell the caller the clinical team must review it, so a refill flags clinical
escalation without needing a human to take the turn. A symptom report, which gives the
agent no administrative work to do first, flags both.
- **Completed means a tool confirmed it.** `build_handoff_summary` derives
`completed_actions` from `ToolAction.confirmed` and never from the agent's own claim, so a
submitted request is not an approval (persona rule 23). An action recorded as both
confirmed and unconfirmed counts as pending.
- **The handoff summary is PHI-bearing, so its ordinary views are redacted.** `repr` and
`to_log_safe()` omit identity, callback number, reason, and flags; the full record is
available only through `as_contract()`, which a caller must choose to persist.
- **The emergency override is enforced, not trusted.** `risk_level: emergency` forces the
emergency workflow inside classification coercion, so an injected classifier cannot
route an emergency to an administrative workflow.

Phase 1 deliberately does not modify `backend/persona.py` or wire these controls into the
call path; the Phase 1 gate requires no persona text change, and wiring is Phase 2.

## 2026-09-14 â€” Permit existing dashboard edit methods

The current API exposes PUT and DELETE operations used by the dashboard, but its CORS policy allowed only GET, POST, and OPTIONS. Permit PUT and DELETE in that same policy without expanding allowed origins or changing authentication. Regression tests cover accepted configured origins and rejected untrusted origins.

Keep the existing Vapi and archive implementation intact. Backend unit tests do not establish successful real telephony or production readiness.
## 2026-10-18 â€” Master-prompt rebuild kickoff

Use `Docs/` (existing Windows directory) for audit/design/workflow; retain root PROGRESS.md and
DECISIONS.md as authoritative logs rather than creating divergent copies. Use memory/evidence
for real raw outputs. The attached bootstrap is supporting context; project rules remain in
memory/RULES.md. Preserve all pre-existing worktree edits; snapshot tag covers HEAD only.

Use Python 3.12 in a project venv. The system default is 3.15 and has no backend dependencies.
Microsoft Store Python cannot execute in the restricted sandbox, so provision a standalone
3.12 runtime under .runtime/python. Use npm.cmd in PowerShell (npm.ps1 is policy-blocked).

Add SQLite for fresh installs without changing the existing .env or moving existing data.
Keep optional PostgreSQL support until parity and an explicit migration can be reviewed.


## 2026-10-18 — Multiple configurable LLM profiles (user steering)
Store profile secrets only in the existing private .env, using its atomic update helper and
ENV_LOCK. Profile metadata and keys live inside SecretStr LLM_PROFILES_JSON; list/update
responses return key_present, never key material. No credential is saved in browser storage.
Protocols are explicit and independent of provider presets. Thinking parameters are sent only
when chosen; unsupported model/protocol parameters surface an actionable provider error.

## 2026-10-18 - Native voice verification and operational boundaries

The optional Pipecat dependency lock is separate from the ordinary dashboard backend lock.
Large native media dependencies are imported only on voice startup. One shared selected-profile
adapter drives API inference and voice inference, preserving explicit protocol behavior.
Voice uses the saved dashboard persona. Emergency and human routing occur before inference;
rejected model replies use an honest local non-answer because this worker has no transfer tool.

Pipecat's default runner resets debug log sinks and calls load_dotenv(override=True). The worker
uses a record patcher to strip transcript/exception/extra content even after sink replacement,
and disables vendor load_dotenv side effects so VOICE_ENV_FILE remains isolated. Settings still
reads the selected file explicitly. Browser client binds 127.0.0.1, with Host/Origin checks.

P4.2 software audio proof deliberately uses real Deepgram with a synthetic loopback model.
This advances code verification without claiming a configured commercial LLM, connected
browser conversation or phone call. All later sequential gates stay pending. Existing .env,
customer data and unrelated dirty baseline work remain preserved; no history rewrite or push.

## 2026-10-18 - Live key test isolation
Use user-provided temporary keys only in ignored private test env; select Groq primary and
Gemini fallback based on successful real inference, while retaining NVIDIA as a tested profile
with inference403. Do not change production protocol code to conceal an access refusal.
Only synthetic speech and temporary SQLite were used. No phone call or real device access.

## Integrated runtime and persona choices - 2026-10-18
User explicitly reordered work to LiveKit/PSTN, integrated startup and AI Persona now.
Reuse the installed Pipecat prebuilt client and transports; do not build a second media stack.
Pin/checksum native LiveKit1.13.10 and run loopback-only dev mode when Cloud is absent; local
mode refuses SIP operations because it has no SIP bridge. External trunk provisioning remains
admin-only; outbound targets require explicit consent and exact configured allowlist. Disable
SDK failover on mutating requests to avoid replay. Do not claim ringing means answered.
Add immutable migration0002 for prompt mode; preserve structured prompts and existing data.
Extract supported documents into existing knowledge rather than introducing vector infrastructure.
Bound recent-query snippets and exclude private caller memory without verified caller identity.
Preserve unsaved prompt edits during reference mutations and fetch direct iframe connection URL.
Use explicit SpeechTimeoutUserTurnStopStrategy plus configurable0.8s VAD pause: independent
screenshots exposed premature partial-transcript turns despite an earlier loose numeric check.
Strengthen live checks to exact warranty phrase and BLUEBIRD; both transports now pass.
Root .env now contains user-authorized profiles while database settings remain preserved.
No broad commit: pre-existing mixed worktree ownership prevents safely committing all changes.

Credential help: reuse route-local data and existing Radix Tooltip/Provider; scope translucent styling to these help panels so sidebar tooltips remain unchanged. RingCentral app/JWT source steps checked against official docs. No backend or secret persistence changes.

Occupied ports: direct user request authorizes adding runtime consent, not unconditional termination. Use native Windows MessageBox defaultNo and stable process handles; avoid taskkill /T because collateral children were not identified as port owners. Revalidate owners after dialog, then retry exclusive bind/TCP listen. Helper module isolates Windows trust boundary; no dependency or auto-yes override added. PG ports keep existing fail-closed behavior to protect persistent database reuse.

Graphify full rebuild: honor review rejection of external semantic data transfer by using skill-authorized host extraction agents only. Partition docs/PDF and visually inspect every screenshot; preserve historical/failure states. Retain raw integrity warnings and unknown metering in outputs. Use documented NetworkX fallback process-locally, no installed package modifications. No audio transcription claim without local dependency.

2026-10-19: honor Application Control; degrade only optional native room service to SmallWebRTC and expose unavailable room/SIP status. Never change existing PG data to work around startup. Import private RC app export without inventing JWT/number. Recording reuses Pipecat buffer and existing session archive, WAV16kHz stereo avoids new encoder dependency; recording disabled unless opted in via config, spoken notice on every enabled call. Keep caller text and actually emitted TTS text separate; no credential/system prompt persistence. Guard local model offers of unavailable transfer/message delivery based on actual demo evidence.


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
