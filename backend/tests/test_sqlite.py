"""Real SQLite integration checks for legacy storage and dashboard contracts."""
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError

from backend import call_store, soul_store
from backend.config import Settings
from backend.database import create_pool, check_database
from backend.main import create_app
from backend.schema import apply_schema


@pytest.fixture
def sqlite_settings(tmp_path):
    return Settings(
        _env_file=None, database_url=f"sqlite:///{(tmp_path / 'agent.db').as_posix()}",
        admin_api_token="synthetic-admin", session_sync_enabled=False,
        call_session_root=str(tmp_path / "call-sessions"),
    )


def test_sqlite_real_crud_reconcile_and_restart(sqlite_settings):
    pool = create_pool(sqlite_settings)
    pool.open()
    try:
        pool.wait(timeout=5)
        apply_schema(pool)
        check_database(pool)
        soul_store.save_soul(pool, {"tone": "calm %s ::timestamptz NOW()", "memory_enabled": False})
        assert soul_store.get_soul(pool)["memory_enabled"] is False
        assert soul_store.get_soul(pool)["tone"] == "calm %s ::timestamptz NOW()"
        entry = soul_store.add_knowledge(pool, "Hours", "Nine to five")
        assert soul_store.delete_knowledge(pool, entry["id"])
        memory = soul_store.add_memory(pool, "Prefers morning")
        assert soul_store.delete_memory(pool, memory["id"])
        session = {"call_id": "synthetic-call", "status": "in-progress", "from_number": "unknown"}
        call_id = call_store.record_provider_call(pool, session)
        call_store.record_provider_call(pool, {
            **session, "status": "ended", "ended_reason": "Accepted", "duration_seconds": 12,
            "from_number": "+12025550100", "ended_at": "2026-10-18T10:00:00Z",
            "messages": [{"role": "user", "message": "Hello"}],
        })
        call = call_store.get_call(pool, call_id)
        assert call["duration"] == 12
        assert call["from_number"] == "+12025550100"
        assert call["transcript"][0]["text"] == "Hello"
        assert call_store.list_calls(pool)["total"] == 1
        with pool.connection() as connection:
            connection.execute(
                "INSERT INTO appointments (id, caller_name, phone, requested_at, purpose) VALUES (%s,%s,%s,%s,%s)",
                ("appointment", "Synthetic", "+12025550100", datetime.now(timezone.utc).isoformat(), "test"),
            )
        assert call_store.list_appointments(pool)["total"] == 1
        assert len(call_store.all_appointments(pool)) == 1
    finally:
        pool.close()
    pool = create_pool(sqlite_settings)
    try:
        apply_schema(pool)
        assert soul_store.get_soul(pool)["tone"] == "calm %s ::timestamptz NOW()"
        assert call_store.list_calls(pool)["total"] == 1
        with pool.connection() as connection:
            assert connection.execute("SELECT version_num FROM alembic_version").fetchone() == ("0002_persona_mode",)
    finally:
        pool.close()


def test_sqlite_rollback_and_foreign_keys(sqlite_settings):
    pool = create_pool(sqlite_settings)
    try:
        apply_schema(pool)
        with pytest.raises(RuntimeError), pool.connection() as connection:
            connection.execute("UPDATE agents SET tone=%s WHERE id='default'", ("rolled back",))
            raise RuntimeError("abort")
        assert soul_store.get_soul(pool)["tone"] != "rolled back"
        with pytest.raises(IntegrityError), pool.connection() as connection:
            connection.execute("INSERT INTO transcript_turns (call_id,speaker,text) VALUES (%s,%s,%s)", ("missing", "caller", "test"))
    finally:
        pool.close()


def test_real_sqlite_http_contract_and_auth(sqlite_settings):
    headers = {"Authorization": "Bearer synthetic-admin"}
    with TestClient(create_app(sqlite_settings)) as client:
        assert client.get("/health").json() == {"status": "ok", "database": "connected"}
        assert client.get("/api/soul").status_code == 401
        assert client.get("/api/soul", headers=headers).json()["id"] == "default"
        assert client.put("/api/soul", headers=headers, json={"tone": "clear"}).json()["tone"] == "clear"
        assert client.get("/api/calls", headers=headers).json() == {"items": [], "page": 1, "total_pages": 1, "total": 0}
        assert client.get("/api/calls/missing", headers=headers).status_code == 404
        assert client.get("/api/appointments/export", headers=headers).text.startswith("id,caller_name,phone,")
        assert client.get("/api/readiness").json()["live_call_verified"] is False


def test_sqlite_delete_call_clears_row(sqlite_settings):
    pool = create_pool(sqlite_settings)
    try:
        apply_schema(pool)
        call_id = call_store.record_provider_call(pool, {"call_id": "to-delete", "status": "ended"})
        assert call_store.delete_call(pool, call_id, sqlite_settings.call_session_root)
        assert call_store.list_calls(pool)["total"] == 0
    finally:
        pool.close()
