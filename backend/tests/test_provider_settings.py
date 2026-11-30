from unittest.mock import patch

import pytest
from dotenv import dotenv_values
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.config import Settings
from backend.provider_settings import create_provider_router

AUTH = {"Authorization": "Bearer test-admin"}


@pytest.fixture
def configured(tmp_path):
    path = tmp_path / ".env"
    path.write_text("DATABASE_URL='postgresql://keep:private@localhost/test'\nOTHER=preserved\n", encoding="utf-8")
    settings = Settings(_env_file=None, database_url="postgresql://test:test@localhost/test", admin_api_token="test-admin")
    app = FastAPI()
    app.include_router(create_provider_router(settings, path))
    with TestClient(app) as client:
        yield client, path, settings


PAYLOAD = {"provider": "voipms", "credentials": {
    "VOIPMS_API_USERNAME": "api-user@example.invalid",
    "VOIPMS_API_PASSWORD": "synthetic-secret",
    "VOIPMS_DID": "+15550100123",
    "VOIPMS_SIP_USERNAME": "100001_agent",
    "VOIPMS_SIP_PASSWORD": "synthetic-sip-secret",
    "VOIPMS_SIP_SERVER": "atlanta.voip.ms",
}}


def test_voipms_is_selectable_and_updates_live_settings(configured):
    client, path, settings = configured
    response = client.post("/api/settings/provider", json=PAYLOAD, headers=AUTH)
    assert response.status_code == 200
    assert response.json() == {"ok": True, "provider": "voipms"}
    values = dotenv_values(path)
    assert values["TELEPHONY_PROVIDER"] == "voipms"
    assert values["VOIPMS_SIP_PASSWORD"] == "synthetic-sip-secret"
    # The running process must pick the new credentials up without a restart.
    assert settings.voipms_sip_password.get_secret_value() == "synthetic-sip-secret"
    assert settings.telephony_provider == "voipms"
    active = client.get("/api/settings/provider")
    assert active.json() == {"provider": "voipms", "phone_number": "+15550100123"}
    assert "synthetic-secret" not in active.text + response.text
    assert "synthetic-sip-secret" not in active.text + response.text


def test_catalog_is_public_and_never_contains_credentials(configured):
    client, *_ = configured
    response = client.get("/api/providers")
    assert response.status_code == 200
    assert {item["id"] for item in response.json()} == {"voipms"}
    assert "synthetic-secret" not in response.text
    assert client.get("/api/settings/provider").json() == {"provider": None, "phone_number": None}


def test_save_requires_auth_and_preserves_file(configured):
    client, path, *_ = configured
    original = path.read_bytes()
    for headers in ({}, {"Authorization": "Bearer incorrect"}):
        assert client.post("/api/settings/provider", json=PAYLOAD, headers=headers).status_code == 401
        assert path.read_bytes() == original


def test_save_persists_reloads_and_redacts(configured):
    client, path, settings = configured
    response = client.post("/api/settings/provider", json=PAYLOAD, headers=AUTH)
    assert response.status_code == 200
    values = dotenv_values(path)
    assert values["OTHER"] == "preserved"
    assert values["DATABASE_URL"] == "postgresql://keep:private@localhost/test"
    assert values["VOIPMS_API_PASSWORD"] == "synthetic-secret"
    assert settings.voipms_api_password.get_secret_value() == "synthetic-secret"
    active = client.get("/api/settings/provider")
    assert active.json() == {"provider": "voipms", "phone_number": "+15550100123"}
    assert "synthetic-secret" not in active.text + response.text


@pytest.mark.parametrize("payload", [None, [], {}, {"provider": "unknown", "credentials": {}},
    {"provider": "voipms", "credentials": {**PAYLOAD["credentials"], "DATABASE_URL": "injected"}},
    {"provider": "voipms", "credentials": {**PAYLOAD["credentials"], "VOIPMS_SIP_PASSWORD": ""}}])
def test_invalid_input_does_not_modify_configuration(configured, payload):
    client, path, *_ = configured
    original = path.read_bytes()
    assert client.post("/api/settings/provider", json=payload, headers=AUTH).status_code == 400
    assert path.read_bytes() == original


def test_failed_replace_preserves_configuration_and_cleans_temporary(configured):
    client, path, *_ = configured
    original = path.read_bytes()
    with patch("backend.provider_settings.os.replace", side_effect=PermissionError("private detail")):
        response = client.post("/api/settings/provider", json=PAYLOAD, headers=AUTH)
    assert response.status_code == 503
    assert "private detail" not in response.text
    assert path.read_bytes() == original
    assert not list(path.parent.glob(".env-*.tmp"))


def test_oversized_request_is_rejected(configured):
    client, *_ = configured
    assert client.post("/api/settings/provider", content=b"x" * 65537, headers=AUTH).status_code == 413
