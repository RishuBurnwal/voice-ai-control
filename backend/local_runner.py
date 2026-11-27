"""Native development supervisor; SQLite by default, optional existing PostgreSQL."""

import argparse
from contextlib import ExitStack
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

from dotenv import dotenv_values
import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict

from backend.config import Settings
from backend.provider_settings import ENV_LOCK, update_env

ROOT = Path(__file__).resolve().parents[1]
PG_PACKAGE = "@embedded-postgres/windows-x64@18.4.0-beta.17"
NO_WINDOW = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0


def ensure_env(root: Path) -> bool:
    """Only create a new file; never alter existing credentials or database settings."""
    if (root / ".env").exists():
        return False
    if (root / "data/postgres").exists():
        raise RuntimeError("Existing local database found without .env. Restore its original .env; data was retained.")
    text = (root / ".env.example").read_text(encoding="utf-8")
    replacements = {
        "DATABASE_URL": "sqlite:///data/voice-agent.db",
        "SYSTEM_PROMPT_FILE": "data/system_prompt.txt",
        "APPOINTMENTS_FILE": "data/appointments.xlsx",
    }
    lines = [
        f"{line.split('=', 1)[0]}={replacements[line.split('=', 1)[0]]}"
        if line.split("=", 1)[0] in replacements else line
        for line in text.splitlines()
    ]
    with (root / ".env").open("x", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n\n# Native SQLite; existing PostgreSQL remains optional.\nLOCAL_POSTGRES=false\n")
    return True


def require_free_port(port: int, *, confirm=False, protocol="tcp") -> None:
    kind = socket.SOCK_DGRAM if protocol == "udp" else socket.SOCK_STREAM

    def available():
        try:
            with socket.socket(socket.AF_INET, kind) as probe:
                if sys.platform == "win32":
                    probe.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                probe.bind(("127.0.0.1", port))
                if protocol == "tcp":
                    probe.listen()
            return True
        except OSError:
            return False

    if available():
        return
    if not confirm:
        raise RuntimeError(f"Port {port} is already in use. Stop the existing application before starting another copy.")
    from backend.port_conflicts import release_port
    release_port(port, protocol)
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        if available():
            return
        time.sleep(0.1)
    raise RuntimeError(f"Port {port} is still occupied. Startup stopped; no additional process was killed.")


def pg_binaries(root: Path) -> Path:
    relative = Path("node_modules/@embedded-postgres/windows-x64/native/bin")
    # Reuse the already-downloaded binaries, never the test database or test credentials.
    for directory in (root / ".runtime/postgres" / relative, root / ".local-test" / relative):
        if (directory / "pg_ctl.exe").is_file():
            return directory
    if sys.platform != "win32":
        raise RuntimeError("Automatic local PostgreSQL setup currently supports Windows. Configure an external DATABASE_URL and LOCAL_POSTGRES=false,.")
    print("Downloading project-local PostgreSQL binaries...", flush=True)
    subprocess.run([
        shutil.which("npm.cmd") or "npm", "install", "--prefix", str(root / ".runtime/postgres"),
        "--no-save", "--no-package-lock", "--no-audit", "--no-fund", PG_PACKAGE,
    ], cwd=root, check=True, timeout=300, creationflags=NO_WINDOW)
    return root / ".runtime/postgres" / relative


def stop_process(process: subprocess.Popen) -> None:
    if process.poll() is None:
        if sys.platform == "win32":
            result = subprocess.run(
                ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                capture_output=True, timeout=15, creationflags=NO_WINDOW,
            )
            if result.returncode and process.poll() is None:
                raise RuntimeError("Could not stop the owned service process tree")
        else:
            process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)


def launch_local_livekit(command, **kwargs):
    try:
        return subprocess.Popen(command, **kwargs)
    except OSError as error:
        if getattr(error, "winerror", None) not in (4551, 1260, 577):
            raise
        print(f"Windows application-control policy blocked local LiveKit (WinError {error.winerror}). Continuing with SmallWebRTC browser calls; LiveKit/PSTN is unavailable. Configure a trusted external LIVEKIT_URL for room/SIP calling. No security policy was changed.", flush=True)
        return None


def start_database(root: Path, url: str, stack: ExitStack, log) -> None:
    config = conninfo_to_dict(url)
    if config.get("host") not in ("127.0.0.1", "localhost") or not all(config.get(key) for key in ("user", "password", "dbname")):
        raise RuntimeError("LOCAL_POSTGRES=true requires a loopback DATABASE_URL with a user, password, and database.")
    port = int(config.get("port", "55432"))
    binary = pg_binaries(root)
    data = root / "data/postgres"

    def pg_run(arguments, check=True):
        return subprocess.run([str(value) for value in arguments], cwd=root, check=check,
                              stdout=log, stderr=subprocess.STDOUT, timeout=120, creationflags=NO_WINDOW)

    if not (data / "PG_VERSION").is_file():
        if data.exists() and any(data.iterdir()):
            raise RuntimeError("The PostgreSQL data folder is nonempty but incomplete. Inspect it manually; nothing was deleted.")
        require_free_port(port)
        print("Initializing the persistent local database...", flush=True)
        with tempfile.NamedTemporaryFile(mode="w", dir=root / "data", delete=False, encoding="utf-8") as handle:
            handle.write(config["password"])
            password_file = Path(handle.name)
        try:
            pg_run([binary / "initdb.exe", "-D", data, "-U", config["user"], "-A", "scram-sha-256",
                    "--pwfile", password_file, "--encoding=UTF8", "--locale=C"])
        finally:
            password_file.unlink(missing_ok=True)
    elif (data / "PG_VERSION").read_text().strip() != "18":
        raise RuntimeError("The local database needs a matching PostgreSQL version. No upgrade or data modification was attempted.")

    if pg_run([binary / "pg_ctl.exe", "-D", data, "status"], check=False).returncode:
        require_free_port(port)
        pg_run([binary / "pg_ctl.exe", "-D", data, "-l", root / "data/logs/postgres.log",
                "-o", f"-h 127.0.0.1 -p {port}", "-w", "start"])
        # Stop only a database this invocation started. Keep all files and records.
        stack.callback(pg_run, [binary / "pg_ctl.exe", "-D", data, "-m", "fast", "-w", "stop"], False)

    with psycopg.connect(url, dbname="postgres", autocommit=True, connect_timeout=5) as connection:
        exists = connection.execute("SELECT 1 FROM pg_database WHERE datname = %s", (config["dbname"],)).fetchone()
        if not exists:
            connection.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(config["dbname"])))


def wait_ready(url: str, processes: list[subprocess.Popen], *, database=False, timeout=90) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if any(process.poll() is not None for process in processes):
            raise RuntimeError("A service exited during startup. Check data/logs/api.log and data/logs/dashboard.log.")
        try:
            with urllib.request.urlopen(url, timeout=2) as response:
                if response.status == 200 and (not database or json.load(response).get("database") == "connected"):
                    return
        except (OSError, ValueError, urllib.error.URLError):
            pass
        time.sleep(0.25)
    raise RuntimeError("Startup timed out. Check data/logs/ for details.")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--smoke-test", action="store_true")
    parser.add_argument("--stop-file", type=Path, help="Cooperative shutdown file used by dev scripts")
    parser.add_argument("--env-file", type=Path, default=ROOT / ".env", help="Isolated configuration file; existing .env stays untouched")
    parser.add_argument("--api-port", type=int, default=8000)
    parser.add_argument("--dashboard-port", type=int, default=3000)
    parser.add_argument("--voice-port", type=int, default=7860)
    parser.add_argument("--livekit-port", type=int, default=7880)
    args = parser.parse_args(argv)
    env_file = args.env_file.resolve()
    try:
        if args.check:
            if env_file.is_file():
                Settings(_env_file=env_file)
                print("Local Python dependencies and database configuration are available.")
                from backend.preflight import print_readiness
                print_readiness(env_file)
            else:
                print("Local Python dependencies are available. A private .env will be created on first start.")
            print("Run python main.py to install any missing frontend/database files and start services.")
            return 0

        ports = [args.api_port, args.dashboard_port, args.voice_port]
        if any(not 1024 <= port <= 65535 for port in ports) or len(set(ports)) != len(ports):
            raise RuntimeError("Choose distinct ports between1024 and65535")
        for port in ports:
            require_free_port(port, confirm=True)
        if env_file != ROOT / ".env" and not env_file.is_file():
            raise RuntimeError("The selected --env-file does not exist; no configuration was created.")
        if env_file == ROOT / ".env" and ensure_env(ROOT):
            print("Created .env with native SQLite storage. Provider credentials remain empty.", flush=True)
        with ENV_LOCK:
            if not dotenv_values(env_file).get("ADMIN_API_TOKEN"):
                update_env(env_file, {"ADMIN_API_TOKEN": secrets.token_urlsafe(32)})
                print("Created an admin API token in .env. Enter it in dashboard Settings to save provider credentials.", flush=True)
        environment = os.environ.copy()
        environment.update({key: value for key, value in dotenv_values(env_file).items() if value is not None})
        environment["VOICE_ENV_FILE"] = str(env_file)
        environment["VOICE_PORT"] = str(args.voice_port)
        environment["VITE_IVR_API_URL"] = f"http://127.0.0.1:{args.api_port}"
        environment["CORS_ORIGINS"] = json.dumps([f"http://127.0.0.1:{args.dashboard_port}", f"http://localhost:{args.dashboard_port}"])
        url = environment.get("DATABASE_URL", "")
        if not url:
            raise RuntimeError("Set DATABASE_URL in .env before starting the API.")
        managed = environment.get("LOCAL_POSTGRES", "false").lower() == "true"
        if not (ROOT / "node_modules/vite/bin/vite.js").is_file():
            print("Installing dashboard dependencies...", flush=True)
            subprocess.run([shutil.which("npm.cmd") or "npm", "ci"], cwd=ROOT, check=True, timeout=300, creationflags=NO_WINDOW)

        logs = ROOT / "data/logs"
        logs.mkdir(parents=True, exist_ok=True)
        print("Building the dashboard...", flush=True)
        with (logs / "dashboard-build.log").open("a", encoding="utf-8") as build_log:
            subprocess.run([shutil.which("node"), str(ROOT / "node_modules/vite/bin/vite.js"), "build"],
                           cwd=ROOT, env=environment, check=True, stdout=build_log,
                           stderr=subprocess.STDOUT, timeout=300, creationflags=NO_WINDOW)
        with ExitStack() as stack:
            if environment.get("LIVEKIT_URL"):
                print("LIVEKIT_URL is set; not starting a local LiveKit process.", flush=True)
            else:
                print("Skipping native LiveKit. Browser calls use /live and the voice worker.", flush=True)
            pg_log = stack.enter_context((logs / "postgres-setup.log").open("a", encoding="utf-8"))
            if managed:
                start_database(ROOT, url, stack, pg_log)
            from backend.database import create_pool, check_database
            pool = create_pool(Settings(_env_file=env_file))
            try:
                pool.open()
                pool.wait(timeout=20)
                check_database(pool)
            finally:
                pool.close()

            processes = []
            commands = [
                ("api", [sys.executable, "-m", "uvicorn", "backend.main:create_app", "--factory",
                         "--host", "127.0.0.1", "--port", str(args.api_port), "--ws-max-size", "16384",
                         "--ws-max-queue", "16", "--log-config", "backend/logging.json"]),
                ("dashboard", [shutil.which("node"), str(ROOT / ".output/server/index.mjs")]),
                ("voice", [sys.executable, "-X", "utf8", "-u", "-m", "backend.voice.local", "--port", str(args.voice_port)]),
            ]
            for name, command in commands:
                log = stack.enter_context((logs / f"{name}.log").open("a", encoding="utf-8"))
                service_env = {**environment, "HOST": "127.0.0.1", "PORT": str(args.dashboard_port)} if name == "dashboard" else environment
                process = subprocess.Popen(command, cwd=ROOT, env=service_env, stdout=log,
                                           stderr=subprocess.STDOUT, creationflags=NO_WINDOW)
                stack.callback(stop_process, process)
                processes.append(process)
            wait_ready(f"http://127.0.0.1:{args.api_port}/health", processes, database=True)
            wait_ready(f"http://127.0.0.1:{args.dashboard_port}/", processes)
            wait_ready(f"http://127.0.0.1:{args.voice_port}/", processes)
            print(f"\nDashboard: http://localhost:{args.dashboard_port}\nPhone: http://localhost:{args.dashboard_port}/phone\nAPI phone: http://127.0.0.1:{args.api_port}/phone\nAPI docs: http://localhost:{args.api_port}/docs", flush=True)
            if args.smoke_test:
                print("PASS: database, API health, provider catalogue, and dashboard HTTP checks. Stopping test services.", flush=True)
                return 0
            print("Running locally. Keep this terminal open; Ctrl+C stops services and preserves data.", flush=True)
            print("AI Persona controls new calls; Phone test needs a configured primary model and Deepgram key.", flush=True)
            while all(process.poll() is None for process in processes):
                if args.stop_file and args.stop_file.is_file():
                    print("Shutdown requested; stopping owned services.", flush=True)
                    return 0
                time.sleep(0.5)
            raise RuntimeError("A service stopped unexpectedly. Check data/logs/.")
    except KeyboardInterrupt:
        print("\nServices stopped. Database and appointment files preserved.", flush=True)
        return 0
    except (RuntimeError, ValueError) as error:
        # Configuration validation hides secret values; runtime messages are authored above.
        print(f"Local startup failed: {error}", file=sys.stderr)
        return 1
    except (OSError, subprocess.SubprocessError, psycopg.Error) as error:
        code = getattr(error, "winerror", None) or getattr(error, "errno", None)
        print(f"Local startup failed ({type(error).__name__}, code {code}). Check .env and data/logs/. Existing data was preserved.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
