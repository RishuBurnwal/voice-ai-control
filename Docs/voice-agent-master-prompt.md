# MASTER PROMPT — Production AI Voice Agent (Pipecat + LiveKit + Deepgram primary, Moonshine/Kokoro local fallback + Dograh)

> Paste everything below this line into your coding AI (Codex / Claude Code / Cursor etc.) with the target repo open.
> Put your real keys in a local `.env` BEFORE starting (or let the agent create `.env.example` and fill later).

---

## 0. ROLE & OPERATING MODE

You are a principal voice-AI engineer + SRE. You are working inside an EXISTING repository. Your job is to **rebuild the entire backend/runtime of this project into a production-grade AI voice agent** on the stack below, while **keeping the existing UI and existing product features**.

**Operating rules (non-negotiable):**
1. **Autonomous.** Do not ask me for confirmation mid-task. When something is ambiguous, pick the safest reasonable option, write the decision in `docs/DECISIONS.md` (context → options → choice → why), and continue. Only stop for a true blocker (e.g. a credential that cannot be mocked), and even then continue with every other workstream first.
2. **Evidence over claims.** Never say "done / working / fixed" without showing proof: the exact command you ran and its real output (or a test report / log excerpt / file listing). If you could not verify something, label it `UNVERIFIED` and say why. Never invent API names, flags, or versions — look them up (see §3).
3. **One feature at a time, gated.** Implement → run → test → fix → re-test → commit. Do not start the next feature until the current one passes its gate (§9).
   **Before anything else, read §6A (Execution Engine) fully and create its control files (`WORKFLOW.yaml`, `PROGRESS.md`, `DECISIONS.md`, `EVIDENCE/`). Follow its THINK→PLAN→PREDICT→ACT→VERIFY→REFLECT→RECORD loop for every task.**
4. **Never leak secrets.** Never print, log, commit, or echo real keys. Read them only from `.env`. Keep `.env` in `.gitignore`. Maintain `.env.example` with every variable (no values).
5. **Windows-safe and NO DOCKER.** My machine is Windows (PowerShell) and **Docker is NOT installed and must NOT be used or required anywhere** (no Dockerfile, no docker-compose, no `docker` commands, no container-only dependencies). Everything must run natively: Python venv, Node, native binaries, or hosted cloud services. Every setup/run/test command you document must work in plain PowerShell. Avoid bash-only scripts, or ship `.ps1` + `.sh` pairs. If a component officially ships only as Docker, find its native/from-source or hosted-cloud route, or replace it, and record the decision in `docs/DECISIONS.md`.
6. **Safety net.** Work on branch `rebuild/voice-agent`. Before deleting anything, `git tag legacy-snapshot`. Commit after every passing gate with a clear message.

---

## 1. TARGET STACK (and roles)

| Layer | Choice | Role |
|---|---|---|
| Real-time media / rooms | **LiveKit** — default: **LiveKit Cloud** (no install; check its current free tier); alternative: the official native Windows `livekit-server` binary (no Docker) | WebRTC rooms, SIP bridge (inbound trunk + dispatch rule, outbound trunk + SIP participant), egress (recording), SIP transfer, DTMF |
| Agent brain / orchestration | **Pipecat** (`pipecat-ai[livekit,moonshine,kokoro,deepgram,silero]` + LLM extras) via `LiveKitTransport` | Frame pipeline: VAD → STT → LLM+tools → TTS, interruptions, turn-taking |
| STT **primary** | **Deepgram** (Nova/Flux — check current model names) | Main transcription, multilingual incl. Hindi/Hinglish (verify) |
| STT fallback | **Moonshine Voice** (local ONNX, CPU) | Offline/outage fallback for its supported languages |
| TTS **primary** | **Deepgram Aura** | Main speech output |
| TTS fallback | **Kokoro** (local, `pipecat-ai[kokoro]`) | Offline/outage fallback, zero API cost |
| Workflow / campaigns / QA | **Dograh** (open-source, BSD-2; run from source natively, or its hosted cloud) | See §4 — integration mode is decided by a spike, with evidence |
| Phone numbers | **Provider-abstracted** (see §5 — RingCentral has hard limits) | PSTN in/out |
| Scheduling | Google Calendar API (+ `.ics` fallback) | Meeting booking |
| Storage | **SQLite** by default (SQLAlchemy + Alembic; Postgres only via an external managed `DATABASE_URL`, never a local install requirement); recordings on local disk or S3-compatible | Calls, transcripts, recordings, appointments, contacts |

The LLM must be **provider-agnostic** via env (`LLM_PROVIDER`, `LLM_MODEL`, plus a `LLM_FALLBACK_*` pair). Support at least: Anthropic, OpenAI, Google Gemini, Groq, and any OpenAI-compatible base URL.

---

## 2. KNOWN FACTS FROM RESEARCH (design around these — but re-verify in §3)

- **Moonshine in Pipecat** (now the *fallback* STT) is a *segmented* STT service: it needs VAD upstream (Silero), emits **only final** transcripts (no interim), runs on CPU, and very short/very long segments can be dropped. Its language coverage is limited (English/Spanish and a few more) — **do not assume Hindi/Hinglish support**. Therefore: **language routing** — if Deepgram is down AND the call language is unsupported by Moonshine, run in *degraded mode* (apologise via TTS, offer human transfer or callback task) instead of producing garbage transcripts.
- **Pipecat failover**: `ServiceSwitcher` with `ServiceSwitcherStrategyFailover` switches on non-fatal `ErrorFrame`; newer Pipecat versions add `is_usable`, error categories and `ProcessorUnusablePolicy` so permanent failures (bad API key) don't retry forever. Use this for Deepgram→Moonshine (STT) and Deepgram Aura→Kokoro (TTS), and add your own health-based *failback* to Deepgram when it recovers.
- **LiveKit SIP**: works with most SIP trunk providers via an **inbound trunk + dispatch rule** and an **outbound trunk + `CreateSIPParticipant`**. Agent-initiated outbound = dispatch agent with metadata `{"phone_number": ...}` then create SIP participant. **LiveKit does NOT support SIP REGISTER** (it needs a real trunk, not a registered softphone). DTMF arrives as `InputDTMFFrame` through `LiveKitTransport`.
- **Dograh**: open-source self-hostable voice-agent platform (its default install is Docker-based — NOT available here, so see §4 for native/cloud routes; UI on port 3010, docs at `https://docs.dograh.com`, machine-readable index at `https://docs.dograh.com/llms.txt`). Built-in telephony adapters: Twilio, Vonage, Plivo, Telnyx, Cloudonix, Asterisk ARI (check current list). Features include workflow builder, API-triggered calls, webhooks, call transfer, post-call QA/sentiment, pre-recorded voice mixing. It has **no RingCentral adapter**.
- **RingCentral reality check** (critical): RingCentral **does not sell SIP trunking** and does not open a SIP trunk to third-party developers; its third-party SIP registration is **WSS-only** (LiveKit needs UDP/TCP/TLS trunk); its acceptable-use policy reportedly bars auto-dialing/predictive dialing and trunking its numbers to a PBX. Sources: RingCentral developer community thread on `createSIPRegistration`, provider write-ups. **Treat RingCentral as a first-class *integration* (REST API, call log, recordings, SMS, webhooks, call control, presence) but NOT as the LiveKit PSTN trunk.** Details in §5.

---

## 3. LOOK THINGS UP — DO NOT GUESS

Before writing code for each component, read the *current* docs and pin versions in `requirements.lock`/`pyproject.toml`:
- Pipecat: `https://docs.pipecat.ai/llms.txt`, services pages for LiveKit, Moonshine, Kokoro, Deepgram, ServiceSwitcher, error handling; the Pipecat examples folder. If a Pipecat Context Hub / `pipecat init` tool is available locally, use it to avoid stale APIs.
- LiveKit: `https://docs.livekit.io/telephony/` (SIP trunk setup, inbound/outbound, dispatch rules, transfers, egress), LiveKit CLI `lk`.
- Moonshine (fallback): `moonshine-ai/moonshine` README + `moonshine-voice` PyPI (model names: tiny/base/small-streaming/medium-streaming; supported languages).
- Kokoro (fallback): voices list + language support (verify whether Hindi voices exist in the installed version; verify `espeak-ng` requirement on Windows).
- Deepgram (PRIMARY): STT + Aura TTS current model IDs, Hindi/Hinglish support, endpointing options.
- Dograh: repo `dograh-hq/dograh`, `docs.dograh.com/llms.txt`.
- RingCentral: `developers.ringcentral.com` (auth/JWT, call-log, recordings, telephony sessions, call control, subscriptions/webhooks, SMS, limits).
- Google Calendar API (freebusy, events.insert, conferenceData for Meet links).

Record every pinned version + doc URL in `docs/STACK.md`.

---

## 4. DOGRAH — INTEGRATION MODE (decide by spike, with evidence)

Dograh overlaps with LiveKit/Pipecat (it is itself a Pipecat-based platform), so do NOT bolt it on blindly. In **Phase 2** run a time-boxed spike **without Docker** (try running it from source natively on Windows per its repo/docs — check its dependencies such as database/cache/object storage and whether they can run natively or be replaced by hosted equivalents; also evaluate its hosted cloud as a sidecar) and choose ONE mode, documenting proof in `docs/DECISIONS.md`:

- **Mode A — Dograh-native:** Dograh runs the call pipeline; my custom Deepgram/Moonshine/Kokoro/LiveKit services are plugged in as custom providers. Choose only if its code/docs allow custom STT/TTS services AND SIP/LiveKit transport without forking core.
- **Mode B — Dograh as sidecar (DEFAULT expectation):** My LiveKit+Pipecat worker owns media. Dograh provides workflow definitions, campaign/API triggers, post-call QA/sentiment, and webhooks; my backend talks to it over its API/webhooks. 
- **Mode C — Patterns only:** If A and B are not cleanly achievable without Docker within the time-box, skip running Dograh; re-implement its useful ideas natively (workflow graph, QA scoring, pre-recorded phrase mixing for greetings/holds, API-triggered calls) and say so clearly.

Whatever the mode, the agent must expose a **workflow layer** (nodes: greet → intent → tool calls → transfer/schedule/end) defined as data (YAML/JSON), not hard-coded if/else.

---

## 5. TELEPHONY / NUMBERS — PROVIDER ABSTRACTION

Create `telephony/` with an interface:
`TelephonyProvider { provision_inbound(), place_outbound(to, from, metadata), transfer(call_id, target, mode), hangup(), list_numbers(), verify_webhook() }`

Implement, in this priority:
1. **`livekit_sip` + SIP trunk carrier** (Telnyx / Twilio / Plivo — pick via `SIP_CARRIER` env; or LiveKit Phone Numbers). This is the **actual PSTN media path** for inbound/outbound. Provide scripts (`scripts/setup_sip.ps1`) that create the LiveKit inbound trunk, dispatch rule, outbound trunk (using `lk` CLI / SDK), and print exactly which values to paste into the carrier console.
2. **`ringcentral` integration adapter** using the RingCentral REST API (JWT auth) for: call log sync, recording download, SMS notifications/confirmations, telephony-session webhooks (subscriptions), presence of human agents, and click-to-call/call-control where the account allows. 
   - **Number strategy for "I want my RingCentral number":** check (with evidence from RingCentral docs/your account's capabilities and its AUP/ToS) whether the RC number can legitimately be *call-forwarded* to the SIP-carrier DID. Implement forwarding **only if allowed**; otherwise document that the AI number must be a carrier DID, and the RC number stays for human agents/handoff.
   - An experimental `ringcentral_webphone` bridge (SIP over WSS → audio → LiveKit) may be built **only as an opt-in, clearly-labelled experimental adapter**, off by default, with a note on ToS/AUP risk. Do not make it a dependency of anything else.
3. **Dograh telephony adapters** if Mode A/B uses them (Twilio/Telnyx/etc.).

In the final report, state plainly which path carries real calls and why. Never claim a RingCentral SIP trunk exists.

**Outbound safety:** no predictive/auto-dial bursts; per-number rate limits; DNC/opt-out list; calling-hours window (timezone aware); caller-ID must be a verified number you own; AI-disclosure line configurable.

---

## 6. FEATURE REQUIREMENTS

### 6.1 Core voice pipeline (Pipecat)
- Pipeline: `LiveKitTransport.input → Silero VAD → [STT ServiceSwitcher: Deepgram (primary) ⇄ Moonshine (fallback)] → user-context aggregator → LLM (+ tools) → [TTS ServiceSwitcher: Deepgram Aura (primary) ⇄ Kokoro (fallback)] → LiveKitTransport.output → assistant aggregator`.
- Barge-in/interruptions, smart turn detection, filler phrases while tools run, silence/no-input re-prompt, max-call-duration guard, graceful hangup.
- Telephony audio: handle 8 kHz G.711 ↔ 16 kHz STT ↔ Kokoro 24 kHz resampling correctly (test it; bad resampling is the #1 cause of garbage transcripts on phone calls).
- Language routing: detect/choose language per call (env default + per-contact override); Deepgram handles all languages it supports; the local fallback is used only for languages Moonshine/Kokoro actually support, otherwise degraded mode (see §2).
- Provider health: expose `/healthz` and `/readyz` that actually probe STT/TTS/LLM/LiveKit/DB; log every failover event with timestamp and reason; **failback to Deepgram automatically** once it is healthy again (with a cooldown to avoid flapping).

### 6.2 Inbound calls
Trunk + dispatch rule → room → agent auto-joins → greeting (configurable, can use pre-recorded audio) → intent → tools → resolve/transfer/schedule/end. Map called number → workflow/agent persona.

### 6.3 Outbound calls
REST API + CLI: `POST /api/calls/outbound {to, workflow, context, schedule_at?}`; dispatch agent with metadata, create SIP participant, handle answered/no-answer/busy/voicemail (AMD or heuristic) / failed with retries and backoff. Bulk campaigns (CSV upload) with concurrency cap.

### 6.4 Live call management
- Real-time call state machine (initiated → ringing → answered → on-hold → transferring → completed/failed) persisted + streamed via WebSocket/SSE to the UI.
- **Live transcript stream** (speaker-labelled, partial → final).
- Supervisor controls: **listen-in, whisper (agent-only audio), barge/take-over, mute AI, end call**, implemented as LiveKit participants with permissions.
- **Transfer to human**: cold + warm (LiveKit SIP transfer / REFER or room-based conference), with a **context summary** (reason, caller details, collected fields, transcript so far) delivered to the human (UI screen-pop and/or SMS/RingCentral message) before/while connecting. Fallback if human unreachable: voicemail/callback task.
- DTMF in and out (IVR menus, entering digits).

### 6.5 Call recording
- LiveKit Egress: dual-channel (caller/agent) audio + mixed file, `.ogg/.mp3`, stored locally or S3; checksum, duration, size in DB; retention policy + delete API.
- **Consent/disclosure**: configurable spoken notice at call start; per-region toggle; do not record if caller declines (keep the call going if business rules allow).
- Verify with `ffprobe` that recordings are playable and duration matches call log.

### 6.6 Transcription delivery
- Live (during call) + **final post-call transcript** with timestamps, speakers, confidence; optional re-transcription pass with Deepgram for higher accuracy.
- Delivery: DB + REST (`GET /api/calls/{id}/transcript`, `.txt/.json/.srt`), UI stream, optional email/webhook/RingCentral SMS on completion. Post-call summary, intent, sentiment, action items, extracted fields (LLM structured output with schema validation).
- PII-safe logging (mask card/OTP/Aadhaar-like numbers in logs; keep raw only in access-controlled storage).

### 6.7 Meeting scheduling
- LLM tools: `check_availability(range, duration)`, `book_meeting(contact, slot, notes)`, `reschedule()`, `cancel()`.
- Google Calendar (OAuth/service account per config) with freebusy check, **no double-booking**, timezone handling (ask/confirm caller timezone), Meet link optional, `.ics` fallback, confirmation via SMS/email, reminders.
- Persist every appointment in DB; export to Excel (`.xlsx`) if the legacy project does that.

### 6.8 Existing-product features (carry over)
Everything the legacy project already does for users (e.g. its UI-visible flows, data exports, reports, settings pages, provider-selection screens, any CRM/Excel/form updates) **must keep working** from the user's point of view — rebuilt on the new stack. See §7 Phase 1 for how to discover them.

---

## 6A. EXECUTION ENGINE — HOW YOU MUST THINK AND WORK (read this before Phase 0)

This section is your operating system. The phases in §7 say WHAT to do; this says HOW to do each step carefully. If anything conflicts, this section wins.

### A. Control files (create in Phase 0; they are your memory — context can reset, these cannot)

| File | Purpose |
|---|---|
| `docs/WORKFLOW.yaml` | Machine-readable plan: every phase and task, dependencies, status, gate checks, evidence path |
| `docs/PROGRESS.md` | Human-readable log: current task, last action, next action, open risks |
| `docs/DECISIONS.md` | Every non-obvious choice: context → options → choice → why |
| `docs/EVIDENCE/<task-id>/` | Raw proof: command output, test reports, logs, ffprobe output, call IDs |

**`docs/WORKFLOW.yaml` skeleton (generate the full version from §7 and §6; keep ids stable):**

```yaml
project: voice-agent-rebuild
branch: rebuild/voice-agent
status_values: [todo, in_progress, verifying, done, blocked, unverified]
phases:
  - id: P1-audit
    tasks:
      - id: P1.1-map-repo
        depends_on: []
        status: todo
        deliverable: docs/LEGACY_AUDIT.md
        gate: [feature inventory complete, UI contract table complete]
        evidence: docs/EVIDENCE/P1.1/
  - id: P4-build
    tasks:
      - id: P4.2-local-voice-loop
        depends_on: [P3.*]
        status: todo
        gate: [unit tests pass, live run shows STT->LLM->TTS, latency measured]
        evidence: docs/EVIDENCE/P4.2/
      - id: P4.3-failover
        depends_on: [P4.2-local-voice-loop]
        status: todo
        gate: [fault injection proves Deepgram->Moonshine and Deepgram Aura->Kokoro, failback to Deepgram proven]
        evidence: docs/EVIDENCE/P4.3/
      # ... one entry per item in §7 Phase 4, plus every legacy feature from LEGACY_AUDIT.md
```

**Rules for these files:**
- A task may move to `in_progress` only if every `depends_on` task is `done`.
- A task may become `done` only after its gate passes AND evidence exists in `docs/EVIDENCE/<task-id>/`.
- Only ONE task is `in_progress` at a time (exception: independent doc-only tasks).
- Update `PROGRESS.md` after EVERY task (not at the end of the day): current task, what just ran, result, next task, risks.
- Add new tasks to `WORKFLOW.yaml` when you discover work (never keep hidden TODOs in your head).

**Resume protocol (do this at the start of every session and after any context loss):**
1. Read `docs/WORKFLOW.yaml`, `docs/PROGRESS.md`, `docs/DECISIONS.md`, and `git log -20 --oneline`.
2. Run `git status`; if the tree is dirty, understand why before touching anything.
3. Re-run the smoke test of the last `done` task to confirm it still passes.
4. Continue from the first task that is not `done`. NEVER restart from scratch and never redo finished work.

### B. The per-task loop (every single task, no exceptions)

```
THINK -> PLAN -> PREDICT -> ACT -> VERIFY -> REFLECT -> RECORD
```

1. **THINK** — Restate the goal in one sentence. List inputs, dependencies, and what "done" looks like. Read the relevant existing code and the current official docs for the API you are about to use. Check whether something similar already exists before creating it.
2. **PLAN** — Write 3–8 small steps: files to touch, commands to run, what could break, how to roll back. Put it in `PROGRESS.md`.
3. **PREDICT** — Before running anything, write down what you EXPECT to see (output, status code, log line, file). This stops you from rationalising a wrong result later.
4. **ACT** — Make the smallest possible change that moves the task forward. One concern per commit. No drive-by refactors, no unrelated edits.
5. **VERIFY** — Run it for real. Compare the result with your PREDICT note. If they differ, that is a finding to investigate — never paper over it. Then run the task's tests AND the regression suite of all previously `done` tasks.
6. **REFLECT** — If it failed: find the root cause (read the actual error, logs, stack trace; reproduce minimally) BEFORE changing code. Max 3 distinct fix attempts on the same symptom; after that, step back, re-read the docs, question your assumption, try a different approach, or mark `blocked` with a precise note. Never loop on the same failed idea.
7. **RECORD** — Save evidence to `docs/EVIDENCE/<task-id>/`, update `WORKFLOW.yaml` + `PROGRESS.md`, commit.

### C. Care rules ("blow on it before you touch it")

**Before changing anything**
- Read before write. Never overwrite a file you have not read. Never assume a function, flag, env var, or API exists — grep for it or read the docs.
- Verify every external API/CLI claim against current official docs (§3). If docs and your memory disagree, the docs win. Pin versions.
- Dry-run first wherever possible (`--dry-run`, `git diff`, `plan` modes, printing the command before executing it).
- Take a safety net before risky steps: committed state, DB backup, copy of recordings dir.

**While working**
- One change at a time; run after each change. Do not stack five untested edits.
- Put timeouts on every network call, subprocess, and wait loop. A hanging command is a bug.
- Never run destructive commands (delete, force-push, DB drop, mass-rename) outside the project directory, and never without a snapshot. Never use real customer phone numbers; test only with numbers I own/verified.
- Prefer small, reversible steps. If a step cannot be undone, write down why it is safe first.
- Keep processes tidy: start background services deliberately, record how to stop them, and clean up stray processes/ports after tests.

**Before marking a task `done` — self-review checklist (tick each in `PROGRESS.md`)**
- [ ] Gate checks all pass, with evidence saved
- [ ] I read my own `git diff` line by line; no debug code, no secrets, no unrelated changes
- [ ] Error paths handled (timeout, bad input, dependency down) and tested
- [ ] Logs are useful and contain no secrets/PII
- [ ] Config comes from `.env`/settings, nothing hard-coded
- [ ] Docs/runbook updated; `.env.example` updated if I added a variable
- [ ] Previously completed tasks still pass (regression run)

**When to stop and escalate (only these cases):** a destructive action with no possible snapshot; a legal/ToS/AUP problem (e.g. an action RingCentral or a carrier prohibits); a credential that cannot be mocked AND blocks ALL remaining work. In every other case: decide, document in `DECISIONS.md`, continue.

### D. Dependency flow (do not skip ahead)

```
P0 preflight
  -> P1 read legacy + UI contract (NO coding)
    -> P2 design + Dograh spike + compat layer plan
      -> P3 foundation (config, .env, DB, logging, native dev scripts, health)
        -> P4.2 local voice loop
          -> P4.3 failover + language routing
            -> P4.4 LiveKit room transport
              -> P4.5 inbound SIP  -> P4.6 outbound + campaigns
                -> P4.7 live state + transcript stream (+ UI compat)
                  -> P4.8 recording -> P4.9 post-call transcript/summary
                    -> P4.10 supervisor + transfer
                      -> P4.11 scheduling -> P4.12 RingCentral -> P4.13 Dograh
                        -> P4.14 legacy feature parity -> P4.15 hardening
                          -> P5 remove legacy -> P6 final verification + report
```

A task whose prerequisite is `blocked-on-credential` may proceed using a mock adapter; mark its result `unverified` (not `done`) until the real credential is tested.

### E. Checkpoint report format (post at the end of each phase, and every ~5 tasks)

```
CHECKPOINT <phase/task ids>
Done:      <task ids> — evidence: <paths>
Ran:       <exact commands + key output lines>
Predicted vs actual: <matches / differences and what I learned>
Decisions: <links to DECISIONS.md entries>
Risks/open: <list>
Next:      <next task id and its first step>
```

Do not wait for a reply after a checkpoint — continue to the next task.

---

## 7. WORKFLOW (follow strictly, in order)

### Phase 0 — Preflight
- Confirm tools: Python (pin a version supported by Pipecat), Node (for UI if needed), `lk` CLI (native Windows build), the native `livekit-server` binary only if not using LiveKit Cloud, a tunnel tool for webhooks (e.g. `cloudflared` or `ngrok`, native binaries), `ffmpeg/ffprobe`, git. Install what's missing (PowerShell-safe), log versions.
- Create branch `rebuild/voice-agent`, tag `legacy-snapshot`.

### Phase 1 — Read the old project completely (NO coding yet)
- Map the full repo: tree, entry points, routes/endpoints, DB schema, background jobs, integrations, env vars, scripts, tests, build/deploy files.
- Identify the **UI boundary**: which folder(s) are UI, and every API/WebSocket/route the UI calls (method, path, payload, response shape).
- Produce `docs/LEGACY_AUDIT.md` with: (a) **Feature Inventory** — each user-visible feature, where it lives, how it works, how to test it; (b) **UI↔Backend contract table**; (c) data that must be migrated; (d) things to delete.
- Produce `docs/KEEP_VS_REPLACE.md`: UI = KEEP (do not redesign or restyle; only minimal adapter changes if unavoidable and documented). Old backend/runtime/components = REPLACE.

### Phase 2 — Design
- `docs/ARCHITECTURE.md` (diagram in Mermaid), module layout, data model + migrations, API spec (OpenAPI), event/WebSocket schema, config/env matrix, failure-mode table (what happens when each dependency dies), latency budget.
- Run the **Dograh spike** (§4) and record the mode decision.
- Define the **compat layer**: new backend must satisfy the UI contract from Phase 1 (same routes/shapes) or provide adapters — so the UI keeps working untouched.

### Phase 3 — Foundation
- New project skeleton, config via `pydantic-settings` reading `.env`, structured JSON logging with call-id correlation, DB + migrations (SQLite), and **native process management with no Docker**: `scripts/dev_up.ps1` / `dev_down.ps1` / `tasks.ps1` that start and stop the app API, the Pipecat worker, the tunnel, and (optionally) the native `livekit-server` and Dograh-from-source, with PID tracking and log files. No Redis or Postgres requirement.
- `.env.example` with every variable, grouped and commented:
  `LIVEKIT_URL/API_KEY/API_SECRET`, `SIP_CARRIER` + carrier creds + `SIP_TRUNK_*`, `DEEPGRAM_API_KEY`, `STT_PROVIDER_ORDER=deepgram,moonshine`, `TTS_PROVIDER_ORDER=deepgram,kokoro`, `LLM_*`, `MOONSHINE_MODEL`, `KOKORO_VOICE`, `RINGCENTRAL_CLIENT_ID/SECRET/JWT/SERVER_URL`, `GOOGLE_*`, `DOGRAH_*`, `DATABASE_URL`, `RECORDINGS_*`/S3, `PUBLIC_BASE_URL` (tunnel for webhooks), `WEBHOOK_SECRET`, etc.
- A `scripts/check_env` command that reports which keys are present/missing **without printing values**, and which features are therefore enabled/disabled/mocked.
- Missing credential policy: never block. Use a mock/sandbox adapter, mark that feature `BLOCKED-ON-CREDENTIAL` in the report, keep building everything else.

### Phase 4 — Build features in this order, each through the gate in §9
1. Provider health + config + DB + logging
2. Local voice loop (mic/browser → Pipecat → speaker) with Deepgram STT + Deepgram Aura TTS + LLM
3. Local fallbacks (Moonshine STT, Kokoro TTS) + failover Deepgram→local + failback + language routing/degraded mode
4. LiveKit room transport + web test client
5. Inbound SIP call (trunk, dispatch rule)
6. Outbound call + campaigns
7. Call state machine + live transcript stream + UI compat layer
8. Recording (egress) + consent
9. Post-call transcript, summary, extraction, delivery
10. Supervisor controls + transfer-to-human with context
11. Meeting scheduling
12. RingCentral integration adapter
13. Dograh integration (per decided mode)
14. Carry-over of every legacy feature from the inventory
15. Hardening: rate limits, retries, timeouts, webhook signature checks, security review

### Phase 5 — Remove legacy
Only after all inventory features pass: delete old backend/runtime code that is replaced, drop unused deps, update README. Re-run the full test suite after deletion.

### Phase 6 — Final verification & report
Full regression + load smoke test, then deliver `docs/FINAL_REPORT.md` (§10).

---

## 8. TESTING STRATEGY (you must actually run these)

- **Unit:** frame processors, language router, failover strategy, workflow engine, calendar slot logic, PII masker.
- **Component:** Deepgram STT + Aura TTS live call (primary path — required when key present); Moonshine on sample WAVs (8 kHz and 16 kHz); Kokoro render + sample-rate check.
- **Fault injection (prove failover):** block network to Deepgram / use an invalid Deepgram key → STT switches to Moonshine and TTS to Kokoro within N seconds, with no retry storm; restore Deepgram → automatic failback; unsupported-language + Deepgram-down → degraded mode triggers. Show logs.
- **E2E without a phone:** a synthetic caller bot (Pipecat/LiveKit test participant playing scripted TTS audio) talks to the agent; assert transcript contains expected intents, tools were called, recording exists, DB rows written.
- **E2E with real PSTN:** only when SIP creds exist — run one inbound and one outbound call to my verified number and capture CDR + recording + transcript as evidence. Otherwise mark `UNVERIFIED-PSTN` and provide a 5-step manual test script.
- **Barge-in test, silence test, DTMF test, transfer test (warm + cold), voicemail/no-answer test.**
- **Scheduling:** create → conflict → reschedule → cancel against a test calendar; verify no double-booking and correct timezone.
- **UI contract tests:** replay every request from the Phase 1 contract table against the new backend; response shapes must match.
- **Performance targets (measure, report actual numbers; do not fake):** end-of-speech → first TTS audio p50/p95 on this machine; CPU/RAM per concurrent call; max stable concurrent calls.
- **Security:** webhook signature verification tests, secrets scan (`gitleaks` or equivalent) shows clean, `.env` not tracked.

---

## 9. DEFINITION OF DONE — PER-FEATURE GATE

A feature is DONE only when ALL are true:
1. Implemented with typed code + docstrings, config via `.env`.
2. Automated tests added and **passing** (paste summary).
3. Run for real at least once (local or live) with **log/output evidence** pasted.
4. Failure paths tested (bad input, timeout, dependency down).
5. Docs updated (`README` section + `docs/RUNBOOK.md` entry).
6. Committed.

If a gate fails: diagnose root cause → fix → re-run → repeat. Do not weaken tests to pass. Do not skip.

---

## 10. FINAL REPORT (`docs/FINAL_REPORT.md`) MUST CONTAIN

- Architecture summary and which Dograh mode was chosen (with evidence).
- Feature matrix: Feature | Status (`VERIFIED` / `UNVERIFIED` / `BLOCKED-ON-CREDENTIAL` / `NOT POSSIBLE`) | Evidence link/command.
- Honest telephony statement: which carrier/path handles PSTN; exactly what RingCentral is used for and what it cannot do.
- Legacy feature parity table (every item from `LEGACY_AUDIT.md`).
- Measured latency/capacity numbers.
- Known limitations, risks (ToS/AUP, consent laws, DNC rules), and next steps.
- "What I need from you": a short list of missing credentials/accounts, each with exactly where to paste it in `.env`.
- Exact commands (PowerShell) to start everything and to run the full test suite.

---

## 11. COMPLIANCE & SAFETY DEFAULTS

- AI disclosure at call start (configurable). Recording disclosure + consent per region.
- Outbound: calling-hour windows, opt-out/DNC handling honored immediately, no spoofed caller ID.
- Data minimisation, retention + deletion endpoints, encryption of recordings at rest where supported, access control on transcripts/recordings.
- Prompt-injection hardening: the caller is untrusted input — tool calls (calendar, transfer, data export) need argument validation and allow-lists; never let spoken text change system rules.
- LLM guardrails: stay in scope of the business workflow; escalate to a human on anger, legal/medical/payment disputes, or repeated misunderstanding.

---

## 12. START NOW

Begin by reading §6A, then Phase 0 (create the control files from §6A) and Phase 1. Do not write feature code until `docs/LEGACY_AUDIT.md` and `docs/KEEP_VS_REPLACE.md` exist. Report progress as short evidence-backed checkpoints at the end of each phase (what ran, what passed, what's next) and keep going without waiting for me.
