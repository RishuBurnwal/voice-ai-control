"""PostgreSQL persistence for calls, transcripts, appointments, and agent config."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

TERMINAL = frozenset({"completed", "failed", "busy", "no-answer", "cancelled", "transferred", "dropped"})


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _safe_ts(value: Any) -> str | None:
    if not value:
        return None
    text = str(value).strip()
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.year < 1970 or parsed.year > 2100:
        return None
    return parsed.isoformat()


def new_correlation_id() -> str:
    stamp = _now().strftime("%Y")
    return f"CALL-{stamp}-{uuid4().hex[:6].upper()}"


def get_agent(pool, agent_id: str = "default") -> dict[str, Any] | None:
    with pool.connection() as connection:
        cursor = connection.execute("SELECT * FROM agents WHERE id = %s", (agent_id,))
        row = cursor.fetchone()
        if not row:
            return None
        names = [col.name for col in cursor.description]
        return dict(zip(names, row, strict=True))


def save_agent(pool, payload: dict[str, Any], agent_id: str = "default") -> dict[str, Any]:
    allowed = {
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
    }
    updates = {key: payload[key] for key in allowed if key in payload}
    if not updates:
        agent = get_agent(pool, agent_id)
        if not agent:
            raise KeyError(agent_id)
        return agent
    assignments = ", ".join(f"{key} = %s" for key in updates)
    values = list(updates.values()) + [agent_id]
    with pool.connection() as connection:
        connection.execute(
            f"UPDATE agents SET {assignments}, updated_at = NOW() WHERE id = %s",
            values,
        )
    agent = get_agent(pool, agent_id)
    if not agent:
        raise KeyError(agent_id)
    return agent


# Provider message roles mapped onto the speaker labels the dashboard renders.
MESSAGE_SPEAKERS = {"user": "caller", "assistant": "ai", "bot": "ai"}

# A provider reports these while the call is still up; anything else is terminal. Only a
# terminal report may overwrite the outcome of a call that was stored while it was live.
LIVE_STATUSES = {"queued", "ringing", "in-progress", "forwarding", "scheduled"}


def outcome_for(ended_reason: str) -> str:
    """Reduce a provider's ended reason to the dashboard's outcome vocabulary."""
    reason = (ended_reason or "").lower()
    if "error" in reason or "failed" in reason:
        return "dropped"
    if "disconnect" in reason:
        return "disconnected"
    if "no-answer" in reason or "unanswered" in reason or "no_answer" in reason:
        return "unanswered"
    if "transfer" in reason or "forward" in reason:
        return "transferred"
    return "completed"


def session_turns(session: dict[str, Any]) -> list[tuple[str, str, str | None]]:
    """Extract (speaker, text, timestamp) turns from a synced provider session."""
    turns: list[tuple[str, str, str | None]] = []
    for message in session.get("messages") or []:
        if not isinstance(message, dict):
            continue
        speaker = MESSAGE_SPEAKERS.get(str(message.get("role") or "").lower())
        if speaker is None:
            continue
        text = str(message.get("message") or message.get("content") or "").strip()
        stamp = message.get("timestamp") or message.get("time") or message.get("at")
        if text:
            turns.append((speaker, text, _safe_ts(stamp)))
    return turns


def _reconcile_call(
    connection, row: tuple, session: dict[str, Any], status: str, ended_reason: str
) -> None:
    """Write the provider's latest view of a call that is already stored.

    A call first seen while it was still up is stored as `in-progress` with no ended time,
    no duration and no transcript. The provider keeps reporting the call after it ends,
    and that later report is the only place those fields ever appear, so ignoring it leaves
    the row `in-progress` for good and the Calls page showing a call that never finished.

    Every field is written defensively: a later report that omits a value never blanks one
    that was already known, and the transcript is only filled in when none is stored, so
    repeated syncs stay idempotent.
    """
    call_id, stored_status, stored_from, stored_to = row

    def prefer(stored: Any, incoming: Any) -> Any:
        """Keep what is known unless the stored value is missing or was never resolved."""
        incoming = str(incoming or "").strip()
        if incoming and str(stored or "").strip() in ("", "unknown"):
            return incoming
        return stored

    connection.execute(
        """
        UPDATE calls SET
            status = COALESCE(NULLIF(%s, ''), status),
            outcome = COALESCE(%s, outcome),
            from_number = %s,
            to_number = %s,
            started_at = COALESCE(started_at, %s::timestamptz),
            ended_at = COALESCE(%s::timestamptz, ended_at),
            duration = GREATEST(duration, %s),
            termination_reason = COALESCE(NULLIF(%s, ''), termination_reason)
        WHERE id = %s
        """,
        (
            status,
            outcome_for(ended_reason) if ended_reason and status not in LIVE_STATUSES else None,
            prefer(stored_from, session.get("from_number")),
            prefer(stored_to, session.get("to_number")),
            _safe_ts(session.get("created_at")),
            _safe_ts(session.get("ended_at")),
            int(session.get("duration_seconds") or 0),
            ended_reason,
            call_id,
        ),
    )

    turns = session_turns(session)
    if not turns:
        return
    stored_turn = connection.execute(
        "SELECT 1 FROM transcript_turns WHERE call_id = %s LIMIT 1", (call_id,)
    ).fetchone()
    if stored_turn:
        return
    for speaker, text, stamp in turns:
        _insert_turn(connection, call_id, speaker, text, stamp)


def record_provider_call(pool, session: dict[str, Any]) -> str | None:
    """Mirror a call the phone provider handled into the dashboard's call tables.

    Inbound calls are only ever reported by the provider, so without this the Overview and
    Calls pages stay empty while Sessions shows the same calls: those pages read this table
    while Sessions reads the provider log.

    A call that is already stored is reconciled instead of ignored, because the provider's
    later report carries the ended time, the duration and the transcript. Returns the new
    call id, or None when the call was already stored or unnamed.
    """
    provider_call_id = str(session.get("call_id") or "").strip()
    if not provider_call_id:
        return None
    ended_reason = str(session.get("ended_reason") or "")
    status = str(session.get("status") or "ended")
    provider = str(session.get("provider") or "voipms")
    with pool.connection() as connection:
        already = connection.execute(
            "SELECT id, status, from_number, to_number FROM calls "
            "WHERE provider = %s AND provider_call_id = %s",
            (provider, provider_call_id),
        ).fetchone()
        if already:
            _reconcile_call(connection, already, session, status, ended_reason)
            return None
        call_id = str(uuid4())
        connection.execute(
            """
            INSERT INTO calls (
                id, correlation_id, provider, provider_call_id, direction,
                from_number, to_number, status, outcome, agent_id,
                started_at, ended_at, duration, termination_reason
            ) VALUES (
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                COALESCE(%s::timestamptz, NOW()), %s::timestamptz, %s, %s
            )
            """,
            (
                call_id,
                new_correlation_id(),
                provider,
                provider_call_id,
                "outbound"
                if str(session.get("direction") or session.get("transport") or "")
                in {"outbound", "webrtc", "browser"}
                else "inbound",
                str(session.get("from_number") or "unknown"),
                str(session.get("to_number") or "unknown"),
                status,
                outcome_for(ended_reason) if status not in LIVE_STATUSES else "",
                "default",
                _safe_ts(session.get("created_at")),
                _safe_ts(session.get("ended_at")),
                int(session.get("duration_seconds") or 0),
                ended_reason,
            ),
        )
        for speaker, text, stamp in session_turns(session):
            _insert_turn(connection, call_id, speaker, text, stamp)
    return call_id


def create_call(
    pool,
    *,
    provider: str,
    direction: str,
    from_number: str,
    to_number: str,
    status: str = "initiated",
    agent_id: str = "default",
    provider_call_id: str | None = None,
) -> dict[str, Any]:
    call_id = str(uuid4())
    correlation_id = new_correlation_id()
    with pool.connection() as connection:
        connection.execute(
            """
            INSERT INTO calls (
                id, correlation_id, provider, provider_call_id, direction,
                from_number, to_number, status, agent_id
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                call_id,
                correlation_id,
                provider,
                provider_call_id,
                direction,
                from_number,
                to_number,
                status,
                agent_id,
            ),
        )
    return get_call(pool, call_id)


def get_call(pool, call_id: str) -> dict[str, Any] | None:
    with pool.connection() as connection:
        cursor = connection.execute("SELECT * FROM calls WHERE id = %s", (call_id,))
        row = cursor.fetchone()
        if not row:
            return None
        names = [col.name for col in cursor.description]
        call = dict(zip(names, row, strict=True))
        turns = connection.execute(
            "SELECT speaker, text, at FROM transcript_turns WHERE call_id = %s ORDER BY id",
            (call_id,),
        ).fetchall()
        origin = None
        started = call.get("started_at")
        if hasattr(started, "timestamp"):
            origin = started.timestamp()
        transcript = []
        for speaker, text, at in turns:
            iso = at.isoformat() if hasattr(at, "isoformat") else at
            start = 0.0
            if at is not None and hasattr(at, "timestamp"):
                ts = at.timestamp()
                if origin is None:
                    origin = ts
                start = max(0.0, ts - origin)
            transcript.append({"speaker": speaker, "text": text, "at": iso, "start": start})
        call["transcript"] = transcript
        return _serialize_call(call)


def list_calls(pool, page: int = 1, per_page: int = 25) -> dict[str, Any]:
    page = max(1, page)
    offset = (page - 1) * per_page
    with pool.connection() as connection:
        total = connection.execute("SELECT COUNT(*) FROM calls").fetchone()[0]
        cursor = connection.execute(
            """
            SELECT id, from_number, to_number, duration, provider, status, outcome,
                   started_at, direction, provider_call_id, termination_reason
            FROM calls ORDER BY started_at DESC LIMIT %s OFFSET %s
            """,
            (per_page, offset),
        )
        names = [col.name for col in cursor.description]
        items = []
        for row in cursor.fetchall():
            record = dict(zip(names, row, strict=True))
            record["outcome"] = record["outcome"] or record["status"]
            record["started_at"] = (
                record["started_at"].isoformat() if hasattr(record["started_at"], "isoformat") else record["started_at"]
            )
            record["kind"] = history_kind(record)
            _display_parties(record)
            items.append(record)
    total_pages = max(1, (total + per_page - 1) // per_page)
    return {"items": items, "page": page, "total_pages": total_pages, "total": total}


def attach_session_media(items: list[dict[str, Any]], root) -> None:
    from pathlib import Path

    from backend.session_files import list_sessions

    index = {item["call_id"]: item for item in list_sessions(Path(root))}
    for record in items:
        session = index.get(str(record.get("provider_call_id") or "")) or index.get(
            str(record.get("id") or "")
        )
        if not session:
            continue
        record["session_date"] = session["date"]
        record["session_call_id"] = session["call_id"]
        record["recording_available"] = session["recording_available"]


def delete_call(pool, call_id: str, root) -> bool:
    from pathlib import Path
    import shutil

    from backend.session_files import delete_session, list_sessions

    with pool.connection() as connection:
        row = connection.execute(
            "SELECT id, provider_call_id FROM calls WHERE id = %s OR provider_call_id = %s LIMIT 1",
            (call_id, call_id),
        ).fetchone()
        if not row:
            return False
        db_id = str(row[0])
        provider_call_id = str(row[1] or "")
        connection.execute("DELETE FROM transcript_turns WHERE call_id = %s", (db_id,))
        connection.execute("DELETE FROM calls WHERE id = %s", (db_id,))
    names = {call_id, db_id, provider_call_id} - {""}
    for item in list_sessions(Path(root)):
        if item["call_id"] in names:
            delete_session(item["date"], item["call_id"], Path(root))
    for folder in Path(root).glob("*/*"):
        if folder.is_dir() and folder.name in names:
            shutil.rmtree(folder, ignore_errors=True)
    return True


def update_call(pool, call_id: str, **fields: Any) -> None:
    if not fields:
        return
    assignments = ", ".join(f"{key} = %s" for key in fields)
    values = list(fields.values()) + [call_id]
    with pool.connection() as connection:
        connection.execute(f"UPDATE calls SET {assignments} WHERE id = %s", values)


def replace_turns_for_provider_call(pool, provider_call_id: str, turns: list[dict[str, Any]], started_at: str | None) -> None:
    from datetime import datetime, timedelta, timezone

    origin = datetime.now(timezone.utc)
    if started_at:
        try:
            origin = datetime.fromisoformat(started_at.replace("Z", "+00:00"))
        except ValueError:
            pass
    with pool.connection() as connection:
        row = connection.execute(
            "SELECT id, started_at FROM calls WHERE provider_call_id = %s LIMIT 1",
            (provider_call_id,),
        ).fetchone()
        if not row:
            return
        call_id = str(row[0])
        if row[1] is not None and not started_at:
            origin = row[1] if hasattr(row[1], "isoformat") else origin
        connection.execute("DELETE FROM transcript_turns WHERE call_id = %s", (call_id,))
        for turn in turns:
            stamp = (origin + timedelta(seconds=float(turn.get("start") or 0))).isoformat()
            _insert_turn(connection, call_id, str(turn.get("speaker") or "them"), str(turn.get("text") or ""), stamp)


def add_turn(pool, call_id: str, speaker: str, text: str) -> None:
    with pool.connection() as connection:
        connection.execute(
            "INSERT INTO transcript_turns (call_id, speaker, text) VALUES (%s, %s, %s)",
            (call_id, speaker, text),
        )


def list_appointments(pool, page: int = 1, per_page: int = 10) -> dict[str, Any]:
    page = max(1, page)
    offset = (page - 1) * per_page
    with pool.connection() as connection:
        total = connection.execute("SELECT COUNT(*) FROM appointments").fetchone()[0]
        cursor = connection.execute(
            """
            SELECT id, caller_name, phone, requested_at, purpose, call_id
            FROM appointments ORDER BY requested_at DESC LIMIT %s OFFSET %s
            """,
            (per_page, offset),
        )
        names = [col.name for col in cursor.description]
        items = []
        for row in cursor.fetchall():
            record = dict(zip(names, row, strict=True))
            if hasattr(record["requested_at"], "isoformat"):
                record["requested_at"] = record["requested_at"].isoformat()
            items.append(record)
    total_pages = max(1, (total + per_page - 1) // per_page)
    return {"items": items, "page": page, "total_pages": total_pages, "total": total}


def all_appointments(pool) -> list[dict[str, Any]]:
    with pool.connection() as connection:
        cursor = connection.execute(
            "SELECT id, caller_name, phone, requested_at, purpose, call_id FROM appointments ORDER BY requested_at"
        )
        names = [col.name for col in cursor.description]
        rows = []
        for row in cursor.fetchall():
            record = dict(zip(names, row, strict=True))
            if hasattr(record["requested_at"], "isoformat"):
                record["requested_at"] = record["requested_at"].isoformat()
            rows.append(record)
        return rows


def _display_parties(record: dict[str, Any]) -> None:
    if str(record.get("provider") or "") != "local_voice":
        return
    if str(record.get("from_number") or "").lower() in {"", "unknown", "none"}:
        record["from_number"] = "Internal AI"
    if str(record.get("to_number") or "").lower() in {"", "unknown", "none"}:
        record["to_number"] = "This browser"


def _insert_turn(connection, call_id: str, speaker: str, text: str, stamp: str | None) -> None:
    if stamp:
        connection.execute(
            "INSERT INTO transcript_turns (call_id, speaker, text, at) VALUES (%s, %s, %s, %s)",
            (call_id, speaker, text, stamp),
        )
        return
    connection.execute(
        "INSERT INTO transcript_turns (call_id, speaker, text) VALUES (%s, %s, %s)",
        (call_id, speaker, text),
    )


def history_kind(record: dict[str, Any]) -> str:
    status = str(record.get("status") or "").lower()
    outcome = str(record.get("outcome") or "").lower()
    reason = str(record.get("termination_reason") or "").lower()
    provider = str(record.get("provider") or "").lower()
    if provider in {"local_voice"} or str(record.get("transport") or "") in {"webrtc", "browser"}:
        return "test"
    if status in LIVE_STATUSES or status in {"active", "in-progress"}:
        return "live"
    if "no-answer" in reason or "unanswered" in reason or outcome == "unanswered":
        return "unanswered"
    if "disconnect" in reason or status == "disconnected" or outcome in {"disconnected", "dropped"}:
        return "disconnected"
    return "ended"


def import_session_files(pool, root) -> int:
    """Copy on-disk sessions into the calls table so history is not empty."""
    from pathlib import Path
    import json

    from backend.session_files import list_sessions

    imported = 0
    for item in list_sessions(Path(root)):
        path = Path(item["path"]) / "session.json"
        if not path.is_file():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(data, dict):
            continue
        data.setdefault("call_id", item["call_id"])
        data.setdefault("provider", data.get("provider") or "local_voice")
        if data.get("provider") == "local_voice":
            data.setdefault("direction", "outbound")
            data["from_number"] = data.get("from_number") or "Internal AI"
            data["to_number"] = data.get("to_number") or "This browser"
        try:
            if record_provider_call(pool, data):
                imported += 1
        except Exception:
            continue
    return imported


def _serialize_call(call: dict[str, Any]) -> dict[str, Any]:
    for key in ("started_at", "answered_at", "ended_at"):
        value = call.get(key)
        if hasattr(value, "isoformat"):
            call[key] = value.isoformat()
    call["outcome"] = call.get("outcome") or call.get("status") or ""
    call["kind"] = history_kind(call)
    _display_parties(call)
    return call
