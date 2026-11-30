## Integrated phone/persona checkpoint - 2026-10-18
This checkpoint supersedes earlier statements about optional worker startup, pending LiveKit,
and unchanged root profile configuration. The original full master feature list remains unfinished.

- `python main.py` starts API, built dashboard, Pipecat voice worker and pinned native LiveKit
  (or configured external LiveKit), retaining existing database settings and data.
- `/phone` works without a number: dashboard embeds the final voice origin with microphone
  permission; API loopback `/phone` redirects to the direct client. Remote access is restricted.
- AI Persona combines one master prompt, editable rules, company profile/document knowledge and
  enabled memory. Structured mode remains available. Uploads preserve unsaved form edits.
- New calls load saved persona/profiles. Bounded relevant excerpts inform answers; anonymous
  browser calls exclude caller-specific private memory. No automatic conversation-memory claim.
- Native LiveKit1.13.10 ran on Windows; real browser room/audio/disconnect verified. SIP trunk,
  dispatch, consent/allowlist outbound dial and hangup endpoints implemented with official SDK.
  SDK protobuf tests are not evidence of a real carrier call; that remains unverified.
- Supplied temporary model keys now configured in private root .env profiles (Groq primary,
  Gemini fallback, NVIDIA unselected), retaining database configuration. Ignored isolated fixtures
  used for tests; no credentials committed. Historical provider observations are not new errors.
- Exact live answers: uploaded company warranty24 months and shared memory code BLUEBIRD on
  both SmallWebRTC and LiveKit, using synthetic WAV input and real Deepgram/Groq services.
- Backend319 passed/3 dependency warnings; frontend typecheck/lint passed; production build
  succeeded;7 Chromium regressions passed. Evidence: backend-integrated-final.txt,
  frontend-typecheck-integrated.txt, frontend-lint-integrated.txt, browser-integrated-regression.txt,
  fullapp-launcher.txt, fullapp-browser.json, livekit-fullapp-browser.json,
  phone-persona-live.png, livekit-persona-live.png, integrated-settings-health.json.
- Operating/setup/model/number-connection instructions: [README](../README.md).
- Still unverified: actual microphone/hardware, real carrier inbound/outbound, production load,
  offline STT/TTS failover, recording, supervisor/transfer and complete master-feature parity.

---

Historical design/checkpoint details follow; the integrated checkpoint above takes precedence.

﻿# Stack and documentation (2026-10-18)

Implemented backend locks: backend/requirements.txt and requirements-dev.txt.
Python 3.12.13 standalone verified; system Python 3.15 is not the project runtime.
Node v24.22.0; npm.cmd (PowerShell execution policy blocks npm.ps1).
SQLAlchemy 2.0.55 and Alembic 1.20.0 installed for the SQLite foundation.

| Component | Official reference | State |
|---|---|---|
| SQLAlchemy SQLite | https://docs.sqlalchemy.org/en/20/dialects/sqlite.html | foundation implementation |
| Alembic | https://alembic.sqlalchemy.org/en/latest/api/runtime.html | foundation implementation |
| Pipecat 1.12.0 | https://docs.pipecat.ai/llms.txt | optional native worker; requirements-voice.txt lock |
| Moonshine | https://docs.pipecat.ai/api-reference/server/services/stt/moonshine.md | pending component gate |
| Deepgram | https://docs.pipecat.ai/api-reference/server/services/stt/deepgram.md | actual REST health + streaming synthetic audio verified |
| Dograh | https://docs.dograh.com/deployment/docker.md | native integration unverified; provisional Mode C |

Do not copy old Pipecat imports blindly: current docs include a 1.0 migration guide.
LiveKit/telephony/Google API versions must be researched and pinned at their own sequential gate.
ffmpeg/ffprobe/lk not on PATH at preflight. LiveKit Cloud avoids a local server requirement;
no cloud account, tunnel, model download or phone call has been provisioned by this audit.

Model protocol references checked for explicit request bodies and authentication:
- https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create
- https://developers.openai.com/api/reference/resources/responses/methods/create
- https://platform.claude.com/docs/en/build-with-claude/adaptive-thinking
- https://ai.google.dev/gemini-api/docs/openai
- https://docs.api.nvidia.com/nim/reference/llm-apis

HTTP adapters use requests (existing locked dependency). Profiles declare their own model ID,
context/output limits and thinking effort; these are not a verified vendor capability catalog.
Anthropic adaptive thinking requires a compatible model. Default effort omits thinking options.
Moonshine/Kokoro/LiveKit still need their own ordered implementation and native runtime checks.

## Integrated pinned components and references
- Pipecat1.12.0, livekit-api1.2.2, livekit RTC1.1.21: requirements-voice.txt.
- LiveKit server1.13.10 Windows amd64/arm64: official GitHub release, SHA256 pinned in
  backend/native_livekit.py; executable version and real room verified.
- PDF extraction pypdf6.21.1; DOCX uses stdlib ZIP/XML with expansion/DTD limits.
- https://github.com/livekit/livekit/releases/tag/v1.13.10
- https://docs.livekit.io/telephony/start/sip-trunk-setup/
- https://console.groq.com/docs/model/qwen/qwen3.8-27b
Voice profile explicitly uses documented reasoning_effort=none and1024 output for dialogue.
