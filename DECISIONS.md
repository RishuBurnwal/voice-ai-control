# Implementation decisions

- The root `main.py` defaults to local startup because Docker is absent on the
  user's machine. It bootstraps `.venv`, starts real PostgreSQL and the production
  dashboard/API, and supervises their lifetime. Explicit `--docker` retains the
  Compose path; flags follow https://docs.docker.com/reference/cli/docker/compose/up/.
- Local mode creates `.env` exclusively when missing, uses a generated database
  password, and keeps PostgreSQL 18 data in `data/postgres`. It can reuse previously
  downloaded PostgreSQL binaries, but never uses the earlier test database or test
  credentials. Missing binaries are installed under ignored `.runtime/postgres`.
  Existing configuration is never overwritten. External databases are supported
  with `LOCAL_POSTGRES=false`. No migration or deletion occurs when switching modes.

- Preserve the existing dashboard. Use standard Vite plugins and a Nitro Node server.
  The configuration follows https://tanstack.com/start/latest/docs/framework/react/guide/hosting.
- npm is the available frontend package manager; regenerate a package-lock.json
  instead of retaining a stale Bun dependency graph. The Bun release-age guard remains.
- Build backend features sequentially. Unit tests with test doubles do not satisfy
  the requested real database/call verification gates. Do not claim later steps complete.
- Use Python 3.12 and PostgreSQL 17. Manage a bounded Psycopg connection pool through
  FastAPI lifespan. Startup requires a real SQL query; readiness becomes HTTP 503
  during a database outage. Liveness is separate. No schema migration at this stage.
  References: https://fastapi.tiangolo.com/advanced/events/ and
  https://www.psycopg.org/psycopg3/docs/advanced/pool.html.
- Secrets come from .env or its Compose env_file injection. No credentials are
  generated or copied from unrelated projects. Provider variables are documented
  now but not consumed until their respective implementation steps.
- Bind local dashboard/API ports to loopback and keep PostgreSQL private. Public
  HTTPS routing must be configured before telephony integration testing.
- Persist PostgreSQL and future appointment exports in named volumes. Never remove
  those volumes or overwrite an existing appointment workbook during setup.
- Step 2 is a deliberately enabled, time-limited audio echo test, not an AI agent.
  Use Twilio's official SDK to validate webhook signatures and construct TwiML.
  Validate signed WebSocket upgrades against the configured external origin,
  including the documented trailing-slash variation. Accept HTTPS-handshake and
  WSS canonical forms for the same fixed origin; never trust request Host headers.
  See https://www.twilio.com/docs/usage/security and
  https://www.twilio.com/docs/voice/media-streams/websocket-messages.
- Bind each stream to a short-lived, single-use token issued by a signed inbound
  webhook; validate account, call, stream identity, and 8kHz mono mu-law format.
  Keep this temporary audio-test state in one server worker; distributed workers
  and durable call storage belong to later steps. Bound pending calls, connections,
  message sizes, and test duration. No audio, credentials, or caller numbers in logs.
- Twilio outbound, transfer, and end-call REST operations remain future work; only
  their shared protocol contract is declared. No paid provider API call was made.
