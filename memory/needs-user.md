# External verification still needed

- Number-free browser calling and native LiveKit room audio are verified; no external
  LiveKit account is required for these local tests. Existing model keys are configured.
- Real PSTN requires external LiveKit/SIP service credentials, eligible carrier trunk and
  an owned test number. Provisioning/wire tests do not establish a real carrier conversation.
  README explains setup, inbound dispatch, outbound allowlist/consent and hangup.
- Google Calendar authorization and other unfinished master gates remain separate work.
- Structural graph works; full semantic enrichment/clustering is not established. Prior
  Windows native clustering crash is documented. No unrelated pre-existing work was reset.

2026-10-19: supplied rc-credentials.json imported; personal RINGCENTRAL_JWT and owned number absent. Set JWT in local .env from Developer Console profile ? Credentials (not in chat). RingCentral login/account recording verification awaits it. Native LiveKit now blocked by host Application Control; SmallWebRTC demo works, configure an approved external room/SIP service for real number-to-AI calls. No security-policy bypass attempted.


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

FEATURE-024: Call page manual mode implemented/registered with noAI. Actual recipient conversation still needs eligible RingCentral destination; accountInternationalCalling false/AccountLimitation blocks supplied+91. No bypass or account change.

## VoIP.ms credentials — 2026-11-25

The app now speaks only VoIP.ms. Nothing on the carrier path can be verified until this
checkout has real values (set them in `.env`, never in chat):

1. `VOIPMS_API_USERNAME` / `VOIPMS_API_PASSWORD` — from the portal under
   Main Menu → SOAP and REST/JSON API. This is not the website login.
2. `VOIPMS_DID` — the number callers dial, e.g. `+12025550100`. In the portal its routing
   must point at the subaccount below, otherwise an inbound call never reaches this app.
3. `VOIPMS_SIP_USERNAME` / `VOIPMS_SIP_PASSWORD` / `VOIPMS_SIP_SERVER` — a subaccount from
   Main Menu → Sub Accounts, on the same server as the DID routing.
4. A destination number you personally authorize for one test call, and a positive balance.

Then: `.venv\Scripts\python.exe -m backend.verify_voipms` (read-only), open
`http://localhost:3000/call`, connect, and place a single call. Record it in the ledger in
memory/audit-voipms-migration-2026-11-25.md.

