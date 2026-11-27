"""VoIP.ms is the whole telephony path now: API client, CDR mapping and SIP hand-out.

The API is faked here. What is under test is our own contract - how a rejection is
reported, how a CDR row becomes a session, and what the browser is handed - because those
are the parts a real account cannot tell us in a unit test.
"""

import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.config import Settings
from backend.telephony.voipms_client import VoipMsClient, VoipMsError
from backend.voipms_phone import create_manual_phone_router
from backend.voipms_sessions import summarize_cdr, sync_voipms_calls

AUTH = {"Authorization": "Bearer test-admin"}


class FakeResponse:
    def __init__(self, body, status_code=200):
        self._body = body
        self.status_code = status_code

    def json(self):
        if isinstance(self._body, Exception):
            raise self._body
        return self._body


class FakeSession:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []

    def get(self, url, params=None, timeout=None):
        self.calls.append({"url": url, "params": dict(params or {})})
        return self.responses.pop(0)


def settings(**overrides):
    values = {
        "_env_file": None,
        "voipms_api_username": "api-user@example.invalid",
        "voipms_api_password": "api-secret",
        "voipms_did": "+15550100123",
        "voipms_sip_username": "100001_agent",
        "voipms_sip_password": "sip-secret",
        "voipms_sip_server": "atlanta.voip.ms",
        "admin_api_token": "test-admin",
    }
    values.update(overrides)
    return Settings(**values)


# ------------------------------- API client -------------------------------


def test_a_success_status_is_required_and_credentials_never_appear_in_errors():
    client = VoipMsClient(settings(), session=FakeSession(FakeResponse({"status": "invalid_credentials"})))
    with pytest.raises(VoipMsError) as error:
        client.balance()
    assert "invalid_credentials" in str(error.value)
    assert "api-secret" not in str(error.value)


def test_balance_returns_the_object_and_sends_the_method():
    session = FakeSession(FakeResponse({"status": "success", "balance": {"current_balance": "4.20"}}))
    assert VoipMsClient(settings(), session=session).balance() == {"current_balance": "4.20"}
    assert session.calls[0]["params"]["method"] == "getBalance"
    assert session.calls[0]["params"]["api_username"] == "api-user@example.invalid"


def test_unconfigured_client_refuses_to_call_anything():
    session = FakeSession()
    client = VoipMsClient(settings(voipms_api_username=""), session=session)
    assert client.configured is False
    with pytest.raises(VoipMsError, match="not configured"):
        client.dids()
    assert session.calls == []


def test_http_and_unreadable_responses_are_reported_as_provider_errors():
    for response in (FakeResponse({}, status_code=502), FakeResponse(ValueError("not json"))):
        client = VoipMsClient(settings(), session=FakeSession(response))
        with pytest.raises(VoipMsError):
            client.cdr("2026-01-01", "2026-01-02")


# ------------------------------- CDR mapping -------------------------------


def test_an_inbound_cdr_keeps_the_caller_and_the_number():
    summary = summarize_cdr(
        {
            "uniqueid": "1740000000.1",
            "type": "incoming",
            "caller": "15551234567",
            "destination": "",
            "did": "15550100123",
            "date": "2026-01-02 10:00:00",
            "seconds": "42",
            "disposition": "ANSWERED",
        }
    )
    assert summary["call_id"] == "1740000000.1"
    assert summary["direction"] == "inbound"
    assert summary["from_number"] == "15551234567"
    assert summary["to_number"] == "15550100123"
    assert summary["duration_seconds"] == 42
    assert summary["created_at"] == "2026-01-02T10:00:00"
    assert summary["provider"] == "voipms"


def test_an_outbound_cdr_names_this_line_as_the_caller():
    summary = summarize_cdr(
        {"uniqueid": "1740000000.2", "type": "outgoing", "caller": "15550100123",
         "destination": "15559876543", "seconds": "", "disposition": "NO ANSWER"},
        default_did="15550100123",
    )
    assert summary["direction"] == "outbound"
    assert summary["from_number"] == "15550100123"
    assert summary["to_number"] == "15559876543"
    assert summary["duration_seconds"] == 0
    assert summary["ended_reason"] == "NO ANSWER"


# ------------------------------ session writing -----------------------------


class FakeClient:
    def __init__(self, records):
        self.records = records
        self.settings = settings()

    def cdr(self, **kwargs):
        return self.records


def test_a_sync_writes_one_session_folder_per_call(tmp_path):
    records = [
        {"uniqueid": "a1", "type": "incoming", "caller": "15551234567", "did": "15550100123",
         "date": "2026-01-02 10:00:00", "seconds": "30", "disposition": "ANSWERED"},
        {"uniqueid": "a2", "type": "outgoing", "destination": "15559876543", "did": "15550100123",
         "date": "2026-01-02 11:00:00", "seconds": "0", "disposition": "NO ANSWER"},
    ]
    counts = sync_voipms_calls(FakeClient(records), tmp_path, default_did="15550100123")
    assert counts["synced"] == 2
    saved = json.loads((tmp_path / "2026-01-02" / "a1" / "session.json").read_text(encoding="utf-8"))
    assert saved["from_number"] == "15551234567"
    assert saved["provider"] == "voipms"
    # VoIP.ms has no transcript API, and the file must say so rather than imply one.
    assert saved["transcript"] == ""
    assert (tmp_path / "2026-01-02" / "a1" / "transcript.md").is_file()


def test_a_row_without_an_id_is_skipped(tmp_path):
    counts = sync_voipms_calls(FakeClient([{"type": "incoming"}]), tmp_path)
    assert counts["synced"] == 0
    assert list(tmp_path.glob("*/*/session.json")) == []


# --------------------------- browser SIP hand-out ---------------------------


def client_for(settings_kwargs, host="127.0.0.1", headers=None):
    app = FastAPI()
    app.include_router(create_manual_phone_router(settings(**settings_kwargs)))
    kwargs = {"client": (host, 50000)} if host else {}
    return TestClient(app, headers=headers or AUTH, **kwargs)


def test_register_hands_the_browser_a_wss_endpoint_and_not_the_api_password():
    with client_for({}) as client:
        response = client.post("/api/manual-phone/register")
    assert response.status_code == 200
    body = response.json()
    assert body["sip_info"]["websocket"] == "wss://atlanta.voip.ms:8089/ws"
    assert body["sip_info"]["username"] == "100001_agent"
    assert body["sip_info"]["caller_id"] == "+15550100123"
    assert "api-secret" not in response.text
    assert body["permissions"]["inbound_number"] == "+15550100123"


def test_register_refuses_a_non_loopback_caller():
    with client_for({}, host="203.0.113.9") as client:
        assert client.post("/api/manual-phone/register").status_code == 403


def test_register_requires_the_admin_token():
    app = FastAPI()
    app.include_router(create_manual_phone_router(settings()))
    with TestClient(app, client=("127.0.0.1", 50000)) as client:
        assert client.post("/api/manual-phone/register").status_code == 401


def test_a_missing_subaccount_is_named_rather_than_half_configured():
    with client_for({"voipms_sip_username": ""}) as client:
        response = client.post("/api/manual-phone/register")
    assert response.status_code == 409
    assert "VOIPMS_SIP_USERNAME" in response.json()["detail"]
