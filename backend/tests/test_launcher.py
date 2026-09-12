"""Launcher orchestration tests; Docker itself is not simulated as verified."""

import subprocess
from unittest.mock import Mock

import pytest

import main as launcher


@pytest.fixture
def setup_launcher(tmp_path, monkeypatch):
    monkeypatch.setattr(launcher, "ROOT", tmp_path)
    monkeypatch.setattr(launcher.shutil, "which", lambda _: "docker")
    (tmp_path / ".env").write_text("# test configuration\n")
    run = Mock(return_value=subprocess.CompletedProcess([], 0))
    monkeypatch.setattr(launcher.subprocess, "run", run)
    return tmp_path, run


def test_missing_setup_does_not_launch(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(launcher, "ROOT", tmp_path)
    monkeypatch.setattr(launcher.shutil, "which", lambda _: None)
    run = Mock()
    monkeypatch.setattr(launcher.subprocess, "run", run)
    assert launcher.main(["--docker"]) == 1
    error = capsys.readouterr().err
    assert "Docker was not found" in error
    assert "Missing .env" in error
    run.assert_not_called()
    assert not (tmp_path / ".env").exists()


def test_check_does_not_start_services(setup_launcher):
    _, run = setup_launcher
    assert launcher.main(["--docker", "--check"]) == 0
    assert run.call_count == 3
    assert all("up" not in call.args[0] for call in run.call_args_list)


def test_start_uses_project_directory_and_waits_for_stack(setup_launcher, monkeypatch, tmp_path):
    root, run = setup_launcher
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    assert launcher.main(["--docker"]) == 0
    command = run.call_args.args[0]
    assert command[:4] == ["docker", "compose", "--file", str(root / "compose.yaml")]
    assert command[4:] == ["up", "--build", "--detach", "--wait", "--wait-timeout", "180"]
    assert all(call.kwargs["cwd"] == root for call in run.call_args_list)
    assert (root / ".env").read_text() == "# test configuration\n"


@pytest.mark.parametrize("failed_check", [0, 1, 2])
def test_failed_preflight_stops_without_leaking_output(setup_launcher, capsys, failed_check):
    _, run = setup_launcher
    run.side_effect = [subprocess.CompletedProcess([], 0)] * failed_check + [
        subprocess.CompletedProcess([], 1, stdout="private-secret", stderr="private-secret")
    ]
    assert launcher.main(["--docker"]) == 1
    assert run.call_count == failed_check + 1
    output = capsys.readouterr()
    assert "private-secret" not in output.out + output.err


def test_startup_failure_is_not_reported_as_success(setup_launcher, capsys):
    _, run = setup_launcher
    run.side_effect = [subprocess.CompletedProcess([], 0)] * 3 + [subprocess.CompletedProcess([], 7)]
    assert launcher.main(["--docker"]) == 7
    assert "Dashboard:" not in capsys.readouterr().out


@pytest.mark.parametrize("error", [OSError("denied"), subprocess.TimeoutExpired("docker", 30)])
def test_docker_errors_are_actionable(setup_launcher, error, capsys):
    _, run = setup_launcher
    run.side_effect = error
    assert launcher.main(["--docker"]) == 1
    assert "Docker" in capsys.readouterr().err


def test_default_launch_uses_local_mode(monkeypatch):
    local = Mock(return_value=0)
    monkeypatch.setattr(launcher, "run_local", local)
    assert launcher.main([]) == 0
    local.assert_called_once_with(False, False)


def test_local_smoke_mode(monkeypatch):
    local = Mock(return_value=0)
    monkeypatch.setattr(launcher, "run_local", local)
    assert launcher.main(["--smoke-test"]) == 0
    local.assert_called_once_with(False, True)
