"""One command starts Postgres, API, dashboard, and the local voice worker."""

from __future__ import annotations

import argparse
from contextlib import ExitStack
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parent
NO_WINDOW = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0


def venv_python() -> Path:
    return ROOT / ".venv" / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")


def ensure_venv() -> Path:
    python = venv_python()
    if not python.is_file():
        creator = (
            [shutil.which("py"), "-3.12"]
            if sys.platform == "win32" and shutil.which("py")
            else [sys.executable]
        )
        subprocess.run(creator + ["-m", "venv", str(ROOT / ".venv")], cwd=ROOT, check=True, timeout=120)
    probe = subprocess.run(
        [
            str(python),
            "-c",
            "import uvicorn, psycopg, psycopg_pool, pydantic_settings, requests, dotenv",
        ],
        cwd=ROOT,
        capture_output=True,
        timeout=30,
    )
    if probe.returncode:
        uv = shutil.which("uv")
        installer = [uv, "pip", "install", "--python", str(python)] if uv else [str(python), "-m", "pip", "install"]
        req = ROOT / "backend" / "requirements-voice.txt"
        if not req.is_file():
            req = ROOT / "backend" / "requirements.txt"
        subprocess.run(installer + ["-r", str(req)], cwd=ROOT, check=True, timeout=600)
    return python


def wait_http(url: str, processes: list[subprocess.Popen], timeout: int = 90) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if any(process.poll() is not None for process in processes):
            raise RuntimeError("A service exited during startup. See data/logs/.")
        try:
            with urllib.request.urlopen(url, timeout=2) as response:
                if 200 <= response.status < 400:
                    return
        except (OSError, ValueError, urllib.error.URLError):
            pass
        time.sleep(0.25)
    raise RuntimeError(f"Timed out waiting for {url}. See data/logs/.")


def start_stack(api_port: int, dashboard_port: int, voice_port: int, smoke_test: bool) -> int:
    from dotenv import dotenv_values

    from backend.config import Settings
    from backend.database import check_database, create_pool
    from backend.local_runner import require_free_port, start_database, stop_process

    env_file = ROOT / ".env"
    if not env_file.is_file():
        from backend.local_runner import ensure_env

        ensure_env(ROOT)
        print("Created .env. Add provider keys, then run python main.py again.", flush=True)

    environment = os.environ.copy()
    environment.update({key: value for key, value in dotenv_values(env_file).items() if value is not None})
    environment["VOICE_ENV_FILE"] = str(env_file)
    environment["VOICE_PORT"] = str(voice_port)
    environment["VITE_IVR_API_URL"] = f"http://127.0.0.1:{api_port}"
    environment["CORS_ORIGINS"] = json.dumps(
        [f"http://127.0.0.1:{dashboard_port}", f"http://localhost:{dashboard_port}"]
    )
    url = environment.get("DATABASE_URL", "")
    if not url:
        raise RuntimeError("Set DATABASE_URL in .env before starting.")

    for port in (api_port, dashboard_port, voice_port):
        require_free_port(port, confirm=True)

    if not (ROOT / "node_modules/vite/bin/vite.js").is_file():
        print("Installing dashboard dependencies...", flush=True)
        subprocess.run(
            [shutil.which("npm.cmd") or "npm", "ci"],
            cwd=ROOT,
            check=True,
            timeout=300,
            creationflags=NO_WINDOW,
        )

    logs = ROOT / "data" / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    dashboard_js = ROOT / ".output" / "server" / "index.mjs"
    if not dashboard_js.is_file():
        print("Building the dashboard...", flush=True)
        with (logs / "dashboard-build.log").open("a", encoding="utf-8") as build_log:
            subprocess.run(
                [shutil.which("node"), str(ROOT / "node_modules/vite/bin/vite.js"), "build"],
                cwd=ROOT,
                env=environment,
                check=True,
                stdout=build_log,
                stderr=subprocess.STDOUT,
                timeout=300,
                creationflags=NO_WINDOW,
            )

    with ExitStack() as stack:
        if url.startswith("postgres"):
            pg_log = stack.enter_context((logs / "postgres-setup.log").open("a", encoding="utf-8"))
            print("Starting PostgreSQL...", flush=True)
            start_database(ROOT, url, stack, pg_log)

        pool = create_pool(Settings(_env_file=env_file))
        try:
            pool.open()
            pool.wait(timeout=20)
            check_database(pool)
        finally:
            pool.close()

        processes: list[subprocess.Popen] = []
        commands = [
            (
                "api",
                [
                    sys.executable,
                    "-m",
                    "uvicorn",
                    "backend.main:create_app",
                    "--factory",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    str(api_port),
                    "--ws-max-size",
                    "16384",
                    "--ws-max-queue",
                    "16",
                    "--log-config",
                    "backend/logging.json",
                ],
            ),
            ("dashboard", [shutil.which("node"), str(dashboard_js)]),
            (
                "voice",
                [sys.executable, "-X", "utf8", "-u", "-m", "backend.voice.local", "--port", str(voice_port)],
            ),
        ]
        if environment.get("VOIPMS_SIP_USERNAME") and environment.get("VOIPMS_SIP_PASSWORD"):
            # The carrier delivers calls to whoever last registered, so this process has to
            # stay up for inbound calls to reach the agent at all.
            commands.append(
                ("sip", [sys.executable, "-X", "utf8", "-u", "-m", "backend.voice.sip_bridge"]),
            )
        for name, command in commands:
            log = stack.enter_context((logs / f"{name}.log").open("a", encoding="utf-8"))
            service_env = (
                {**environment, "HOST": "127.0.0.1", "PORT": str(dashboard_port)}
                if name == "dashboard"
                else environment
            )
            process = subprocess.Popen(
                command,
                cwd=ROOT,
                env=service_env,
                stdout=log,
                stderr=subprocess.STDOUT,
                creationflags=NO_WINDOW,
            )
            stack.callback(stop_process, process)
            processes.append(process)

        wait_http(f"http://127.0.0.1:{api_port}/health", processes)
        wait_http(f"http://127.0.0.1:{dashboard_port}/", processes)
        wait_http(f"http://127.0.0.1:{voice_port}/", processes)
        print(
            "\n"
            f"Dashboard:  http://127.0.0.1:{dashboard_port}\n"
            f"Live AI:    http://127.0.0.1:{dashboard_port}/live\n"
            f"AI Persona: http://127.0.0.1:{dashboard_port}/agent\n"
            f"Make a call: http://127.0.0.1:{dashboard_port}/call\n"
            f"API docs:   http://127.0.0.1:{api_port}/docs\n",
            flush=True,
        )
        if smoke_test:
            print("PASS: API, dashboard, and voice worker are up. Stopping.", flush=True)
            return 0
        print("Keep this window open. Ctrl+C stops every service.", flush=True)
        while all(process.poll() is None for process in processes):
            time.sleep(0.5)
        raise RuntimeError("A service stopped unexpectedly. See data/logs/.")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Start the full Voice AI Control stack.")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--smoke-test", action="store_true")
    parser.add_argument("--api-port", type=int, default=8000)
    parser.add_argument("--dashboard-port", type=int, default=3000)
    parser.add_argument("--voice-port", type=int, default=7860)
    args = parser.parse_args(argv)
    if args.check and args.smoke_test:
        parser.error("--check and --smoke-test cannot be combined")
    if not shutil.which("node") or not (shutil.which("npm.cmd") or shutil.which("npm")):
        print("Install Node.js 22.12 or newer, then run python main.py.", file=sys.stderr)
        return 1
    try:
        python = ensure_venv()
        if Path(sys.executable).resolve() != python.resolve():
            return subprocess.run(
                [str(python), str(ROOT / "main.py"), *(argv if argv is not None else sys.argv[1:])],
                cwd=ROOT,
            ).returncode
        if args.check:
            from backend.config import Settings

            Settings(_env_file=ROOT / ".env")
            print("Environment OK. Run python main.py to start the stack.")
            return 0
        return start_stack(args.api_port, args.dashboard_port, args.voice_port, args.smoke_test)
    except KeyboardInterrupt:
        print("\nStopped. Data on disk was kept.", flush=True)
        return 0
    except (OSError, subprocess.SubprocessError, RuntimeError) as error:
        # Exception text can carry command output or file contents; name the failure only.
        print(f"Startup failed ({type(error).__name__}). See data/logs/.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
