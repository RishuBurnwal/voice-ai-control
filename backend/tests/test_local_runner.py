from pathlib import Path
import socket

from dotenv import dotenv_values
import pytest

from backend.local_runner import ensure_env, require_free_port, wait_ready


@pytest.fixture
def project(tmp_path):
    template = Path(__file__).resolve().parents[2] / ".env.example"
    (tmp_path / ".env.example").write_text(template.read_text(encoding="utf-8"), encoding="utf-8")
    return tmp_path


def test_first_start_creates_matching_private_database_settings(project):
    assert ensure_env(project)
    config = dotenv_values(project / ".env")
    assert config["LOCAL_POSTGRES"] == "true"
    assert len(config["POSTGRES_PASSWORD"]) >= 32
    assert config["DATABASE_URL"] == f"postgresql://{config['POSTGRES_USER']}:{config['POSTGRES_PASSWORD']}@127.0.0.1:55432/ivr"
    assert config["TWILIO_AUTH_TOKEN"] == ""
    assert config["APPOINTMENTS_FILE"] == "data/appointments.xlsx"


def test_restart_keeps_existing_credentials(project):
    ensure_env(project)
    original = (project / ".env").read_bytes()
    assert not ensure_env(project)
    assert (project / ".env").read_bytes() == original


def test_missing_env_does_not_reset_existing_database(project):
    data = project / "data/postgres"
    data.mkdir(parents=True)
    (data / "existing-records").write_text("keep me")
    with pytest.raises(RuntimeError, match="Restore its original"):
        ensure_env(project)
    assert (data / "existing-records").read_text() == "keep me"
    assert not (project / ".env").exists()


def test_running_service_is_not_replaced():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        with pytest.raises(RuntimeError, match="already in use"):
            require_free_port(listener.getsockname()[1])


def test_service_failure_prevents_false_success():
    class FailedProcess:
        def poll(self):
            return 1

    with pytest.raises(RuntimeError, match="exited during startup"):
        wait_ready("http://127.0.0.1:8000/health", [FailedProcess()])
