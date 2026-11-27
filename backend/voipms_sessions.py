"""Pull VoIP.ms call detail records into local session folders.

VoIP.ms has no live media stream and no transcript API, so this module covers only the
post-call record: one CDR row becomes one session. The transcript, when there is one,
comes from the live Deepgram stream the browser wrote while the call was up.
"""

from __future__ import annotations

import logging
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from backend.session_files import write_day_summaries, write_session_files
from backend.telephony.voipms_client import VoipMsClient

logger = logging.getLogger(__name__)


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _seconds(value: Any) -> int:
    try:
        return max(0, int(float(str(value))))
    except (TypeError, ValueError):
        return 0


def summarize_cdr(record: dict[str, Any], default_did: str = "") -> dict[str, Any]:
    """Map one VoIP.ms CDR row into the shared session shape."""
    direction = _text(record.get("type")).lower()
    inbound = direction.startswith("in")
    caller = _text(record.get("caller")) or _text(record.get("callerid"))
    destination = _text(record.get("destination"))
    did = _text(record.get("did")) or default_did
    disposition = _text(record.get("disposition")) or None
    created = _text(record.get("date")).replace(" ", "T")
    return {
        "call_id": _text(record.get("uniqueid")) or _text(record.get("id")),
        "created_at": created,
        "ended_at": None,
        "status": disposition,
        "ended_reason": disposition,
        "direction": "inbound" if inbound else "outbound",
        "from_number": caller if inbound else did,
        "to_number": did if inbound else destination,
        "duration_seconds": _seconds(record.get("seconds")),
        "cost": _text(record.get("cost")),
        "provider": "voipms",
        "transcript": "",
        "recording_url": "",
        "messages": [],
    }


def sync_voipms_calls(
    client: VoipMsClient,
    root: Path,
    limit: int = 50,
    default_did: str = "",
    pool=None,
    days: int = 2,
) -> dict[str, int]:
    """Write recent CDR rows as sessions. Recordings and transcripts are not provider-side."""
    today = date.today()
    records = client.cdr(
        date_from=(today - timedelta(days=max(1, days))).isoformat(),
        date_to=today.isoformat(),
        did=default_did,
        timezone=client.settings.voipms_timezone,
    )
    synced = 0
    for record in records[: max(1, limit)]:
        summary = summarize_cdr(record, default_did)
        call_id = str(summary.get("call_id") or "")
        if not call_id:
            continue
        write_session_files(summary, record, root)
        synced += 1
        if pool is not None:
            from backend.call_store import record_provider_call

            try:
                record_provider_call(pool, summary)
            except Exception:  # noqa: BLE001 - a mirror failure must not lose the session
                logger.warning("Could not mirror VoIP.ms call %s into the database", call_id)

    write_day_summaries(root)
    return {"synced": synced, "recordings_downloaded": 0, "transcribed": 0}
