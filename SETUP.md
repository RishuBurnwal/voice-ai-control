# Setup

## Current implementation status

The frontend and FastAPI/PostgreSQL foundation are implemented. Twilio inbound
audio echo is implemented and locally tested, awaiting a real incoming call.
The AI pipeline, transfers, additional providers, call persistence, Excel export,
and dashboard business API endpoints are not implemented yet. See PROGRESS.md.
The existing dashboard's demo mode is only sample data.

## Local Windows startup (no Docker)

With Python 3.12 and Node.js 22.12 or newer installed, run `python main.py`.
The launcher uses `.venv`, installs missing dependencies, builds the production
dashboard, and starts PostgreSQL and both servers on loopback addresses.
It creates `.env` only if absent, generating a random password and configuring
`DATABASE_URL` for `127.0.0.1:55432/ivr` with `LOCAL_POSTGRES=true`.
The PostgreSQL 18 binaries are project-local; no Windows service is installed.

Open http://localhost:3000. Keep the terminal open; Ctrl+C stops the services that
this run started. Existing `.env` settings and database files are preserved.
PostgreSQL data lives in `data/postgres`; service/build logs live in `data/logs`.
Local appointment output is configured as `data/appointments.xlsx` for the future
booking feature. Back up `.env` with the database; do not regenerate credentials
for an existing database. No provider credentials are generated.

An existing `.env` is used unchanged. To use your own PostgreSQL instance, set
`LOCAL_POSTGRES=false` and supply its `DATABASE_URL`. If an existing `.env` still
points to Docker's `db` hostname, configure a reachable PostgreSQL URL or use the
Docker mode below. Local startup does not silently switch existing databases.

`python main.py --check` checks prerequisites without starting services.
`python main.py --smoke-test` starts the local stack, verifies real database/API
and dashboard readiness, then stops it while preserving the data.
Ports 3000, 8000, and (for managed PostgreSQL) 55432 must be available.

## Docker configuration and startup

Install Docker with Docker Compose v2 (Docker Desktop with Linux containers on Windows).
Copy `.env.example` to `.env` without overwriting an existing configuration.
Set `POSTGRES_PASSWORD` and the matching password in `DATABASE_URL`; URL-encode any
special characters in the URL password. Inside Compose the database hostname is `db`.
Adjust `CORS_ORIGINS` and `VITE_IVR_API_URL` for your dashboard/API addresses.
Never put provider secrets in variables prefixed with `VITE_`.

From the project root:

```sh
docker compose up -d
docker compose ps
curl http://localhost:8000/health
```

Alternatively, run `python main.py --docker` to check prerequisites, build the images,
and wait for the full configured stack to start. `python main.py --docker --check` only
checks prerequisites and Compose configuration; it does not start services or
verify database connectivity. The launcher also works when invoked by absolute
path from another working directory.

If switching from local mode, set `.env` DATABASE_URL to use `db:5432` and matching
POSTGRES_USER/POSTGRES_PASSWORD/POSTGRES_DB values. Docker uses a separate named
database volume; it does not migrate `data/postgres` automatically.

Open http://localhost:3000 for the dashboard and http://localhost:8000/docs for
the implemented API documentation. `/health` must return
`{"status":"ok","database":"connected"}`. The foundation deliberately fails
startup if it cannot connect to PostgreSQL. Check `docker compose logs api db`.
After changing frontend build variables, use `docker compose up -d --build`.

## Verification

With the Compose stack running:

```sh
docker compose exec api python -m backend.verify_foundation
```

This checks PostgreSQL writes/reads in a rolled-back temporary table and starts
a separate Uvicorn process to check readiness over real HTTP. It never modifies
permanent application data.

For local Python development, use Python 3.12 and a real PostgreSQL instance:

```sh
python -m venv .venv
# Activate .venv using your shell's activation command.
python -m pip install -r backend/requirements-dev.txt
python -m pytest backend/tests -q
python -m backend.verify_foundation
python -m uvicorn backend.main:create_app --factory --port 8000
```

For local execution, change `.env` DATABASE_URL to the actual PostgreSQL hostname
(usually `127.0.0.1`), port, database, and credentials. The Compose database has no
published host port by default.

Frontend checks: `npm ci`, `npm run typecheck`, and `npm run build`.

## Verify a real Twilio audio call (step 2)

1. In `.env`, set `TELEPHONY_PROVIDER=twilio`, the account SID, auth token, and
   voice-enabled phone number in E.164 format. Set `TWILIO_AUDIO_TEST_MODE=true`.
2. Route a public HTTPS/WSS origin to local API port 8000 using your HTTPS reverse
   proxy or tunnel. It must preserve `/webhooks/twilio/*` paths and WebSocket upgrades.
   Keep the dashboard, API docs, and health routes private. Set `PUBLIC_BASE_URL`
   to that exact public HTTPS origin, without a path or query string.
3. Apply `.env` changes with `docker compose up -d --build`. The API uses one worker
   because the diagnostic stream tokens are held in memory.
4. In your Twilio phone number's voice settings, set the incoming-call webhook to
   `https://YOUR-HOST/webhooks/twilio/voice`, method **POST**. No TwiML App is needed.
5. Call that number yourself. You should hear an audio-test announcement. Speak;
   you should hear your own voice echoed back. This verifies audio in both
   directions; it does not yet run speech recognition or an LLM.
6. End the call. Check `docker compose logs api` for the matching call ID and
   `echoed_frames` greater than zero. Confirm the caller actually heard the audio,
   and record the call SID, timestamp, and result in `PROGRESS.md` (no secrets).

The test ends after 60 seconds by default; tune `AUDIO_TEST_DURATION_SECONDS`
between 10 and 300. Switch test mode off after verification. Unexpected stream
closure proceeds to a goodbye message and hangup rather than leaving a silent call.
Do not route normal business calls here until the AI features are implemented.

Both webhooks and WebSocket upgrades require `X-Twilio-Signature`. Unsigned curl
requests fail intentionally. A 403 from a real call usually means the configured
public origin or auth token does not match. Check Twilio's call debugger and your
proxy's WebSocket support; do not disable signature validation to fix routing.

The example environment also lists Plivo, Exotel, Vonage, Deepgram, Cartesia,
OpenAI, Anthropic, and Groq fields for subsequent features. Fill only providers
you intend to use, locally in `.env`; do not send secrets in chat.

The attached build order requires a successful real Twilio audio call before the
STT/LLM/TTS implementation begins. Mocked protocol tests cannot satisfy that gate.

## Data locations

PostgreSQL files persist in the Compose `postgres_data` volume. Future appointment
exports will live at `/app/data/appointments.xlsx` in `appointment_data`.
Call tables and Excel output are not created by the current foundation.
Keep these volumes when restarting; `docker compose down` preserves them.
Never use `docker compose down -v` on a stack containing call or appointment data.
