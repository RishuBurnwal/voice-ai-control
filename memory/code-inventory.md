# CODE INVENTORY

Structural graph: 145 discovered code files; 1575 nodes, 3739 edges (final structural extraction) (2026-10-18).
Not a claim that every file was fully audited. Legacy product inventory: Docs/LEGACY_AUDIT.md.

Implemented rebuild scope:
- main.py, backend/local_runner.py and scripts/: native lifecycle and isolated configuration.
- config/database/schema/sqlite_database/migrations: native storage compatibility and baseline.
- main/logging_config/provider_health: API lifecycle, auth-bound probes, safe operational logs.
- llm_profiles, ModelProfiles.tsx, src/lib/api.ts, settings.tsx: private model configuration.
- voice/local.py: optional Pipecat STT/model/TTS, saved persona and safety gates.
- verify_foundation/verify_voice and backend/tests/: real storage/audio and protocol evidence.
- session_scheduler: count-return contract fix; safety.py: numeric dosage instruction guard.

Existing archive, provider sessions, persona, safety, business API and dashboard contracts are
covered by regression and sampled runtime checks; full production parity remains a later gate.
Existing unrelated edits, deleted legacy files and untracked modules predate rebuild work.
