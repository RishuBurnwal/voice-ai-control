from contextlib import contextmanager
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError

from backend.config import Settings
from backend.main import create_app


def settings():
    return Settings(_env_file=None, database_url=SecretStr("postgresql://test:test@localhost/test"))


@pytest.fixture
def database(monkeypatch):
    pool = Mock()
    connection = Mock()
    connection.execute.return_value.fetchone.return_value = (1,)

    @contextmanager
    def acquire():
        yield connection

    pool.connection.side_effect = acquire
    connection.transaction.return_value.__enter__ = Mock(return_value=None)
    connection.transaction.return_value.__exit__ = Mock(return_value=False)
    connection.execute.return_value.description = []
    monkeypatch.setattr("backend.main.create_pool", lambda _: pool)
    return pool, connection


def test_health_queries_database_and_pool_closes(database):
    pool, connection = database
    with TestClient(create_app(settings())) as client:
        assert client.get("/health").json() == {"status": "ok", "database": "connected"}
        assert client.get("/health/live").json() == {"status": "ok"}
        assert connection.execute.call_count >= 2  # Startup health, schema, and readiness.
        pool.wait.assert_called_once_with(timeout=20)
    pool.close.assert_called_once()


def test_readiness_reports_outage_without_leaking_details(database):
    _, connection = database
    with TestClient(create_app(settings())) as client:
        connection.execute.side_effect = RuntimeError("password=do-not-expose")
        response = client.get("/health")
        assert response.status_code == 503
        assert response.json() == {"status": "unavailable", "database": "unavailable"}
        assert "do-not-expose" not in response.text
        assert client.get("/health/live").status_code == 200


def test_startup_failure_closes_pool(database):
    pool, _ = database
    pool.wait.side_effect = TimeoutError("database unavailable")
    with pytest.raises(TimeoutError), TestClient(create_app(settings())):
        pytest.fail("Server must not start when the database is unavailable")
    pool.close.assert_called_once()


def test_sql_failure_at_startup_closes_pool(database):
    pool, connection = database
    connection.execute.side_effect = RuntimeError("database unavailable")
    with pytest.raises(RuntimeError), TestClient(create_app(settings())):
        pytest.fail("Server must not start without a successful query")
    pool.close.assert_called_once()


def test_cors_only_allows_configured_origin(database):
    with TestClient(create_app(settings())) as client:
        for origin, expected in [("http://localhost:3000", 200), ("https://untrusted.example", 400)]:
            response = client.options("/health", headers={
                "Origin": origin, "Access-Control-Request-Method": "GET",
            })
            assert response.status_code == expected


def test_rejects_non_postgres_without_printing_secret():
    with pytest.raises(ValidationError) as caught:
        Settings(_env_file=None, database_url="mysql://user:private-password@localhost/db")
    assert "private-password" not in str(caught.value)


@pytest.mark.parametrize("method", ["PUT", "DELETE"])
def test_cors_allows_authorized_dashboard_edit_methods(database, method):
    with TestClient(create_app(settings())) as client:
        response = client.options("/api/soul", headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": method,
            "Access-Control-Request-Headers": "authorization,content-type",
        })
        assert response.status_code == 200
        assert method in response.headers["access-control-allow-methods"]
        assert client.options("/api/soul", headers={
            "Origin": "https://untrusted.example",
            "Access-Control-Request-Method": method,
        }).status_code == 400


def test_missing_database_configuration_defaults_to_native_sqlite(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert Settings(_env_file=None).database_url.get_secret_value() == "sqlite:///data/voice-agent.db"


def test_request_correlation_is_bounded_and_safe(database):
    from backend.logging_config import correlation_id
    with TestClient(create_app(settings())) as client:
        assert client.get("/health/live", headers={"X-Request-ID": "request-123"}).headers["X-Request-ID"] == "request-123"
        generated = client.get("/health/live", headers={"X-Request-ID": "private?token=secret"}).headers["X-Request-ID"]
        assert len(generated) == 32
        assert "secret" not in generated
    assert correlation_id.get() == ""


def test_json_logs_mask_credentials_numeric_ids_and_exception_values():
    import json
    import logging
    from backend.logging_config import JSONFormatter
    record = logging.LogRecord("backend", logging.INFO, "", 0, "password=private-value Bearer private-token account 1234 5678 9012 email user@example.com", (), None)
    data = JSONFormatter().format(record)
    assert all(value not in data for value in ("private-value", "private-token", "1234 5678 9012", "user@example.com"))
    assert json.loads(data)["level"] == "INFO"
    try:
        raise RuntimeError("private-error-value")
    except RuntimeError:
        import sys
        record.exc_info = sys.exc_info()
        data = JSONFormatter().format(record)
    assert "private-error-value" not in data
    assert json.loads(data)["error_type"] == "RuntimeError"


def test_service_readiness_requires_admin_and_never_assumes_presence_is_health(database, monkeypatch):
    from backend.provider_health import ProviderHealth
    probe = Mock(return_value={"checks": {"stt": {"status": "missing_configuration"}}, "live_call_verified": False})
    monkeypatch.setattr(ProviderHealth, "report", lambda _: probe())
    configured = settings()
    configured.admin_api_token = SecretStr("synthetic-admin")
    with TestClient(create_app(configured)) as client:
        assert client.get("/healthz").status_code == 200
        assert client.get("/readyz").status_code == 401
        probe.assert_not_called()
        response = client.get("/readyz", headers={"Authorization": "Bearer synthetic-admin"})
        assert response.status_code == 503
        assert response.json()["ready"] is False
        assert response.json()["checks"]["database"]["status"] == "healthy"
