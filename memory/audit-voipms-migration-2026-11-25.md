# Audit — RingCentral → VoIP.ms migration (2026-11-25)

Scope: replace every RingCentral dependency with VoIP.ms, keep the AI conversation working
on the same media path, and state plainly what was and was not verified.

Note on order: the previous session's audit established the blocker (both RingCentral
numbers are answered by humans; see memory/audit-calling-2026-10-22.md), and the code audit
below was run before the edits in this change set. It is recorded here rather than in a
separate step because the two happened in the same working pass.

## 1. Inventory of the telephony path

| Concern | Before | After |
| --- | --- | --- |
| Provider catalogue | `backend/provider_settings.py` (`ringcentral`) | same file, `voipms`, same two capabilities |
| Credentials | `RINGCENTRAL_CLIENT_ID/SECRET/JWT/PHONE_NUMBER` in `backend/config.py` | `VOIPMS_API_USERNAME/PASSWORD`, `VOIPMS_DID`, `VOIPMS_SIP_USERNAME/PASSWORD/SERVER`, `_WEBSOCKET_PORT`, `_TIMEZONE`, `_INTERNATIONAL_CALLING` |
| Outbound/inbound line | `backend/ringcentral_phone.py` → `/client-info/sip-provision` | `backend/voipms_phone.py` → the subaccount's own SIP credentials |
| Carrier client | `backend/telephony/ringcentral_client.py` (OAuth/JWT) | `backend/telephony/voipms_client.py` (REST key + method) |
| History sync | `backend/ringcentral_sessions.py` (call log + recordings + insights) | `backend/voipms_sessions.py` (CDR only) |
| Dispatcher | `backend/session_sync.py` | same file, `voipms` branch |
| Browser softphone | `ringcentral-web-phone` (WebPhone SDK) | `src/lib/voipms-softphone.ts` (SIP.js over WSS) |
| Session layer | `src/routes/call.tsx` bound to `InboundCallSession`/`OutboundCallSession` | same page bound to `SoftphoneCall` |
| Readiness / preflight | RingCentral remediation text | VoIP.ms remediation text |
| Probe script | `backend/verify_ringcentral.py` | `backend/verify_voipms.py` |

## 2. What did not change, on purpose

- `backend/livekit_service.py`, `backend/preflight.py`'s `sip_calls` group and
  `backend/telephony/base.py` are separate concerns (browser rooms, optional SIP trunk
  experiments, the provider protocol). They were evaluated and left alone.
- The audio path: `listenTrack` (both sides to Deepgram), `connectAgent` (far track to the
  local worker at :7860, worker audio replacing the microphone), `startRecording`
  (near + far mixed), `saveLiveTranscript`, transcript timestamps tied to `started_at`.
- The DB model, `call_store`, session file layout, appointment flow, LLM/TTS configuration.

## 3. Feature status after the change

| Feature | Status | Evidence |
| --- | --- | --- |
| Provider catalogue reports VoIP.ms and its capabilities | Works | `/api/providers` → `voipms`; test_provider_isolation, test_provider_settings |
| Readiness names the missing VoIP.ms settings | Works | `/api/readiness` (live), test_preflight, test_business_api |
| SIP hand-out refuses when unconfigured | Works | `/api/manual-phone/status` → 409, test_voipms |
| SIP hand-out is loopback + admin only | Works | test_voipms (`403` off-loopback, `401` without token) |
| CDR → session folder | Works against fakes | test_voipms; `VOIPMS_*` unset so no real CDR was read |
| Browser registers the subaccount | Unverified | needs real credentials |
| Place / receive a real call, AI joins | Unverified | needs real credentials and an authorized destination |
| Live Deepgram transcript on a real call | Unverified | depends on the above |

## 4. Blockers

1. No `VOIPMS_*` values in this checkout. The account, DID and subaccount must exist and the
   DID must be routed to the subaccount in the VoIP.ms portal.
2. A destination the owner authorizes for the one test call, and a confirmed balance.

## 5. Test-call ledger

No call has been placed under this change. Entries belong here and in memory/evidence before
any real call is made.
