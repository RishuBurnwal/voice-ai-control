# Legacy audit — 2026-10-18

Scope: current dirty worktree, not only HEAD. Existing changes are user-owned. Snapshot tag
protects committed HEAD only; it is not a backup of the dirty worktree. No data deletion or
legacy removal is permitted until feature parity is verified.

## Feature inventory

| Feature | Implementation | Real verification path |
|---|---|---|
| Overview and call history | src/routes/index.tsx, calls.index.tsx; call_store.list_calls | GET /api/calls; pagination |
| Call detail and transcript | calls.$callId.tsx; call_store.get_call | GET /api/calls/{id}; missing ID 404 |
| Appointment list/export | appointments.tsx; business_api | GET /api/appointments; export CSV |
| Provider selection/credential save | setup.tsx, settings.tsx; provider_settings | catalogue, authenticated atomic save, restart |
| Agent persona/knowledge/memory | agent.tsx; soul_store, persona, knowledge_seed | authenticated CRUD; prompt contains saved changes |
| Date-wise archive/transcripts | sessions.tsx; session_files, session_sync | GET /api/sessions and session detail |
| Recording playback/download | sessions.tsx; business_api.range_response | authenticated audio GET, byte ranges |
| Automatic provider archive sync | session_scheduler, ringcentral_client | run scheduler tick with provider adapter |
| Native launcher | main.py -> backend.local_runner | --check and isolated HTTP smoke |
| Configuration/readiness | config, preflight | missing credentials stay explicit; no network health claim |
| Demo mode | src/lib/api.ts | browser localStorage demo data; no live calls |
| Software safety rules | safety.py | verify_safety + unit tests; currently no media integration |

## UI to backend contract

All private routes require Authorization: Bearer ADMIN_API_TOKEN. Shapes remain stable.

| Method/path | Request | Response |
|---|---|---|
| GET /api/admin/token | loopback peer only | token, source; remote 403; unconfigured 503 |
| GET /api/providers | none | provider array with id/name/fields/capabilities |
| GET /api/settings/provider | none | provider, phone_number (nullable) |
| POST /api/settings/provider | provider, credentials object | ok, provider |
| GET /api/readiness | none | checks, remediation, configuration_only, live_call_verified, capabilities |
| GET /api/calls?page=N | page | items, page, total_pages, total |
| GET /api/calls/{id} | none | call fields plus transcript [{speaker,text,at}] |
| GET /api/appointments?page=N | page | items, page, total_pages, total |
| GET /api/appointments/export | none | CSV attachment |
| GET /api/agent and /api/soul | none | soul fields, knowledge, memory, compiled_prompt |
| PUT /api/agent and /api/soul | partial soul | updated soul with compiled_prompt |
| POST /api/soul/knowledge | topic, content | entry, soul |
| DELETE /api/soul/knowledge/{id} | none | soul |
| POST /api/soul/memory | note, caller_number | entry, soul |
| DELETE /api/soul/memory/{id} | none | soul |
| GET /api/sessions | none | items, total |
| GET /api/sessions/status | none | enabled/running/interval/last_run/last_result/last_synced/run_count |
| POST /api/sessions/sync?limit=N | none | synced, recordings_downloaded, root and sync result fields |
| GET /api/sessions/{day}/{id} | none | session.json object |
| GET /api/sessions/{day}/{id}/recording | none | audio/mpeg attachment |
| GET /api/sessions/{day}/{id}/recording/stream | optional Range | audio/mpeg; 206 for supported range |
| GET /api/sessions/{day}/{id}/recording/url | none | stored_locally, provider_url_present, hint |
| GET /health and /health/live | none | database readiness / process liveness |

No current UI WebSocket contract exists. New streaming routes must be additive.

## Data and environment

PostgreSQL currently stores agents, calls, transcript_turns, appointments, agent_knowledge,
agent_memory, schema_migrations. data/call-sessions contains private JSON/text/audio archives;
data/knowledge contains local seed documents. Preserve these and .env unchanged.
SQLite must be opt-in for an existing configured installation; default it only on new installs.
No automatic PostgreSQL-to-SQLite migration or destructive schema cleanup.

Root dependencies: FastAPI, Pydantic settings, psycopg, requests; frontend React/TanStack/Vite.
Python tests use fake pools extensively: passing them does not establish real SQL compatibility.
Baseline: 275 passed, 2 dependency warnings (memory/evidence/baseline-tests.txt).

## Replacement candidates

Local PostgreSQL bootstrap becomes optional. Docker assets are legacy-only and must not be
required by new setup. Provider archive stays until parity. No Pipecat pipeline, LiveKit/SIP,
outbound API, egress, live supervisor or Calendar integration is implemented in the current tree.
Their absence is a requirement gap, not proof of a regression.
