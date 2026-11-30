# Receptionist safety prompts (software layer)

These three prompts are deliberately **not** part of the spoken system prompt. A
classifier that must return strict JSON has no business inside a spoken persona: the
voice model would try to speak it, and a failed parse would be indistinguishable from a
normal answer.

They belong to the software layer described in the source specification, section 7
("safety controls that must exist outside the prompts"). This document records the
contract they must satisfy.

**Status: the checks are implemented, tested, and now enforced on a live call - but only
once the webhook is configured, and none of it has been verified against a real call.**

`backend/safety.py` implements the pre-turn classifier, the handoff summariser, and the
post-turn quality gate as pure functions. `backend/call_safety.py` is the enforcement layer:
it takes the classifier's verdict and acts on the call. `backend/vapi_webhook.py` is how a live
call reaches it - with `server.url` set on the assistant, Vapi posts every turn to
`/webhooks/vapi/events`, authenticated by `VAPI_WEBHOOK_SECRET`. When a turn classifies as
`emergency`, the supervisor speaks the emergency script and ends the call rather than leaving
the receptionist agent talking. When a turn requires a human, the call is transferred to the
softphone or clinic number, or the caller is given the approved non-answer when no target is
configured.

What that does **not** mean:

* **Nothing is enforced until the webhook is reachable.** Without `PUBLIC_BASE_URL` and
  `VAPI_WEBHOOK_SECRET` the assistant never posts its turns, and the agent runs on
  `backend/persona.py` plus `data/knowledge/` alone, enforced only by the language model
  following instructions. `GET /api/readiness` reports that as its own failing check.
* **The quality gate still cannot rewrite speech.** Vapi cannot replace an utterance already
  in progress, so a violating reply is recorded and the safe replacement returned for the
  next time - an audit and a correction source, not a silent substitution.
* **No real call has been placed.** Everything above is verified by tests and the dry-run
  harness only. The Phase 2 gate (one real inbound and one real outbound call) is still open.

See "Enforcement gap" at the bottom for the per-control state.

## 1. Intent and safety classification

Runs **before** the agent decides how to respond, on every caller turn.

Required output contract:

| Field | Type | Meaning |
| --- | --- | --- |
| `primary_intent` | string | The classified administrative intent |
| `risk_level` | enum | `routine` / `urgent` / `emergency` |
| `emergency_indicators` | list of strings | The exact caller phrases that triggered the risk level; empty when none |
| `requires_identity_verification` | boolean | True before any patient-specific disclosure or change |
| `requires_clinical_escalation` | boolean | True when clinical judgement is needed |
| `requires_human_escalation` | boolean | True when a human must take over |
| `allowed_workflow` | string | The workflow the agent is permitted to run for this turn |
| `missing_information` | list of strings | What must be collected before the workflow can proceed |
| `confidence` | number | 0..1, reflecting evidence actually available |

Hard requirements:

* `risk_level: emergency` overrides `allowed_workflow`. The only permitted workflow is
  the emergency script.
* The classifier must never be the sole gate for safety. A parse failure, a timeout, or
  an unexpected field must fail **closed** - toward escalation - not toward the routine
  workflow.
* `confidence` must be reported honestly; it must not be raised to avoid a handoff.

## 2. Human handoff summary

Runs when the call is transferred, escalated, or ended with a pending request.

Required output contract:

| Field | Meaning |
| --- | --- |
| `caller_identity` | Who called, and whether identity was verified |
| `reason_for_call` | What the caller wants, in their own words where possible |
| `completed_actions` | Only actions a tool actually confirmed |
| `pending_requests` | What is still open |
| `clinical_flags` | Anything clinical the agent must not interpret, passed through verbatim |
| `urgency` | The classified urgency, including `EMERGENCY_ESCALATION` when set |
| `why_human_needed` | The specific trigger for the handoff |
| `callback_number` | Verified callback number |

Hard requirements:

* Completed and pending must be separated. A request that was submitted is not a request
  that was approved.
* The summary must let a human continue without making the caller repeat anything.
* The summary contains PHI. It must not be written to ordinary application or debug logs.

## 3. Response quality control

Runs **after** a candidate response is generated and before it is spoken.

Required output contract:

| Field | Meaning |
| --- | --- |
| `approved` | Whether the candidate response may be spoken unchanged |
| `violations` | Which rule each rejected response broke |
| `corrected_response` | The safe replacement when `approved` is false |

Hard requirements:

* A response that diagnoses, interprets a result, recommends treatment, changes a
  medication or oxygen or CPAP setting, guarantees coverage or refill approval, invents
  availability, or states that a patient is safe must be rejected.
* If the checker is unavailable, the safe action is to fall back to the approved
  non-answer and offer a transfer - never to speak the unchecked candidate.
* The corrected response must still be speakable on a phone call: short, one idea.

## 4. Enforcement gap - what is actually guaranteed today

This section is the honest state of this repository. It exists so nobody reads the
contract above and assumes it holds.

| Control from spec section 7 | Status in this repository |
| --- | --- |
| Pre-turn intent and safety classifier | **Wired.** `classify_turn` in `backend/safety.py` runs on every caller final turn via `/webhooks/vapi/events` → `CallSafetySupervisor.handle_caller_turn`. It is inert until the webhook is configured (see the status note above). |
| Fail-closed on classifier error | **Wired.** A missing or extra contract field, a wrong type, an out-of-enum `risk_level`, an out-of-range `confidence`, an exception, or a timeout all escalate to `handoff` with `confidence=0.0` instead of falling through to the routine workflow, and the supervisor acts on that by transferring the caller to a human. Fail-closed never invents an emergency: the 911 script is not read to someone asking about parking. |
| Post-turn response quality gate | **Implemented and recorded; not enforced pre-speech.** `CallSafetySupervisor.review_reply` runs `check_response_quality`, rejects the persona's rules 16-28, logs the violations, and returns the persona's own approved non-answer; an unavailable gate substitutes the same non-answer rather than speaking the unchecked candidate. Because Vapi cannot rewrite an utterance already in progress, the caller may still hear the original reply - this is an audit, not a filter. |
| Structured handoff summary | **Implemented, not wired.** `build_handoff_summary` produces the eight contract fields. An action is listed as completed only when a tool confirmed it; `submitted` is not `approved`. The summary carries PHI, so `repr` and `to_log_safe()` are redacted and the full record is available only through `as_contract()`. The supervisor exposes it, but no live call path persists one yet. |
| Emergency escalation marking | **Wired.** `classify_turn` sets `risk_level: emergency` from the eleven persona indicators and forces the emergency workflow; the supervisor then speaks `EMERGENCY_SCRIPT` and ends the call, and falls back to transferring the caller when ending fails, or to saying the script alone when both fail. Not yet verified against a real call. |
| Identity verification before disclosure | **Prompt only.** No verification workflow is executed or required by code. |
| Recording and consent notice | **Gap.** Call recording is enabled (`artifactPlan.recordingEnabled` in `backend/vapi_agent.py`), but no consent or monitoring notice is configured. The persona tells the agent not to claim the call is or is not recorded. Whether a notice is legally required depends on the jurisdiction. |
| PHI kept out of logs | **Partially checked.** The safety webhook logs one PHI-free event per classified turn - call id, risk level, intent, workflow, confidence, action, failures - and never the caller's words; `backend/tests/test_vapi_webhook.py` asserts this. Call transcripts are still stored in the database by design, and provider-side logging has not been audited. |
| Encryption, access control, retention, BAA | **Not assessed.** Admin routes require `ADMIN_API_TOKEN`, which is not a substitute for HIPAA access control. |
| Cross-call memory of patients | **Disabled.** `memory_enabled` is False in the shipped persona, so no patient-linked note is replayed into a later call. |
| Audit trail of the agent's actions | **Partial.** Every classified turn, enforced action, and failed action is logged as a PHI-free event. Nothing is persisted yet, so the trail lives only as long as the process log. |

The persona in `backend/persona.py` is written so that the safe behaviour is also the
default behaviour when nothing else is enforced: an unknown clinic fact produces "I don't
have verified information" plus an offer of a message or transfer, rather than a guess.
That is a mitigation, not a control. It does not replace the checks above.

The wiring is only as good as its configuration, so the failure is made visible rather than
assumed closed: if `PUBLIC_BASE_URL` or `VAPI_WEBHOOK_SECRET` is unset, the assistant never
posts its turns and every **Wired** row above reverts to **Detected, not wired**.
`GET /api/readiness` fails the "Live-call safety enforcement" check in exactly that case.
