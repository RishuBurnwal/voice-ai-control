"""The on-disk call-session format, shared by every provider.

This module owns the layout - `data/call-sessions/<day>/<call_id>/` with `session.json`,
`transcript.md` and `recording.mp3` - and the day-level `SUMMARY.md` and `calls.csv`.

It sits here rather than inside a provider module on purpose. Call sessions are the app's
record, not any one provider's, and a provider that needs to read or write them must not
have to import another provider to do it.
"""

from __future__ import annotations

import csv
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SESSION_ROOT = Path("data/call-sessions")


def session_dir(created_at: str, call_id: str, root: Path = SESSION_ROOT) -> Path:
    day = created_at[:10] if created_at else datetime.now(timezone.utc).date().isoformat()
    if "T" in day:
        day = day.split("T", 1)[0]
    return root / day / call_id


def recording_path(root: Path, day: str, call_id: str) -> Path:
    folder = root / day / call_id
    for name in ("recording.wav", "recording.mp3", "recording.webm"):
        path = folder / name
        if path.is_file():
            return path
    return folder / "recording.mp3"


def has_recording(root: Path, day: str, call_id: str) -> bool:
    path = recording_path(root, day, call_id)
    return path.is_file() and path.stat().st_size > 0


def caller_preview(data: dict[str, Any]) -> str:
    """What the caller said, so a list row can show it without opening the transcript."""
    messages = data.get("messages") or []
    said = [
        str(msg.get("message") or msg.get("content") or "")
        for msg in messages
        if isinstance(msg, dict) and (msg.get("role") == "user")
    ]
    joined = " ".join(part for part in said if part).strip()
    if joined:
        return joined[:280]
    return str(data.get("transcript") or "")[:280]


def list_sessions(root: Path = SESSION_ROOT) -> list[dict[str, Any]]:
    if not root.is_dir():
        return []
    items: list[dict[str, Any]] = []
    for session_file in sorted(root.glob("*/*/session.json"), reverse=True):
        try:
            data = json.loads(session_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        items.append(
            {
                "date": session_file.parent.parent.name,
                "call_id": session_file.parent.name,
                "from_number": data.get("from_number"),
                "to_number": data.get("to_number"),
                "created_at": data.get("created_at"),
                "ended_reason": data.get("ended_reason"),
                "duration_seconds": data.get("duration_seconds"),
                "speech_preview": caller_preview(data),
                "transcript": data.get("transcript") or "",
                "recording_url": data.get("recording_url") or "",
                "recording_available": has_recording(
                    root, session_file.parent.parent.name, session_file.parent.name
                ),
                "path": str(session_file.parent),
            }
        )
    return items


def delete_session(day: str, call_id: str, root: Path = SESSION_ROOT) -> bool:
    folder = root / day / call_id
    if not (folder / "session.json").is_file():
        return False
    shutil.rmtree(folder)
    day_dir = root / day
    leftover = list(day_dir.glob("*/session.json")) if day_dir.is_dir() else []
    if leftover:
        write_day_summaries(root)
    elif day_dir.is_dir():
        shutil.rmtree(day_dir, ignore_errors=True)
    return True


def write_session_files(summary: dict[str, Any], raw: Any, root: Path = SESSION_ROOT) -> Path:
    """Write `session.json`, `raw.json` and `transcript.md` for one already-summarized call.

    Providers differ in how they describe a call but not in what a session looks like, so
    each provider maps its own payload into `summary` and hands it here.
    """
    call_id = str(summary.get("call_id") or "unknown")
    folder = session_dir(str(summary.get("created_at") or ""), call_id, root)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "session.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (folder / "raw.json").write_text(
        json.dumps(raw, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    md = [
        f"# Call {call_id}",
        "",
        f"- Date: {summary.get('created_at')}",
        f"- From: {summary.get('from_number')}",
        f"- To: {summary.get('to_number')}",
        f"- Status: {summary.get('status')}",
        f"- Ended: {summary.get('ended_reason')}",
        "",
        "## Transcript",
        "",
        summary.get("transcript") or "(empty)",
        "",
    ]
    (folder / "transcript.md").write_text("\n".join(md), encoding="utf-8")
    return folder


def write_day_summaries(root: Path = SESSION_ROOT) -> list[Path]:
    """Refresh SUMMARY.md and calls.csv for every date folder."""
    if not root.is_dir():
        return []
    by_day: dict[str, list[dict[str, Any]]] = {}
    for item in list_sessions(root):
        by_day.setdefault(item["date"], []).append(item)
    written: list[Path] = []
    for day, items in sorted(by_day.items()):
        day_dir = root / day
        sheet = day_dir / "calls.csv"
        with sheet.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(
                handle,
                fieldnames=[
                    "call_id",
                    "created_at",
                    "from_number",
                    "to_number",
                    "duration_seconds",
                    "ended_reason",
                    "caller_speech",
                ],
            )
            writer.writeheader()
            for item in items:
                writer.writerow(
                    {
                        "call_id": item["call_id"],
                        "created_at": item["created_at"],
                        "from_number": item["from_number"],
                        "to_number": item["to_number"],
                        "duration_seconds": item["duration_seconds"],
                        "ended_reason": item["ended_reason"],
                        "caller_speech": item["speech_preview"],
                    }
                )
        lines = [
            f"# Call sessions for {day}",
            "",
            f"Total calls: {len(items)}",
            "",
            "| Time | Caller number | Agent number | Ended | Caller said | Session |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
        for item in items:
            said = (item["speech_preview"] or "").replace("|", "/").replace("\n", " ")
            lines.append(
                f"| {item['created_at']} | {item['from_number']} | {item['to_number']} | "
                f"{item['ended_reason']} | {said[:160]} | {item['call_id']} |"
            )
        lines.append("")
        summary_path = day_dir / "SUMMARY.md"
        summary_path.write_text("\n".join(lines), encoding="utf-8")
        written.append(summary_path)
    return written
