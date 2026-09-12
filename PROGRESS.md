# Verification progress

## Local startup fix — verified (2026-09-12)

- `python main.py` now starts locally without Docker. `--docker` retains the
  original Compose launcher. The local path prepares dependencies and a production
  dashboard build, starts the API and real PostgreSQL, checks readiness, and
  supervises child processes. Ctrl+C preserves data and stops owned services.
- Created the missing private `.env` with a generated database password and a
  loopback DATABASE_URL. Provider credentials remain empty. The managed PostgreSQL
  18 cluster is persistent in `data/postgres`; no Windows service was installed.
- Verified initial database creation and subsequent reuse of the existing cluster.
- `python main.py --smoke-test`: passed against the final production dashboard
  build, real PostgreSQL, HTTP API health, and dashboard HTTP readiness. All test
  services stopped afterward; PostgreSQL reported clean shutdown.
- `.venv/Scripts/python.exe -m pytest backend/tests -q`: 40 passed. Added coverage
  for local routing, new configuration, preserving credentials/data, occupied
  ports, and failing startup when a child service exits.
- Local startup is no longer blocked by Docker/.env. The real Twilio-call gate
  and subsequent AI/backend features remain pending.

## Initial Docker launcher — verified (2026-09-12)

- Added `main.py`: checks Docker, Compose, engine availability, and `.env`;
  builds and starts all three services using the existing Compose configuration.
  Waits for Compose readiness before printing the application URLs. Uses the
  project directory regardless of where the command is invoked.
- `python main.py --check`: correctly reported missing Docker and `.env` on this
  machine, exited with status 1, and did not change configuration or start services.
- `.venv/Scripts/python.exe -m pytest backend/tests/test_launcher.py -q`:
  9 passed, covering prerequisite failures, check-only mode, working directory,
  startup failure, timeout/OS errors, and private preflight output handling.
- Actual Compose startup remains unverified because Docker and `.env` are absent.
  This launcher does not complete the pending AI/call feature verification gates.

## Standalone frontend — verified (2026-09-12)

- Uses direct Vite/TanStack/React/Tailwind/Nitro plugins and local error logging.
- Regenerated dependencies in package-lock.json. No Git repository is present in
  this directory; no commit, remote, or published history was changed.
- `npm run build`: passed (client, SSR, Node server).
- `npm run typecheck`: passed.
- `npm run lint`: passed with 8 existing warnings, no errors. Fixed existing
  formatting errors and excluded Python/test-runtime directories from ESLint.
- Started the production server and fetched `/`: HTTP 200, correct page title,
  application metadata only and no favicon reference in the returned HTML.

## Step 1 — foundation verified (2026-09-12)

- Implemented FastAPI application factory, PostgreSQL pool, startup SQL check,
  readiness/liveness endpoints, explicit CORS, environment template, Dockerfiles,
  Compose services with persistent volumes, and setup documentation.
- `.venv/Scripts/python.exe -m pytest backend/tests -q`: 7 passed.
  Checks cover successful startup, readiness failure without leaking secrets,
  pool cleanup on startup failure, CORS, and invalid/missing DB configuration.
- `python -m backend.verify_foundation`: passed against real PostgreSQL 18.4
  supplied by a project-local test runtime. Verified transactional SQL
  write/read/rollback, Uvicorn startup, and HTTP 200 with database connected.
- Test database was isolated, bound to loopback, protected by a random password,
  and stopped after verification. No existing database or records were touched.
- Local runtime log: `.local-test/foundation-verification.log` (ignored).
- Compose runtime is unverified: Docker/WSL are not installed on this machine.
  Compose targets PostgreSQL 17; local SQL/API verification used PostgreSQL 18.4.

## Step 2 — implemented; real-call gate blocked (2026-09-12)

- Added signed Twilio inbound webhook and bidirectional mu-law audio echo over
  WebSocket. Requires explicit audio-test mode, configured account/number/token,
  and a public HTTPS origin. Test duration defaults to 60 seconds.
- Added single-use expiring stream tokens, identity/codec checks, bounded messages
  and connections, malformed input rejection, and call/frame-count logging.
- `.venv/Scripts/python.exe -m pytest backend/tests -q`: 24 passed (7 foundation
  tests plus 17 Twilio protocol cases). Includes byte-for-byte echo, rejected
  tampered/unsigned requests, wrong account/call/codec, expired/replayed token,
  invalid base64, oversized webhook, capacity limits, and disabled configuration.
- These are local protocol simulations with synthetic credentials, not live calls.
- Re-ran the real PostgreSQL/HTTP foundation check after adding the Twilio router
  and production logging configuration: passed. The test database stopped cleanly.
- Actual incoming call verification is blocked: no Twilio credentials,
  voice number, or public HTTPS/WSS endpoint is configured. SETUP.md provides
  exact steps to complete it. No paid call was placed, no provider settings changed.
- Per the required build order, do not implement step 3 until a real incoming
  call confirms audio both ways. The remaining backend is not complete.

## Steps 3–10 — pending

AI voice pipeline, context, transfer, additional providers, permanent call/chat
recording, extraction/Excel booking, business API endpoints, final real-call tests.
