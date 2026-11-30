from contextlib import contextmanager
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from backend.config import Settings
from backend.main import create_app
from backend.tests.fake_pool import FakePool

AUTH = {"Authorization": "Bearer admin-token"}

VOIPMS = {
    "voipms_api_username": "api-user@example.invalid",
    "voipms_api_password": SecretStr("api-secret"),
    "voipms_did": "+15550100123",
    "voipms_sip_username": "100001_agent",
    "voipms_sip_password": SecretStr("sip-secret"),
    "voipms_sip_server": "atlanta.voip.ms",
}


def settings(**overrides):
    options = {
        "database_url": SecretStr("postgresql://test:test@localhost/test"),
        "admin_api_token": SecretStr("admin-token"),
        "session_sync_enabled": False,
        "telephony_provider": "voipms",
    }
    options.update(overrides)
    return Settings(_env_file=None, **options)


def _mock_pool():
    pool = Mock()
    connection = Mock()
    connection.execute.return_value.fetchone.return_value = (1,)
    connection.execute.return_value.fetchall.return_value = []
    connection.execute.return_value.description = []

    @contextmanager
    def acquire():
        yield connection

    pool.connection.side_effect = acquire
    connection.transaction.return_value.__enter__ = Mock(return_value=None)
    connection.transaction.return_value.__exit__ = Mock(return_value=False)
    return pool, connection


@pytest.fixture
def database_client(monkeypatch):
    pool, connection = _mock_pool()
    monkeypatch.setattr("backend.main.create_pool", lambda _: pool)
    with TestClient(create_app(settings())) as client:
        yield client, connection


@pytest.fixture
def soul_client(monkeypatch):
    """Real app wiring with an in-memory soul store behind the admin routes."""
    pool, _ = _mock_pool()
    monkeypatch.setattr("backend.main.create_pool", lambda _: pool)
    app = create_app(settings())
    with TestClient(app) as client:
        app.state.db = FakePool()
        yield client


def test_calls_require_admin(database_client):
    client, _ = database_client
    assert client.get("/api/calls").status_code == 401


def test_readiness_never_claims_live_call(database_client):
    client, _ = database_client
    payload = client.get("/api/readiness").json()
    assert payload["live_call_verified"] is False
    assert payload["configuration_only"] is True
    assert payload["session_auto_sync"] is False
    # The app does not run the conversation, and the report says so rather than omitting it.
    assert payload["ai_calling_implemented"] is False
    assert payload["provider"] == "voipms"


def test_readiness_reports_configured_provider(monkeypatch):
    pool, _ = _mock_pool()
    monkeypatch.setattr("backend.main.create_pool", lambda _: pool)
    with TestClient(create_app(settings(**VOIPMS))) as client:
        payload = client.get("/api/readiness").json()
    configured = {check["name"]: check for check in payload["checks"]}
    assert configured["Admin authorization"]["configured"] is True
    # Nothing to configure is missing; the only remaining item is the one fact no local
    # check can establish.
    assert [item for item in payload["remediation"] if "setting" in item] == []
    assert [item["gate"] for item in payload["remediation"]] == ["live_call_verified"]


# ------------------------------- soul -------------------------------


def test_soul_requires_admin(soul_client):
    assert soul_client.get("/api/soul").status_code == 401


def test_get_soul_returns_compiled_prompt(soul_client):
    soul = soul_client.get("/api/soul", headers=AUTH).json()
    assert soul["id"] == "default"
    assert "You are Test agent." in soul["compiled_prompt"]
    assert "## Facts" in soul["compiled_prompt"]
    assert soul["knowledge"] == []
    assert soul["memory"] == []


def test_put_soul_saves_rules_and_limitations(soul_client):
    response = soul_client.put(
        "/api/soul",
        headers=AUTH,
        json={"tone": "Brisk", "rules": "Never quote prices.", "limitations": "No payments."},
    )
    assert response.status_code == 200
    soul = response.json()
    assert soul["tone"] == "Brisk"
    assert "Never quote prices." in soul["compiled_prompt"]
    assert "No payments." in soul["compiled_prompt"]


def test_put_agent_alias_matches_soul(soul_client):
    soul_client.put("/api/agent", headers=AUTH, json={"tone": "Calm"})
    assert soul_client.get("/api/agent", headers=AUTH).json()["tone"] == "Calm"


def test_knowledge_add_and_delete(soul_client):
    created = soul_client.post(
        "/api/soul/knowledge",
        headers=AUTH,
        json={"topic": "Parking", "content": "Free behind the building"},
    )
    assert created.status_code == 200
    entry = created.json()["entry"]
    assert entry["topic"] == "Parking"
    assert "### Parking" in created.json()["soul"]["compiled_prompt"]
    assert "Free behind the building" in created.json()["soul"]["compiled_prompt"]

    removed = soul_client.delete(f"/api/soul/knowledge/{entry['id']}", headers=AUTH)
    assert removed.status_code == 200
    assert removed.json()["knowledge"] == []


def test_knowledge_requires_topic_and_content(soul_client):
    response = soul_client.post(
        "/api/soul/knowledge", headers=AUTH, json={"topic": "  ", "content": "x"}
    )
    assert response.status_code == 400


def test_knowledge_delete_missing_returns_404(soul_client):
    assert soul_client.delete("/api/soul/knowledge/nope", headers=AUTH).status_code == 404


def test_memory_add_and_delete(soul_client):
    created = soul_client.post(
        "/api/soul/memory",
        headers=AUTH,
        json={"note": "Prefers evening slots", "caller_number": "+14155550123"},
    )
    assert created.status_code == 200
    entry = created.json()["entry"]
    assert entry["caller_number"] == "+14155550123"
    assert "Prefers evening slots" in created.json()["soul"]["compiled_prompt"]

    removed = soul_client.delete(f"/api/soul/memory/{entry['id']}", headers=AUTH)
    assert removed.json()["memory"] == []


def test_memory_requires_note(soul_client):
    assert soul_client.post("/api/soul/memory", headers=AUTH, json={"note": ""}).status_code == 400


# ----------------------------- sessions -----------------------------


def _seed_session(root, day="2026-09-14", call_id="call-1", recording=False):
    from pathlib import Path

    folder = Path(root) / day / call_id
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "session.json").write_text(
        '{"call_id": "%s", "from_number": "+14155550123", "transcript": "Caller: hi", '
        '"duration_seconds": 12}' % call_id,
        encoding="utf-8",
    )
    if recording:
        (folder / "recording.mp3").write_bytes(b"ID3audio")
    return folder


def _session_client(monkeypatch, tmp_path, **overrides):
    pool, _ = _mock_pool()
    monkeypatch.setattr("backend.main.create_pool", lambda _: pool)
    return create_app(settings(**{**VOIPMS, "call_session_root": str(tmp_path), **overrides}))


def test_sessions_list_reads_local_folder(monkeypatch, tmp_path):
    _seed_session(tmp_path, recording=True)
    app = _session_client(monkeypatch, tmp_path)
    with TestClient(app) as client:
        listing = client.get("/api/sessions", headers=AUTH).json()
    assert listing["total"] == 1
    assert listing["items"][0]["call_id"] == "call-1"
    assert listing["items"][0]["recording_available"] is True


def test_sessions_delete_one_and_bulk(monkeypatch, tmp_path):
    _seed_session(tmp_path, recording=True)
    second = tmp_path / "2026-09-14" / "call-2"
    second.mkdir(parents=True)
    (second / "session.json").write_text(
        '{"call_id":"call-2","from_number":"+1555","created_at":"2026-09-14T12:00:00Z"}',
        encoding="utf-8",
    )
    app = _session_client(monkeypatch, tmp_path)
    with TestClient(app) as client:
        gone = client.delete("/api/sessions/2026-09-14/call-1", headers=AUTH)
        assert gone.status_code == 200
        bulk = client.post(
            "/api/sessions/delete",
            headers=AUTH,
            json={"sessions": [{"date": "2026-09-14", "call_id": "call-2"}]},
        )
        assert bulk.status_code == 200
        assert bulk.json()["deleted"] == 1
        listing = client.get("/api/sessions", headers=AUTH).json()
    assert listing["total"] == 0


def test_sessions_status_reports_scheduler(monkeypatch, tmp_path):
    app = _session_client(monkeypatch, tmp_path)
    with TestClient(app) as client:
        status = client.get("/api/sessions/status", headers=AUTH).json()
    assert status["enabled"] is True
    assert status["running"] is False  # session_sync_enabled is off in tests
    assert status["interval_seconds"] == 60


def test_session_detail_rejects_bad_day(monkeypatch, tmp_path):
    app = _session_client(monkeypatch, tmp_path)
    with TestClient(app) as client:
        assert client.get("/api/sessions/not-a-date/call-1", headers=AUTH).status_code == 400


def test_session_detail_404_when_absent(monkeypatch, tmp_path):
    app = _session_client(monkeypatch, tmp_path)
    with TestClient(app) as client:
        response = client.get("/api/sessions/2026-09-14/missing", headers=AUTH)
    assert response.status_code == 404


def test_recording_download_and_stream(monkeypatch, tmp_path):
    _seed_session(tmp_path, recording=True)
    app = _session_client(monkeypatch, tmp_path)
    with TestClient(app) as client:
        download = client.get("/api/sessions/2026-09-14/call-1/recording", headers=AUTH)
        assert download.status_code == 200
        assert download.content == b"ID3audio"
        assert "call-1.mp3" in download.headers["content-disposition"]

        ranged = client.get(
            "/api/sessions/2026-09-14/call-1/recording/stream",
            headers={**AUTH, "Range": "bytes=0-2"},
        )
        assert ranged.status_code == 206
        assert ranged.content == b"ID3"
        assert ranged.headers["content-range"] == "bytes 0-2/8"


def test_recording_missing_returns_404(monkeypatch, tmp_path):
    _seed_session(tmp_path)
    app = _session_client(monkeypatch, tmp_path)
    with TestClient(app) as client:
        assert client.get("/api/sessions/2026-09-14/call-1/recording", headers=AUTH).status_code == 404
        assert (
            client.get("/api/sessions/2026-09-14/call-1/recording/stream", headers=AUTH).status_code
            == 404
        )


def test_recording_url_reports_without_credentials(monkeypatch, tmp_path):
    _seed_session(tmp_path)
    app = _session_client(monkeypatch, tmp_path)
    with TestClient(app) as client:
        payload = client.get("/api/sessions/2026-09-14/call-1/recording/url", headers=AUTH).json()
    assert payload["stored_locally"] is False
    assert payload["provider_url_present"] is False
    assert "api-secret" not in str(payload)
    assert "sip-secret" not in str(payload)


def test_sessions_sync_reports_missing_credentials(monkeypatch, tmp_path):
    pool, _ = _mock_pool()
    monkeypatch.setattr("backend.main.create_pool", lambda _: pool)
    app = create_app(settings(call_session_root=str(tmp_path)))
    with TestClient(app) as client:
        response = client.post("/api/sessions/sync", headers=AUTH)
    assert response.status_code == 503
    assert "VoIP.ms API credentials are not configured" in response.json()["detail"]


def test_sessions_sync_reports_provider_failure(monkeypatch, tmp_path):
    def boom(*args, **kwargs):
        raise RuntimeError("VoIP.ms HTTP 401")

    monkeypatch.setattr("backend.voipms_sessions.sync_voipms_calls", boom)
    app = _session_client(monkeypatch, tmp_path)
    with TestClient(app) as client:
        response = client.post("/api/sessions/sync", headers=AUTH)
    assert response.status_code == 502
    assert "401" in response.json()["detail"]


# ---------------------------- admin token ----------------------------


def _client_from(monkeypatch, peer, **overrides):
    """An app whose peer address we control, so loopback rules can be tested."""
    pool, _ = _mock_pool()
    monkeypatch.setattr("backend.main.create_pool", lambda _: pool)
    return TestClient(create_app(settings(**overrides)), client=peer)


def test_admin_token_is_served_to_a_browser_on_this_machine(monkeypatch):
    with _client_from(monkeypatch, ("127.0.0.1", 51000)) as client:
        response = client.get("/api/admin/token")
    assert response.status_code == 200
    assert response.json() == {"token": "admin-token", "source": "env"}


def test_admin_token_is_served_over_ipv6_loopback(monkeypatch):
    with _client_from(monkeypatch, ("::1", 51000)) as client:
        assert client.get("/api/admin/token").status_code == 200


def test_admin_token_is_never_served_to_a_remote_caller(monkeypatch):
    # Serving the API to anything beyond this machine would otherwise hand the admin token
    # to whoever asked for it, and with it the ability to read every recording.
    with _client_from(monkeypatch, ("203.0.113.7", 51000)) as client:
        response = client.get("/api/admin/token")
    assert response.status_code == 403
    assert "admin-token" not in response.text


def test_admin_token_reports_a_missing_env_value(monkeypatch):
    with _client_from(monkeypatch, ("127.0.0.1", 51000), admin_api_token=SecretStr("")) as client:
        response = client.get("/api/admin/token")
    assert response.status_code == 503
    assert "ADMIN_API_TOKEN" in response.json()["detail"]


def test_admin_token_needs_no_token_of_its_own(monkeypatch):
    # Chicken and egg: the browser cannot send the token in order to ask for the token.
    with _client_from(monkeypatch, ("127.0.0.1", 51000)) as client:
        assert client.get("/api/admin/token").status_code == 200
        assert client.get("/api/admin/token", headers=AUTH).status_code == 200


@pytest.mark.parametrize(
    ("host", "expected"),
    [
        (None, False),
        ("", False),
        ("127.0.0.1", True),
        ("127.0.0.5", True),
        ("::1", True),
        ("10.0.0.5", False),
        ("203.0.113.7", False),
        ("testclient", False),
        ("not-an-address", False),
    ],
)
def test_is_loopback_fails_closed(host, expected):
    from backend.business_api import _is_loopback

    request = Mock()
    request.client = None if host is None else Mock(host=host)
    assert _is_loopback(request) is expected
