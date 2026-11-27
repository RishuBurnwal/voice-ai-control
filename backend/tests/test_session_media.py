import json
from pathlib import Path

import pytest

from backend.business_api import range_response
from backend.config import Settings
from backend.session_files import has_recording, list_sessions, recording_path
from backend.session_scheduler import SessionSyncScheduler


def _write_session(root: Path, day: str, call_id: str, transcript: str = "") -> Path:
    folder = root / day / call_id
    folder.mkdir(parents=True)
    (folder / "session.json").write_text(
        json.dumps(
            {
                "call_id": call_id,
                "from_number": "+14155550123",
                "to_number": "+15550100123",
                "created_at": f"{day}T07:01:39.448Z",
                "ended_reason": "Accepted",
                "duration_seconds": 42,
                "transcript": transcript,
            }
        ),
        encoding="utf-8",
    )
    return folder


def test_recording_path_and_has_recording(tmp_path):
    path = recording_path(tmp_path, "2026-09-14", "call-1")
    assert not has_recording(tmp_path, "2026-09-14", "call-1")
    path.parent.mkdir(parents=True)
    path.write_bytes(b"")
    assert not has_recording(tmp_path, "2026-09-14", "call-1")
    path.write_bytes(b"ID3audio")
    assert has_recording(tmp_path, "2026-09-14", "call-1")


def test_list_sessions_exposes_transcript_and_recording_flags(tmp_path):
    folder = _write_session(tmp_path, "2026-09-14", "call-1", "Caller: I want a haircut")
    items = list_sessions(tmp_path)
    assert items[0]["call_id"] == "call-1"
    assert items[0]["transcript"].startswith("Caller:")
    # Presence is decided by the file on disk, not by anything recorded in the JSON.
    assert items[0]["recording_available"] is False
    (folder / "recording.mp3").write_bytes(b"audio")
    assert list_sessions(tmp_path)[0]["recording_available"] is True


def test_range_response_returns_partial_content(tmp_path):
    path = tmp_path / "recording.mp3"
    path.write_bytes(b"0123456789")
    response = range_response(path, "bytes=2-5")
    assert response.status_code == 206
    assert response.headers["content-range"] == "bytes 2-5/10"
    assert response.headers["content-length"] == "4"


def test_range_response_open_ended_range(tmp_path):
    path = tmp_path / "recording.mp3"
    path.write_bytes(b"0123456789")
    response = range_response(path, "bytes=7-")
    assert response.headers["content-range"] == "bytes 7-9/10"


def test_range_response_none_without_header(tmp_path):
    path = tmp_path / "recording.mp3"
    path.write_bytes(b"0123456789")
    assert range_response(path, None) is None
    assert range_response(path, "items=0-1") is None


def test_range_response_rejects_out_of_bounds(tmp_path):
    from fastapi import HTTPException

    path = tmp_path / "recording.mp3"
    path.write_bytes(b"0123456789")
    with pytest.raises(HTTPException) as caught:
        range_response(path, "bytes=50-60")
    assert caught.value.status_code == 416


def _scheduler_settings(**overrides):
    """VoIP.ms is the only provider that syncs, so its API credentials decide enabled."""
    values = {
        "_env_file": None,
        "database_url": "postgresql://test:test@localhost/test",
        "admin_api_token": "admin-token",
        "telephony_provider": "voipms",
        "voipms_api_username": "",
        "voipms_api_password": "",
    }
    values.update(overrides)
    return Settings(**values)


def _configured(**overrides):
    return _scheduler_settings(
        voipms_api_username="api-user@example.invalid",
        voipms_api_password="api-secret",
        **overrides,
    )


def test_scheduler_disabled_without_credentials(tmp_path):
    scheduler = SessionSyncScheduler(_scheduler_settings(), root=tmp_path)
    assert scheduler.enabled is False
    status = scheduler.status()
    assert status["enabled"] is False
    assert status["running"] is False
    assert status["last_result"] == "never-run"


def test_scheduler_is_disabled_for_a_provider_that_cannot_sync(tmp_path):
    """A carrier with no call history to offer is not polled, credentials or not."""
    scheduler = SessionSyncScheduler(_configured(telephony_provider="unsupported"), root=tmp_path)
    assert scheduler.enabled is False


def test_scheduler_clamps_interval(tmp_path):
    scheduler = SessionSyncScheduler(_configured(), root=tmp_path, interval_seconds=1)
    assert scheduler.status()["interval_seconds"] == 15


def test_scheduler_records_success_then_failure(tmp_path, monkeypatch):
    import asyncio

    scheduler = SessionSyncScheduler(_configured(), root=tmp_path, interval_seconds=15)

    async def two_calls():
        return 2

    monkeypatch.setattr(scheduler, "_tick", two_calls)
    asyncio.run(scheduler._run_once())
    status = scheduler.status()
    assert status["last_result"] == "ok"
    assert status["last_synced"] == 2
    assert status["run_count"] == 1
    assert status["last_run_at"] is not None

    async def boom():
        raise RuntimeError("provider down")

    monkeypatch.setattr(scheduler, "_tick", boom)
    asyncio.run(scheduler._run_once())
    assert scheduler.status()["last_result"] == "error: RuntimeError"
    # A failed tick must not wipe the previous successful count.
    assert scheduler.status()["last_synced"] == 2
    assert scheduler.status()["run_count"] == 1

@pytest.mark.parametrize("count", [0, 2])
def test_scheduler_uses_real_sync_count_contract(tmp_path, monkeypatch, count):
    import asyncio

    monkeypatch.setattr(
        "backend.session_sync.sync_sessions",
        lambda *args: {"synced": count, "recordings_downloaded": 0},
    )
    scheduler = SessionSyncScheduler(_configured(), root=tmp_path)
    asyncio.run(scheduler._run_once())
    assert scheduler.status()["last_result"] == "ok"
    assert scheduler.status()["last_synced"] == count
    assert scheduler.status()["run_count"] == 1
