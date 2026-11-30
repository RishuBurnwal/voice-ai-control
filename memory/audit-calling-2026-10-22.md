# Audit — calling, transcription, recording (2026-10-22)

## What this product actually is

Local Windows dashboard + Pipecat **browser WebRTC** agent (Deepgram STT/TTS, Silero VAD, Groq/Gemini LLM).
It is **not** a PSTN dialer. RingCentral, if configured, stores credentials and **pulls ended-call logs**; it does not let this app place or drive live carrier calls.

## Confirmed gaps

| ID | Issue | Reality |
|---|---|---|
| A1 | “Call anywhere” | No outbound PSTN. `/call` / LiveKit SIP were leftover surfaces. Google/customer-care autodial is **not implemented** and will not be run from this agent (unsolicited robocall). |
| A2 | Live call UX | Real path is `/live` (custom WebRTC → `:7860/api/offer`). `/phone` used to iframe Pipecat `/client/` (wrong UI). Now `/phone` → `/live`. |
| A3 | Transcription | Deepgram Nova-3 on the worker. Saved only if `VOICE_RECORDING_ENABLED` and session archive. Clinic `safe_reply` used to replace every unclassified turn with a human-handoff line (fixed). |
| A4 | Recording | WAV + transcript under `data/call-sessions/` via `VoiceArchive`. Config default was `False` (`.env.example` true). Default now `True`. |
| A5 | LiveKit | User: do not use. SIP poller removed from voice worker startup. Native LiveKit still exists in `main.py` launcher — do not start it for browser calls. Speech stack stays **Deepgram** (current best here; Whisper not wired). |
| A6 | Dashboard empty | Overview hung when API `:8000` / Postgres down. Header hid the line when no DID. Local chip + API timeout added earlier. |
| A7 | Stack | `python main.py` is the supported full start. Partial restarts drop DB/API/voice independently. |

## What was fixed this pass

- Recording default on; `/phone` and `/api/phone/connection` point at `/live`; LiveKit SIP poller not started with the voice worker.
- Prior: audible TTS path, persona not fail-closed to human, audio RMS checker, Overview/API header.

## Not done (honest)

- Outbound call to Google or any public customer-care number.
- Playwright mic/WebRTC E2E against a live Deepgram session (needs headphones + fake devices + running worker).
- Deleting all LiveKit modules from the repo.

## How to verify locally

1. `python main.py`
2. http://127.0.0.1:3000/live — Start calling, allow mic, hear greeting, speak, hang up.
3. Sessions — transcript + recording.wav
4. Optional: `.venv\Scripts\python.exe .monkeycode\check_live_audio.py`
