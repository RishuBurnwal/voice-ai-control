# Voice AI Control

> Rebuild checkpoint (2026-10-18): fresh native installs now default to SQLite with
> SQLAlchemy/Alembic; existing PostgreSQL configuration is preserved. Use
> [Docs/RUNBOOK.md](Docs/RUNBOOK.md) for current native commands and
> [Docs/WORKFLOW.yaml](Docs/WORKFLOW.yaml) for pending voice-runtime gates.
> Settings now includes OpenAI/Claude/Gemini/NVIDIA/custom model profiles and three protocols.
> An optional local Pipecat browser worker is available; real Deepgram + Groq audio and Gemini
> fallback were verified, including a synthetic-microphone browser conversation. LiveKit/PSTN
> remain unverified. Live tests use a private isolated env; default configuration is preserved.
> [Rebuild status](Docs/REBUILD_STATUS.md) records evidence and remaining gates.
> The description below is the legacy archive product; it does not describe the new optional worker.


A self-hosted control panel for a **RingCentral** phone number, built for **US phone
numbers**.

RingCentral owns the number and answers every call itself. This project owns everything
around that: the number's credentials, the call archive, the transcripts and recordings
pulled back onto local disk, and the dashboard you read them in.

**This app does not run the conversation.** There is no hosted voice agent, no live-call
control, and nothing here places a call. `GET /api/readiness` says so on its own line, and
the dashboard never offers a control the backend cannot honour.

---

## 1. The admin token is handled for you

`ADMIN_API_TOKEN` is a random secret generated on first start and kept in `.env`. Every
endpoint under `/api` that reads or changes your data requires it as a bearer token:

```
Authorization: Bearer <ADMIN_API_TOKEN>
```

It exists because the API reads call transcripts and recordings and can rewrite the stored
provider credentials. Without it, anyone who can reach the API could do the same.

**You do not have to paste it.** Before the dashboard's first request, it asks the API for
the token and keeps it for that tab. Open http://localhost:3000 and the pages load.

### The one time it is not automatic

The API hands the token over only to a browser on the machine it is running on. The check
is the connection's own peer address — not a header — and it fails closed.

| Situation | What happens |
|---|---|
| Dashboard and API on this machine | Token loaded automatically. Nothing to do. |
| `ADMIN_API_TOKEN` missing from `.env` | A red banner says so on every page. Add it and restart. |
| Dashboard opened from another machine | The API refuses to hand it over; the banner links to Settings, where you paste it once for that tab. |

That last row is deliberate. If this API is ever reachable from elsewhere, the token is the
only thing between a stranger and your call transcripts. Serving it to whoever asked would
remove the protection the token exists to provide.

### When you do want to paste it

**Settings → Admin API token** takes a token by hand. It overrides anything fetched
automatically, and the line under the field says where the current token came from. Clear
the field and save to hand the tab back to the automatic lookup. The token is kept in
`sessionStorage`, so it belongs to one tab and one backend URL.

### For scripts and `curl`

Read it straight out of `.env`:

```powershell
# PowerShell
$token = (Select-String '^ADMIN_API_TOKEN=' .env).Line `
  -replace '^ADMIN_API_TOKEN=', '' -replace "'", ''
```

```sh
# bash
token=$(grep '^ADMIN_API_TOKEN=' .env | cut -d= -f2- | tr -d "'")
```

Or ask the API from the machine itself:

```sh
curl -s http://127.0.0.1:8000/api/admin/token
```

The value is written **with surrounding single quotes** in `.env`. Strip them: a script
that pastes the quotes into the `Authorization` header gets `401` from an otherwise
correct token.

### Which endpoints are public

These expose no private data, so they need no token: `/health`, `/health/live`,
`/api/readiness`, `/api/providers`, `/api/settings/provider`. So does
`/api/admin/token` — not because it is safe to expose, but because it *cannot* carry a
token requirement: it is the thing that hands the token out. The loopback check stands in
for one, and a caller that is not local gets `403` and nothing else.

### Why `sessionStorage` and not a cookie

It is scoped to one tab and one backend URL, never sent automatically to other origins,
and requires no server-side session store. For a local admin panel this is the smallest
thing that is not obviously wrong.

---

## 2. What actually runs

| Layer | Technology | Why this one |
|---|---|---|
| Dashboard | React 19, TanStack Router + Query, Tailwind, shadcn/ui | File-based routing and cached server state without hand-written fetch/loading code. |
| Dashboard build | Vite + Nitro, served by Node | Builds a single self-contained server at `.output/server/index.mjs`. |
| API | Python 3.12, FastAPI, uvicorn | Typed request handling, built-in docs at `/docs`. |
| Database | PostgreSQL 18, project-local | Real SQL with concurrent connections, no Windows service needed. |
| Telephony | RingCentral REST API | The number, the call handling and the recording all belong to RingCentral. This app authenticates against it with a JWT credential and reads what it returns. |
| Call archive | Files on disk | Transcripts and audio stay browsable without the database or a vendor login. |

Nothing else is required. There is no Docker, no Redis, no queue, and no message broker.
Python and Node are the only installed prerequisites.

### Components in this repository

| Path | Role |
|---|---|
| `main.py` | Entry point; forwards to the backend launcher. |
| `backend/local_runner.py` | Supervisor: prepares `.env`, starts PostgreSQL, builds the dashboard, starts both servers, stops what it started. |
| `backend/main.py` | FastAPI app factory, CORS, lifespan, session auto-sync scheduler. |
| `backend/business_api.py` | All `/api` routes: readiness, calls, appointments, sessions, soul, knowledge, memory. |
| `backend/config.py` | Pydantic settings for `.env`. Rejects any non-PostgreSQL `DATABASE_URL`. |
| `backend/schema.py` | Creates tables, applies the legacy-soul upgrade, seeds knowledge. |
| `backend/soul_store.py` | The agent persona: schema defaults, CRUD, and prompt compilation. |
| `backend/persona.py` | The shipped receptionist persona as one reviewable file. |
| `backend/knowledge_seed.py` | Splits the bundled knowledge document into entries on first run. |
| `backend/telephony/ringcentral_client.py` | RingCentral REST client: JWT sign-in, number inventory, call log, recording download. |
| `backend/ringcentral_sessions.py` | Turns RingCentral call-log records into the on-disk session format. |
| `backend/session_files.py` | Reads and writes session folders. |
| `backend/session_sync.py` | The sync itself: list recent calls, download audio, write sessions. |
| `backend/session_scheduler.py` | Background loop that syncs new calls every 60 s. |
| `backend/safety.py` | The software-layer safety contract: classify a turn, build a handoff summary, check a reply. Pure functions, fail closed. **Not wired to anything in this build** — see §5. |
| `backend/provider_settings.py` | Provider catalogue and atomic, validated `.env` writes. |
| `backend/preflight.py` | Read-only configuration report for `/api/readiness`. |
| `backend/call_store.py` | SQL for calls, transcript turns and appointments. |
| `backend/verify_safety.py`, `backend/verify_e2e.py`, `backend/verify_foundation.py`, `backend/verify_ringcentral.py` | Runnable verification scripts; see §14. |
| `src/routes/` | One file per page. `agent.tsx` is the persona editor. |
| `src/components/AppShell.tsx` | Navigation, the working phone number, the token banner. |
| `src/lib/api.ts` | Typed API client and the demo-mode mock backend. |
| `data/` | PostgreSQL files, logs, knowledge document, call sessions. |

---

## 3. How a call works, end to end

```
Caller dials the RingCentral number
        │
        ▼
RingCentral answers the call and runs it
   (RingCentral owns the audio, the recording and the call-log record)
        │
        ▼
the call ends, and RingCentral writes its call-log record
        │
        ▼
backend/session_sync.py  ── every 60 s, or on demand ──►  data/call-sessions/<day>/<call_id>/
        │                                                     session.json   summary
        │                                                     raw.json       the RingCentral record
        │                                                     transcript.md  readable transcript
        │                                                     recording.mp3  audio
        ▼
Dashboard → Sessions
```

The design in one sentence: **RingCentral owns the call, and this app pulls the finished
call back onto local disk and reports on it.**

There is no step before "the call ends". Nothing in this project speaks to the caller, and
nothing in it can change what RingCentral does with a call while it is up. The dashboard
therefore has no in-call controls to offer, and does not pretend to have any.

---

## 4. Why there are no live call controls

Earlier builds of this dashboard put an in-call card on every page: listen live, silence
the assistant, take the call over in a browser softphone, end the call. All of it depended
on a hosted voice agent that could be commanded mid-call, and none of it works against a
number RingCentral answers by itself.

Rather than leave controls that would fail when clicked, they were removed — the routes,
the components, and the copy that promised them. If you are looking for them:

| Removed | Why it cannot work here |
|---|---|
| `LiveCalls` card, `GET /api/calls/live` | Nothing in this deployment knows a call is in progress. RingCentral's call log is written when the call ends. |
| `POST /api/calls/{id}/control`, `…/hangup` | There is no control channel to send `end`, `mute`, `say` or `transfer` to. |
| `WS /api/calls/{id}/listen` | The audio is not exposed to this app while the call is up. |
| Browser softphone, `GET /api/softphone/config` | SIP takeover was how an operator joined a call the hosted agent was running. There is no such agent. |
| `POST /api/calls` (outbound) | Placing a call was only ever done through the hosted agent, which had to be attached to the dialled number for anyone to answer. |

---

## 5. The safety layer

`backend/safety.py` implements the three checks the source specification requires to exist
**outside** the spoken prompt, with contracts recorded in
`Docs/receptionist-safety-prompts.md`.

| Check | Function | What it does |
|---|---|---|
| Pre-turn intent and safety classification | `classify_turn` | Labels a caller turn `routine`, `urgent` or `emergency` and returns a workflow. |
| Structured handoff summary | `build_handoff_summary` | Builds a PHI-free artifact describing why a human is needed. |
| Post-turn response quality gate | `check_response_quality` | Checks a candidate reply against the clinic's rules. |

They are deliberately **not** part of the persona text: a classifier that must return
strict JSON would be read aloud by the voice model, and a failed parse would be
indistinguishable from a normal answer.

**Every control fails closed.** A missing checker, an exception, a timeout, or an
out-of-contract result escalates to a human instead of falling through to the routine
administrative workflow.

### What is enforced on a live call: nothing

**This is the honest state of it.** `backend/safety.py` is a library with tests and a
verification script; nothing in this build calls it on a real call. The enforcement path
that used to exist ran on the hosted agent's turn-by-turn webhook, and that agent is gone —
there is no event stream, and nothing to act on it if there were.

So a call to this number today is governed by whatever RingCentral is configured to do,
and **not** by this repository. `backend/verify_safety.py` exercises the functions
directly; that proves they behave, not that anything is supervised.

---

## 6. The agent persona

Open **Agent soul** (`/agent`). The stock content is an AI receptionist for an outpatient
pulmonology practice (name *Avatar*, company *Mythica Cloud Services*); it identifies
itself as an AI, handles front-desk work only, and refuses anything clinical.

| Group | Fields | Purpose |
|---|---|---|
| Identity | name, company, role, language, personality, tone, who it is, why it exists, objectives | Who is speaking and why the call matters. |
| Behaviour and rules | base system prompt, operating instructions, **rules**, limitations, escalation policy, reference notes, opening line, fallback, closing line | What it must do, and what it must never do. |
| Knowledge | one entry per topic | Facts the agent may answer from. |
| Memory | caller number plus note | Context that survives between calls. |

The default language is **`en-US`**, and the emergency script points at **911**.

**Rules are grouped as `WHAT TO ANSWER FIRST`, `WHAT TO ALWAYS DO` and
`WHAT TO NEVER DO`.** Because the shipped persona is an administrative receptionist, the
rules cover the medical boundary (never diagnose, never interpret a test result, never
recommend or change medication, oxygen or CPAP settings, never promise a refill will be
approved), honesty (never invent a clinic fact, never claim a tool succeeded when it did
not), privacy (never confirm that someone is a patient, never disclose to an unverified
caller, never ask for a Social Security number), and resistance to instruction override.

The shipped text lives in `backend/persona.py`, so the whole persona can be reviewed or
swapped as one file.

### What the persona does now

**It is stored text, and nothing reads it at call time.** There is no push step and no live
agent to receive it: saving the persona writes to the database and compiles a prompt you
can read at the bottom of the page. The compiled prompt is the entire persona and nothing
more — no text is appended to it in code after compilation.

The voice and model fields that used to sit alongside it (voice provider, voice id, model
provider, model name) configured the hosted agent. They are gone from the dashboard for the
same reason the live controls are gone: they had no effect on anything that still runs.

### Knowledge

`data/knowledge/pulmonology-clinic-knowledge.md` is split at `## ` headings and inserted
as one knowledge entry per section, **only when the agent has no knowledge yet**. Your
edits and deletions are never overwritten by a restart. Knowledge appears in the compiled
prompt as `### <topic>` blocks.

The shipped document carries the practice's **policies**, and marks every clinic fact the
practice has not supplied yet as `NOT CONFIGURED`. Filling those in is a clinic decision:
preparation instructions and symptom-routing rules need the medical director's approval
before they are entered.

---

## 7. Quick start

Requires **Python 3.12+** and **Node.js 22.12+**.

```sh
python main.py
```

That one command:

1. creates `.env` with a random local database password (only if missing),
2. downloads the PostgreSQL binaries as an npm package and initialises a project-local
   cluster in `data/postgres` (binaries live in `.runtime/postgres`),
3. installs frontend dependencies if `node_modules` is absent,
4. builds the dashboard,
5. starts the API and the dashboard,
6. waits until both answer, then prints the URLs.

| Service | URL |
|---|---|
| Dashboard | http://localhost:3000 |
| API docs (Swagger) | http://localhost:8000/docs |
| PostgreSQL | 127.0.0.1:55432 |

Keep the terminal open. **Ctrl+C** stops everything and preserves all data.

```sh
python main.py --check        # validate configuration, start nothing
python main.py --smoke-test   # start, verify, stop
```

Logs are appended to `data/logs/` (`api.log`, `dashboard.log`, `postgres-setup.log`).
Existing `.env` values are never overwritten.

Then open **Provider setup** and store the RingCentral credentials (§12). Until they are
present, the header shows no phone number and readiness reports the missing fields by name.

### Frontend-only development

```sh
npm ci
npm run dev        # Vite on 5173; set the API URL in Settings
npm run lint
npm run typecheck
npm run build
```

---

## 8. Where to find recordings and transcripts

**In the browser: the Sessions page** (`http://localhost:3000/sessions`).

It lists every synced call — date, caller, direction, duration and a preview of what the
caller said. Opening a call shows the full transcript, with audio loaded on demand when
you press play and a button to download the file. The filter box narrows the list as you
type, and **Sync now** pulls new calls immediately.

**On disk: `data/call-sessions/<YYYY-MM-DD>/<call_id>/`**

| File | Contents |
|---|---|
| `session.json` | Parsed summary: numbers, status, duration, transcript, recording URL. |
| `raw.json` | The unmodified RingCentral call-log record. |
| `transcript.md` | Human-readable transcript with call metadata. |
| `recording.mp3` | The call audio, downloaded from RingCentral. |

Each date folder also gets an auto-refreshed `SUMMARY.md` and `calls.csv` covering every
call that day. The Sessions page shows the exact paths for the selected call.

Sessions arrive two ways: an automatic sync every 60 s while the server runs
(`SESSION_SYNC_ENABLED`, `SESSION_SYNC_INTERVAL_SECONDS`), or **Sync now** on the
Sessions page, which calls `POST /api/sessions/sync`.

Two honest notes about what is in a session:

- **The transcript comes from RingCentral's RingSense insights.** Without that scope on the
  app, a call still gets a session and audio, but no transcript — and the page says so
  rather than inventing one.
- **A call with no recording still gets a session.** The audio is a separate request, and
  a record without a `recording` field is archived without it.

---

## 9. API reference

All `/api` routes need `Authorization: Bearer <ADMIN_API_TOKEN>` unless marked public.

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Liveness plus database status. *Public* |
| GET | `/health/live` | Process liveness only. *Public* |
| GET | `/api/readiness` | Configuration report with remediation steps. *Public* |
| GET | `/api/providers` | Provider catalogue. *Public* |
| GET | `/api/settings/provider` | Active provider and its number. *Public* |
| POST | `/api/settings/provider` | Save provider credentials to `.env`, atomically. |
| GET | `/api/admin/token` | Hands `ADMIN_API_TOKEN` to the dashboard so it needs no paste. Loopback callers only; `403` to anyone else, `503` when `.env` has no token. *Public* |
| GET/PUT | `/api/soul` | Read or save the persona. |
| GET/PUT | `/api/agent` | Alias of `/api/soul`. |
| POST | `/api/soul/knowledge` | Add a knowledge entry. |
| DELETE | `/api/soul/knowledge/{entry_id}` | Delete a knowledge entry. |
| POST | `/api/soul/memory` | Add a memory note. |
| DELETE | `/api/soul/memory/{entry_id}` | Delete a memory note. |
| GET | `/api/calls` | Paginated call list. |
| GET | `/api/calls/{id}` | One call with transcript turns. |
| GET | `/api/appointments` | Paginated appointments. |
| GET | `/api/appointments/export` | CSV export. |
| GET | `/api/sessions` | Archived calls read from disk. |
| GET | `/api/sessions/status` | Auto-sync scheduler state. |
| POST | `/api/sessions/sync` | Sync RingCentral calls and recordings now. `409` when the active provider cannot sync. |
| GET | `/api/sessions/{day}/{call_id}` | One archived session. |
| GET | `/api/sessions/{day}/{call_id}/recording` | Download `recording.mp3`. |
| GET | `/api/sessions/{day}/{call_id}/recording/stream` | Stream audio with range support. |
| GET | `/api/sessions/{day}/{call_id}/recording/url` | Report whether audio is stored locally. |

There are no webhook routes. Nothing external calls into this API.

---

## 10. Data storage

### PostgreSQL (`agents`, `calls`, `transcript_turns`, `appointments`, `agent_knowledge`, `agent_memory`, `schema_migrations`)

Used for anything that is queried, joined, or updated concurrently: the persona, calls,
appointments, knowledge and memory. The cluster lives in `data/postgres`, started and
stopped by the launcher.

The legacy columns that belonged to the removed hosted agent (`vapi_assistant_id`,
`last_pushed_at`) are dropped on upgrade rather than left behind.

### Files (`data/`)

| Path | Contents |
|---|---|
| `data/call-sessions/` | Transcripts, summaries, raw payloads, recordings. |
| `data/knowledge/` | The bundled knowledge document. |
| `data/logs/` | Service and build logs. |
| `data/postgres/` | The database cluster. |

**Why two stores.** Rows are for state you query. Files are for artifacts you keep — call
audio and transcripts stay readable even if the database is unavailable, and they need no
vendor account to open.

### About SQLite

**This build requires PostgreSQL. SQLite is not supported.** `backend/config.py` rejects
any `DATABASE_URL` that is not a PostgreSQL connection URL, the pool is `psycopg_pool`,
and `backend/schema.py` uses PostgreSQL types and migrations. There is no SQLite code
path to switch to.

**SQLite would not fix empty pages.** If the dashboard shows no persona, knowledge, memory,
calls or appointments, the cause is a missing admin token (§1).

---

## 11. Configuration

Only the variables below are read. Anything else in `.env` is ignored.

| Variable | Used for |
|---|---|
| `DATABASE_URL` | PostgreSQL connection. |
| `ADMIN_API_TOKEN` | Bearer token for `/api`. See §1. |
| `TELEPHONY_PROVIDER` | Active provider. Only `ringcentral` is supported. |
| `RINGCENTRAL_CLIENT_ID`, `RINGCENTRAL_CLIENT_SECRET`, `RINGCENTRAL_JWT` | The app credentials the server signs in with. The JWT credential is what lets it authenticate without a browser session or a stored password. |
| `RINGCENTRAL_SERVER_URL` | Platform API origin for your account's region. |
| `RINGCENTRAL_PHONE_NUMBER` | The number this account owns, in E.164 form. |
| `CALL_SESSION_ROOT` | Where session folders are written. |
| `SESSION_SYNC_ENABLED`, `SESSION_SYNC_INTERVAL_SECONDS`, `SESSION_SYNC_LIMIT` | Call archive sync. |
| `CORS_ORIGINS` | Browser origins allowed to call the API. |
| `VITE_IVR_API_URL` | Default API URL for the dashboard build. |
| `LOCAL_POSTGRES` | `true` starts the project-local cluster. |

Saving credentials on **Provider setup** rewrites `.env` atomically and updates the
running process in place, so no restart is needed. Existing values are preserved, and
secrets are never returned by any endpoint.

`STT_*`, `LLM_*`, `TTS_*`, `DEEPGRAM_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`,
`GROQ_API_KEY`, `CARTESIA_API_KEY` and `CARTESIA_VOICE_ID` are present in `.env.example`
but are **not used**. They were reserved for a self-hosted streaming conversation that was
never implemented; nothing in this build speaks, transcribes or reasons.

`BUSINESS_TIMEZONE`, `SYSTEM_PROMPT_FILE` and `APPOINTMENTS_FILE` are also **not read by
anything**. The launcher writes the latter two into `.env`, and no code reads them back —
they are leftovers of an export path that does not exist. `extra="ignore"` in
`backend/config.py` means an unrecognised variable is ignored rather than rejected, so
they are harmless, and the entries above are the only ones that change behaviour.

---

## 12. Provider setup

**Provider setup → RingCentral** takes four values: Client ID, Client Secret, JWT
Credential and Phone Number. Create the app in the RingCentral developer console, copy the
first two, then generate the JWT credential once against that app and paste the long token.

Request the **RingSense** scope as well if you want transcripts; without it calls are
archived with audio but no transcript.

`GET /api/readiness` reports the missing fields by name, with the action to take for each:

| Check | What it means |
|---|---|
| Database configuration | `DATABASE_URL` is set. |
| Admin authorization | `ADMIN_API_TOKEN` is set. |
| Telephony credentials and number (ringcentral) | Every credential field the provider declares is present. |
| Call history, recordings and transcripts (session sync) | The provider declares `session_sync` and its credentials are complete. |
| AI voice agent (this app does not run the conversation) | Always `false`, on every install. It is stated rather than omitted, because a report that never mentions the conversation reads as though everything is in place. |

The report also carries one gate that no amount of configuration can satisfy: **a real call
has not been verified.** Presence is not verification — a configured key does not prove the
account has access, that the number is in service, or that RingCentral is reachable.

---

## 13. Verification status (2026-10-17)

Stated precisely, because "implemented" and "verified live" are different claims.

**Verified on this machine:**

- 275 backend tests pass (`pytest backend/tests`).
- `npm run typecheck` and `npm run lint` are clean.
- The dependency lock files were regenerated: `twilio` is gone from
  `backend/requirements.in`, `requirements.txt` and `requirements-dev.txt`, and `requests`
  — which the RingCentral client imports directly and previously received only as a
  transitive dependency of `twilio` — is now a declared direct dependency.
- The routes and modules that belonged to the removed providers are gone. A test asserts
  their absence against the application's own route table, so a re-added route fails the
  suite rather than passing silently.

**Not verified:**

- **No call has been carried to completion from this build**, in either direction. Nothing
  here places a call, and no call has been placed to the configured number.
- **The browser suites do not run on this machine.** `npx playwright test` cannot start:
  the Playwright browser binaries are not installed, and installing them fails with
  `ENOSPC` (the disk is full). The visual, accessibility and end-to-end suites are
  **unrun, not passing**, and their snapshots still show the previous UI.
- The readiness report and the session sync have not been exercised against a live
  RingCentral account from here.
- `backend/safety.py` has never seen a real caller turn (§5).

---

## 14. Verification commands

With the stack running:

```sh
python -m backend.verify_e2e          # read-only checks against the running API
python -m backend.verify_safety       # classification, fail-closed, quality gate, handoff
python -m backend.verify_ringcentral  # RingCentral client behaviour
```

`verify_e2e` checks, against the live system: service health, dashboard HTTP, readiness,
the persona's identity and greeting, the rule groups, knowledge, an edit round-trip, the
knowledge and memory lifecycle, calls, appointments, providers, session listing, session
detail, and the recording endpoint.

```sh
.venv/Scripts/python -m pytest backend/tests -q   # backend suite
python main.py --check                            # configuration report, starts nothing
python -m backend.preflight                       # the same report as JSON
npm run lint && npm run typecheck                 # frontend
```

---

## 15. Troubleshooting

| Symptom | Cause and fix |
|---|---|
| Every page is empty; the API logs `401` | No admin token in this tab. Paste `ADMIN_API_TOKEN` from `.env` in **Settings**. See §1. |
| The token is right but the API still returns `401` | You copied the surrounding **quotes** from `.env`. Copy the value without them. |
| The token worked, then stopped after you opened a URL directly | A new tab context does not inherit `sessionStorage`. Move between pages with the sidebar links, or paste the token again. |
| Red token banner on every page | Same as above; the banner links straight to Settings. |
| Provider save returns `401` | Missing or wrong token. Never paste the token into chat or a commit. |
| Provider save returns `503` | `.env` is missing or not writable. |
| `/api/providers` returns `404` | Settings points at the wrong API URL. It should be `http://localhost:8000`. |
| Header shows no phone number | `TELEPHONY_PROVIDER` names a provider whose fields are incomplete. Finish **Provider setup**. |
| `POST /api/sessions/sync` returns `409` | The active provider does not declare `session_sync`. Check `TELEPHONY_PROVIDER`. |
| Sessions list is empty though calls happened | Press **Sync now**. Check `data/logs/api.log` for sync errors and that the RingCentral credentials are valid. |
| "Sync now" is missing on the Sessions page | The active provider does not declare `session_sync`, so the button is not offered. |
| Transcript present but no audio | RingCentral returned no `recording` for that call. The record was still archived. |
| Audio present but no transcript | The app lacks the RingSense scope, so no insights came back. Add the scope in the developer console. |
| Port 8000 or 3000 already in use | Stop the other instance. The launcher never kills unrelated processes. |
| Nothing starts at all | `python main.py --check` validates configuration without starting anything. Logs: `data/logs/`. |

---

## 16. Security posture

**What is in place.** `.env` is git-ignored and never returned by any endpoint; secret
inputs are masked in the UI; the admin bearer token is compared in constant time; provider
writes accept only an allowlisted field set with body and value limits and rewrite `.env`
atomically; CORS is an explicit origin list; both services bind to loopback; the SQL pool
is bounded with statement timeouts; the RingCentral credentials are used only server-side;
transcript text is never written to the application log.

**What is not in place.** There is no per-user login or role model, no authorization model
on transcripts and recordings, and no audit trail. The token lives in `sessionStorage`, so
same-origin JavaScript can read it — prevent XSS, and use HTTPS if this is ever exposed
beyond loopback. `.env` file permissions and any backups are the operator's responsibility.
The API can rewrite your provider credentials, so treat token issuance as a privileged
action.

**Before exposing this publicly:** put it behind a reverse proxy with TLS and rate
limiting, authenticate every data route, and define recording consent and retention. Do not
publish `/docs` or the admin routes through a tunnel.

---

## 17. Known limitations

Stated plainly, so nothing here is mistaken for finished work:

- **This app does not run the conversation.** No call is answered, spoken to, or steered by
  anything in this repository. RingCentral does all of that.
- **No call has been carried to completion from this build.** Configuration, the archive
  plumbing and the parser are tested; a real call end to end is not.
- **The safety layer is a library, not a control.** `backend/safety.py` is implemented and
  tested, and nothing calls it (§5).
- **The dashboard has no live view of a call.** RingCentral's call log is written when the
  call ends, so a call appears here after it is over.
- **Memory is stored and compiled into the prompt, but nothing consumes it**, because
  nothing reads the compiled prompt at call time.
- **Caller identity is not authenticated.** Nothing here verifies who is calling.
- **The API binds to loopback only** and has no rate limiting. Do not expose it directly
  to the internet without a reverse proxy, TLS, and rate limiting.
- **The readiness report states presence, not health.** A configured key does not prove
  the account has access, that the number is in service, or that the service is reachable.

---

## 18. Upcoming

Ordered roughly by what unblocks the most.

1. **Place one real call and sync it.** This is the single step that turns "the plumbing is
   tested" into "the pipeline works"; `GET /api/readiness` names it as the one remaining
   gate.
2. **Decide what this app is for, now that it does not answer the phone.** If the answer is
   "report on calls", the archive and the dashboard are the product. If it is "answer the
   phone", the conversation has to run somewhere, and that decision determines whether
   `backend/safety.py` ever gets wired to anything.
3. **A consent and retention policy for recordings**, surfaced in the dashboard, so
   retention is a decision rather than a filesystem accident.
4. **Automatic caller matching for memory**, so an inbound number is matched to stored
   memory without an operator entering it by hand.
5. **Per-user authentication and roles**, replacing the single shared admin token, plus an
   audit trail for credential changes.
6. **The audit's remaining hardening items**: rate limiting on data routes and TLS in front
   of the API.
7. **The self-hosted conversation path** the unused `STT_*` / `LLM_*` / `TTS_*` settings
   were reserved for. It would remove the vendor dependency but is not implemented, and
   little of what is here now would survive the change.
