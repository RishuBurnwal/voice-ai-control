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


def test_first_start_defaults_to_native_sqlite(project):
    assert ensure_env(project)
    config = dotenv_values(project / ".env")
    assert config["LOCAL_POSTGRES"] == "false"
    assert config["DATABASE_URL"] == "sqlite:///data/voice-agent.db"
    assert config["VOIPMS_API_PASSWORD"] == ""
    assert config["TELEPHONY_PROVIDER"] == "voipms"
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


@pytest.mark.parametrize("answer", [False, True])
def test_port_recovery_requires_explicit_yes(monkeypatch, answer):
    from backend import port_conflicts
    events = []

    class Owner:
        def __init__(self, pid):
            self.pid, self.name = pid, "synthetic-listener"

        def stop(self):
            events.append("stopped")

        def close(self):
            events.append("closed")

    monkeypatch.setattr(port_conflicts.sys, "platform", "win32")
    monkeypatch.setattr(port_conflicts, "port_owners", lambda *args: {12345})
    monkeypatch.setattr(port_conflicts, "WindowsProcess", Owner)
    monkeypatch.setattr(port_conflicts, "confirm_stop", lambda *args: answer)
    if answer:
        port_conflicts.release_port(40001, "tcp")
        assert events == ["stopped", "closed"]
    else:
        with pytest.raises(RuntimeError, match="left unchanged"):
            port_conflicts.release_port(40001, "tcp")
        assert events == ["closed"]


def test_changed_owner_is_not_killed(monkeypatch):
    from backend import port_conflicts
    owners = iter([{12345}, {54321}])
    events = []

    class Owner:
        def __init__(self, pid):
            self.pid, self.name = pid, "synthetic-listener"

        def stop(self):
            pytest.fail("Changed port owners must never be killed")

        def close(self):
            events.append("closed")

    monkeypatch.setattr(port_conflicts.sys, "platform", "win32")
    monkeypatch.setattr(port_conflicts, "port_owners", lambda *args: next(owners))
    monkeypatch.setattr(port_conflicts, "WindowsProcess", Owner)
    monkeypatch.setattr(port_conflicts, "confirm_stop", lambda *args: True)
    with pytest.raises(RuntimeError, match="owner changed"):
        port_conflicts.release_port(40001, "tcp")
    assert events == ["closed"]


@pytest.mark.parametrize("protocol", ["tcp", "udp"])
def test_confirmed_owner_release_allows_new_bind(monkeypatch, protocol):
    from backend import port_conflicts
    kind = socket.SOCK_DGRAM if protocol == "udp" else socket.SOCK_STREAM
    with socket.socket(socket.AF_INET, kind) as listener:
        listener.bind(("127.0.0.1", 0))
        if protocol == "tcp":
            listener.listen()
        port = listener.getsockname()[1]
        calls = []

        def release(actual_port, actual_protocol):
            calls.append((actual_port, actual_protocol))
            listener.close()

        monkeypatch.setattr(port_conflicts, "release_port", release)
        require_free_port(port, confirm=True, protocol=protocol)
        assert calls == [(port, protocol)]
        with socket.socket(socket.AF_INET, kind) as replacement:
            replacement.bind(("127.0.0.1", port))


@pytest.mark.parametrize("dialog_result,approved", [(0, False), (7, False), (6, True)])
def test_native_confirmation_defaults_to_no(monkeypatch, dialog_result, approved):
    from backend import port_conflicts
    calls = []

    class MessageBox:
        def __call__(self, parent, message, title, flags):
            calls.append((message, flags))
            return dialog_result

    class Dialog:
        MessageBoxW = MessageBox()

    class Owner:
        pid, name = 12345, "synthetic-listener"

    monkeypatch.setattr(port_conflicts.ctypes, "WinDLL", lambda *args, **kwargs: Dialog(), raising=False)
    assert port_conflicts.confirm_stop(40001, "tcp", [Owner()]) is approved
    assert "40001" in calls[0][0] and "12345" in calls[0][0]
    assert calls[0][1] & 0x100  # The second button, No, is the default.


def test_livekit_policy_block_allows_browser_fallback(monkeypatch, capsys):
    from backend import local_runner
    error=OSError('blocked');error.winerror=4551
    def blocked(*args,**kwargs):raise error
    monkeypatch.setattr(local_runner.subprocess,'Popen',blocked)
    assert local_runner.launch_local_livekit(['synthetic-livekit']) is None
    assert 'SmallWebRTC' in capsys.readouterr().out
    error.winerror=5
    with pytest.raises(OSError):local_runner.launch_local_livekit(['synthetic-livekit'])
