"""The app now has one provider, and the surfaces that belonged to the others stay gone.

These tests pin that boundary from the outside, because the failure is silent: a route that
quietly survives a removal keeps a second way into the same behaviour, and no single
response body would reveal it.
"""

from contextlib import contextmanager
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from backend.config import Settings
from backend.main import create_app

AUTH = {"Authorization": "Bearer admin-token"}


def settings(**overrides):
    options = {
        "database_url": SecretStr("postgresql://test:test@localhost/test"),
        "admin_api_token": SecretStr("admin-token"),
        "session_sync_enabled": False,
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
    return pool


def client_for(monkeypatch, **overrides):
    monkeypatch.setattr("backend.main.create_pool", lambda _: _mock_pool())
    return TestClient(create_app(settings(**overrides)))


@pytest.mark.parametrize("path", [
    "/api/calls/live",
    "/api/calls/{call_id}/control",
    "/api/calls/{call_id}/hangup",
    "/api/softphone/config",
    "/api/soul/push",
    "/webhooks/vapi/events",
])
def test_routes_of_the_removed_providers_are_not_mounted(monkeypatch, path):
    """VoIP.ms drives none of these, so the route must be absent, not merely refused.

    Asserted against the route table rather than by calling each one: after the removal
    "/api/calls/live" is just an unknown call id, and a request to it would prove nothing
    about whether a live-calls endpoint still exists.
    """
    with client_for(monkeypatch, telephony_provider="voipms") as client:
        schema = client.get("/openapi.json").json()
    assert path not in schema["paths"]


def test_placing_an_outbound_call_is_gone_while_reading_calls_remains(monkeypatch):
    with client_for(monkeypatch, telephony_provider="voipms") as client:
        schema = client.get("/openapi.json").json()
    # The collection is still readable; only the ability to dial through it is gone.
    assert "get" in schema["paths"]["/api/calls"]
    assert "post" not in schema["paths"]["/api/calls"]


def test_the_selected_provider_is_reported_with_its_own_number(monkeypatch):
    with client_for(
        monkeypatch,
        telephony_provider="voipms",
        voipms_api_username="api-user@example.invalid",
        voipms_api_password=SecretStr("api-secret"),
        voipms_did="+15550100123",
        voipms_sip_username="100001_agent",
        voipms_sip_password=SecretStr("sip-secret"),
        voipms_sip_server="atlanta.voip.ms",
    ) as client:
        assert client.get("/api/settings/provider").json() == {
            "provider": "voipms",
            "phone_number": "+15550100123",
        }


def test_an_incompletely_configured_provider_is_not_reported_as_active(monkeypatch):
    """A half-filled provider must not name the number it cannot actually answer on."""
    with client_for(
        monkeypatch, telephony_provider="voipms", voipms_did="+15550100123"
    ) as client:
        assert client.get("/api/settings/provider").json() == {
            "provider": None, "phone_number": None
        }


def test_provider_catalogue_exposes_capabilities_without_credentials(monkeypatch):
    with client_for(monkeypatch, telephony_provider="voipms") as client:
        catalogue = {item["id"]: item for item in client.get("/api/providers").json()}
    assert set(catalogue) == {"voipms"}
    # VoIP.ms carries the number and its call detail records; this app runs the assistant,
    # so the provider declares neither voice_ai nor live_control nor soul_push.
    assert catalogue["voipms"]["capabilities"] == ["number_inventory", "session_sync"]


@pytest.mark.parametrize("provider", ["unsupported", ""])
def test_a_provider_with_no_call_history_refuses_to_sync(monkeypatch, provider):
    with client_for(monkeypatch, telephony_provider=provider) as client:
        assert client.post("/api/sessions/sync", headers=AUTH).status_code == 409


def test_a_capable_but_unconfigured_provider_reports_why_it_cannot_sync(monkeypatch):
    """503 says "not configured"; 409 would wrongly say the work is unsupported."""
    with client_for(
        monkeypatch, telephony_provider="voipms", voipms_did="+15550100123"
    ) as client:
        response = client.post("/api/sessions/sync", headers=AUTH)
        assert response.status_code == 503
        assert "VoIP.ms" in response.json()["detail"]
