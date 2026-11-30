"""In-memory stand-in for a psycopg connection pool.

Only implements the statements `backend.soul_store` issues, so soul CRUD can be
exercised without a live PostgreSQL instance.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

AGENT_COLUMNS = (
    "prompt_mode",
    "id",
    "name",
    "company_name",
    "role",
    "language",
    "personality",
    "system_prompt",
    "greeting",
    "instructions",
    "objectives",
    "fallback_message",
    "closing_message",
    "voice_provider",
    "voice_id",
    "llm_provider",
    "llm_model",
    "temperature",
    "max_duration_seconds",
    "identity_statement",
    "purpose",
    "tone",
    "rules",
    "limitations",
    "escalation_policy",
    "knowledge_notes",
    "memory_enabled",
    "updated_at",
)


class FakeCursor:
    def __init__(self, rows: list[tuple] | None = None, description: list[Any] | None = None):
        self._rows = list(rows or [])
        self.description = description or []
        self.rowcount = len(self._rows)

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows)


class FakeConnection:
    def __init__(self, pool: "FakePool"):
        self.pool = pool

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, sql: str, params: tuple = ()):  # noqa: C901 - small dispatcher
        pool = self.pool
        text = " ".join(sql.split())

        if text.startswith("SELECT * FROM agents"):
            agent = pool.agents.get(params[0])
            if not agent:
                return FakeCursor()
            return FakeCursor(
                [tuple(agent.get(column) for column in AGENT_COLUMNS)],
                [type("C", (), {"name": column})() for column in AGENT_COLUMNS],
            )

        if text.startswith("UPDATE agents SET"):
            assignments = re.findall(r"(\w+) = %s", text)
            agent_id = params[-1]
            agent = pool.agents.setdefault(agent_id, {"id": agent_id})
            for index, column in enumerate(assignments):
                agent[column] = params[index]
            if "last_pushed_at = NOW()" in text:
                agent["last_pushed_at"] = datetime.now(timezone.utc)
            return FakeCursor()

        if text.startswith("SELECT COUNT(*) FROM agent_knowledge"):
            count = sum(1 for entry in pool.knowledge if entry["agent_id"] == params[0])
            return FakeCursor([(count,)])

        if text.startswith("SELECT id, topic, content FROM agent_knowledge"):
            rows = [
                (entry["id"], entry["topic"], entry["content"])
                for entry in pool.knowledge
                if entry["agent_id"] == params[0]
            ]
            return FakeCursor(rows)

        if text.startswith("INSERT INTO agent_knowledge"):
            pool.knowledge.append(
                {"id": params[0], "agent_id": params[1], "topic": params[2], "content": params[3]}
            )
            return FakeCursor()

        if text.startswith("DELETE FROM agent_knowledge"):
            entry_id, agent_id = params
            before = len(pool.knowledge)
            pool.knowledge = [
                entry
                for entry in pool.knowledge
                if not (entry["id"] == entry_id and entry["agent_id"] == agent_id)
            ]
            removed = before != len(pool.knowledge)
            return FakeCursor([(entry_id,)] if removed else [])

        if text.startswith("SELECT id, caller_number, note, created_at FROM agent_memory"):
            rows = [
                (entry["id"], entry["caller_number"], entry["note"], entry["created_at"])
                for entry in pool.memory
                if entry["agent_id"] == params[0]
            ]
            return FakeCursor(rows)

        if text.startswith("INSERT INTO agent_memory"):
            pool.memory.append(
                {
                    "id": params[0],
                    "agent_id": params[1],
                    "caller_number": params[2],
                    "note": params[3],
                    "created_at": datetime.now(timezone.utc),
                }
            )
            return FakeCursor()

        if text.startswith("DELETE FROM agent_memory"):
            entry_id, agent_id = params
            before = len(pool.memory)
            pool.memory = [
                entry
                for entry in pool.memory
                if not (entry["id"] == entry_id and entry["agent_id"] == agent_id)
            ]
            removed = before != len(pool.memory)
            return FakeCursor([(entry_id,)] if removed else [])

        if text.startswith("SELECT id, status, from_number, to_number FROM calls WHERE provider"):
            # The provider is inlined as a literal in the guard's SQL.
            provider_call_id = params[0]
            for call in pool.calls:
                if call["provider"] == "voipms" and call["provider_call_id"] == provider_call_id:
                    return FakeCursor(
                        [
                            (
                                call["id"],
                                call.get("status"),
                                call.get("from_number"),
                                call.get("to_number"),
                            )
                        ]
                    )
            return FakeCursor()

        if text.startswith("UPDATE calls SET"):
            # Only `_reconcile_call` updates a stored call, so the parameter order is its
            # own; every later report is applied without blanking a known value.
            (
                status,
                outcome,
                from_number,
                to_number,
                started_at,
                ended_at,
                duration,
                termination_reason,
                call_id,
            ) = params
            for call in pool.calls:
                if call["id"] != call_id:
                    continue
                if status:
                    call["status"] = status
                if outcome:
                    call["outcome"] = outcome
                if from_number:
                    call["from_number"] = from_number
                if to_number:
                    call["to_number"] = to_number
                if started_at and not call.get("started_at"):
                    call["started_at"] = started_at
                if ended_at:
                    call["ended_at"] = ended_at
                if duration is not None:
                    call["duration"] = max(int(call.get("duration") or 0), int(duration))
                if termination_reason:
                    call["termination_reason"] = termination_reason
                return FakeCursor()
            return FakeCursor()

        if text.startswith("SELECT 1 FROM transcript_turns WHERE call_id"):
            call_id = params[0]
            found = any(turn["call_id"] == call_id for turn in pool.turns)
            return FakeCursor([(1,)] if found else [])

        if text.startswith("INSERT INTO calls"):
            columns = re.search(r"INSERT INTO calls \(([^)]*)\)", text).group(1)
            names = [name.strip() for name in columns.split(",")]
            pool.calls.append(dict(zip(names, params, strict=True)))
            return FakeCursor()

        if text.startswith("INSERT INTO transcript_turns"):
            call_id, speaker, text_value = params
            pool.turns.append({"call_id": call_id, "speaker": speaker, "text": text_value})
            return FakeCursor()

        raise AssertionError(f"FakePool does not implement: {text[:80]}")


class FakePool:
    def __init__(self, agent: dict[str, Any] | None = None):
        seed = {column: "" for column in AGENT_COLUMNS}
        seed.update(
            {
                "id": "default",
                "prompt_mode": "structured",
                "name": "Test agent",
                "company_name": "Test Co",
                "role": "receptionist",
                "language": "en-US",
                "personality": "calm",
                "system_prompt": "Base instructions.",
                "greeting": "Hello.",
                "instructions": "Collect details.",
                "objectives": "Book appointments.",
                "fallback_message": "Please repeat that.",
                "closing_message": "Goodbye.",
                "temperature": 0.4,
                "max_duration_seconds": 600,
                "memory_enabled": True,
                "updated_at": datetime.now(timezone.utc),
            }
        )
        if agent:
            seed.update(agent)
        self.agents: dict[str, dict[str, Any]] = {"default": seed}
        self.knowledge: list[dict[str, Any]] = []
        self.memory: list[dict[str, Any]] = []
        self.calls: list[dict[str, Any]] = []
        self.turns: list[dict[str, Any]] = []

    def connection(self):
        return FakeConnection(self)
