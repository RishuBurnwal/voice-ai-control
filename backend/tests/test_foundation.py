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
    monkeypatch.setattr("backend.main.create_pool", lambda _: pool)
    return pool, connection


def test_health_queries_database_and_pool_closes(database):
    pool, connection = database
    with TestClient(create_app(settings())) as client:
        assert client.get("/health").json() == {"status": "ok", "database": "connected"}
        assert client.get("/health/live").json() == {"status": "ok"}
        assert connection.execute.call_count == 2  # Startup and readiness both check SQL.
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


def test_missing_database_configuration_fails(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)
