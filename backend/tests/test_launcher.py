"""Native launcher orchestration; no cloud services or user data are modified."""
import subprocess
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

import main as launcher


def test_missing_node_does_not_create_environment(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(launcher, "ROOT", tmp_path)
    monkeypatch.setattr(launcher.shutil, "which", lambda _: None)
    run = Mock()
    monkeypatch.setattr(launcher.subprocess, "run", run)
    assert launcher.main([]) == 1
    assert "Node.js" in capsys.readouterr().err
    run.assert_not_called()
    assert not (tmp_path / ".env").exists()


def test_check_in_the_venv_reports_ready_without_starting_services(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(launcher, "ensure_venv", lambda: Path(sys.executable))
    monkeypatch.setattr(launcher.shutil, "which", lambda _: "available")
    stack = Mock(return_value=0)
    monkeypatch.setattr(launcher, "start_stack", stack)
    monkeypatch.setattr(launcher, "ROOT", tmp_path)
    assert launcher.main(["--check"]) == 0
    assert "Environment OK" in capsys.readouterr().out
    stack.assert_not_called()


def test_failed_dependency_probe_is_reported_without_echoing_output(monkeypatch, capsys):
    """A probe that fails must not install anything and must not print what it printed."""
    monkeypatch.setattr(launcher, "ensure_venv", lambda: Path(sys.executable))
    monkeypatch.setattr(launcher.shutil, "which", lambda _: "available")

    def boom():
        raise subprocess.CalledProcessError(1, "probe", output="private-secret")

    monkeypatch.setattr(launcher, "ensure_venv", boom)
    assert launcher.main(["--check"]) == 1
    assert "private-secret" not in capsys.readouterr().err


@pytest.mark.parametrize("error", [OSError("private-secret"), subprocess.TimeoutExpired("probe", 30)])
def test_setup_failure_does_not_echo_private_output(monkeypatch, error, capsys):
    monkeypatch.setattr(launcher, "ensure_venv", lambda: (_ for _ in ()).throw(error))
    monkeypatch.setattr(launcher.shutil, "which", lambda _: "available")
    assert launcher.main(["--check"]) == 1
    assert "private-secret" not in capsys.readouterr().err


def test_service_failure_exit_code_is_preserved(monkeypatch, tmp_path):
    """The launcher re-executes inside the venv; that child's exit code is the answer."""
    binary = tmp_path / ".venv" / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    monkeypatch.setattr(launcher, "ensure_venv", lambda: binary)
    monkeypatch.setattr(launcher.shutil, "which", lambda _: "available")
    run = Mock(return_value=subprocess.CompletedProcess([], 7))
    monkeypatch.setattr(launcher.subprocess, "run", run)
    assert launcher.main([]) == 7


def test_default_launch_starts_the_stack(monkeypatch):
    monkeypatch.setattr(launcher, "ensure_venv", lambda: Path(sys.executable))
    monkeypatch.setattr(launcher.shutil, "which", lambda _: "available")
    stack = Mock(return_value=0)
    monkeypatch.setattr(launcher, "start_stack", stack)
    assert launcher.main([]) == 0
    stack.assert_called_once_with(8000, 3000, 7860, False)


def test_local_smoke_mode(monkeypatch):
    monkeypatch.setattr(launcher, "ensure_venv", lambda: Path(sys.executable))
    monkeypatch.setattr(launcher.shutil, "which", lambda _: "available")
    stack = Mock(return_value=0)
    monkeypatch.setattr(launcher, "start_stack", stack)
    assert launcher.main(["--smoke-test"]) == 0
    stack.assert_called_once_with(8000, 3000, 7860, True)


def test_check_and_smoke_test_cannot_be_combined():
    with pytest.raises(SystemExit) as error:
        launcher.main(["--check", "--smoke-test"])
    assert error.value.code == 2


def test_no_docker_launch_path():
    with pytest.raises(SystemExit) as error:
        launcher.main(["--docker"])
    assert error.value.code == 2
