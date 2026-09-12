"""Run locally with python main.py, or use Docker with python main.py --docker."""

import argparse
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent


def run_local(check_only: bool, smoke_test: bool = False) -> int:
    if not shutil.which("node") or not (shutil.which("npm.cmd") or shutil.which("npm")):
        print("Local startup requires Node.js and npm. Install Node.js 22.12 or newer.", file=sys.stderr)
        return 1
    python = ROOT / ".venv" / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    try:
        if not python.is_file():
            if check_only:
                print("Run python main.py to create the local Python environment.")
                return 1
            print("Creating the project Python environment...", flush=True)
            creator = [shutil.which("py"), "-3.12"] if sys.platform == "win32" and shutil.which("py") else [sys.executable]
            subprocess.run(creator + ["-m", "venv", str(ROOT / ".venv")], cwd=ROOT, check=True)
        probe = subprocess.run(
            [str(python), "-c", "import uvicorn, psycopg, psycopg_pool, pydantic_settings, twilio, dotenv"],
            cwd=ROOT, capture_output=True,
        )
        if probe.returncode:
            if check_only:
                print("Run python main.py to install the local backend dependencies.")
                return 1
            print("Installing backend dependencies...", flush=True)
            subprocess.run([str(python), "-m", "pip", "install", "-r", "backend/requirements.txt"], cwd=ROOT, check=True)
        command = [str(python), "-m", "backend.local_runner"]
        if check_only:
            command.append("--check")
        if smoke_test:
            command.append("--smoke-test")
        return subprocess.run(command, cwd=ROOT).returncode
    except (OSError, subprocess.CalledProcessError):
        print("Local setup failed. Check the installation output above and SETUP.md.", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        # The local runner handles the same console interrupt and stops its children.
        return 130


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Start the IVR API and dashboard locally; optionally use Docker."
    )
    parser.add_argument("--check", action="store_true", help="Check setup without starting services")
    parser.add_argument("--docker", action="store_true", help="Use Docker Compose instead of local startup")
    parser.add_argument("--smoke-test", action="store_true", help="Start local services, verify readiness, then stop them")
    args = parser.parse_args(argv)

    if args.smoke_test and (args.check or args.docker):
        parser.error("--smoke-test is only for local startup and cannot be combined with --check or --docker")

    if not args.docker:
        return run_local(args.check, args.smoke_test)

    docker = shutil.which("docker")
    problems = []
    if not docker:
        problems.append("Docker was not found. Install and start Docker Desktop with Linux containers.")
    if not (ROOT / ".env").is_file():
        problems.append("Missing .env. Copy .env.example to .env and fill in the database settings.")
    if problems:
        print("Cannot start the application:", file=sys.stderr)
        for problem in problems:
            print(f"  - {problem}", file=sys.stderr)
        print(f"Setup instructions: {ROOT / 'SETUP.md'}", file=sys.stderr)
        return 1

    compose = [docker, "compose", "--file", str(ROOT / "compose.yaml")]
    checks = [
        (compose + ["version"], "Docker Compose is unavailable. Install Docker Compose v2."),
        ([docker, "info"], "Docker is not running or is inaccessible. Start Docker Desktop."),
        (compose + ["config", "--quiet"], "Invalid Compose/.env configuration. Check SETUP.md."),
    ]
    try:
        for command, error in checks:
            # Config checks can contain secrets in their output; do not echo them.
            result = subprocess.run(command, cwd=ROOT, capture_output=True, timeout=30)
            if result.returncode:
                print(error, file=sys.stderr)
                return 1
        if args.check:
            print("Setup checks passed. Run python main.py to start the application.")
            return 0

        print("Building and starting PostgreSQL, the API, and the dashboard...", flush=True)
        result = subprocess.run(
            compose + ["up", "--build", "--detach", "--wait", "--wait-timeout", "180"],
            cwd=ROOT,
        )
        if result.returncode:
            print("Startup failed. Inspect services with: docker compose logs --tail 100", file=sys.stderr)
            return result.returncode
    except subprocess.TimeoutExpired:
        print("Docker setup check timed out. Check Docker Desktop and try again.", file=sys.stderr)
        return 1
    except OSError:
        print("Could not execute Docker. Check its installation and permissions.", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nLauncher interrupted. Check docker compose ps for any services already started.")
        return 130

    print("\nDashboard: http://localhost:3000")
    print("API docs:  http://localhost:8000/docs")
    print("Health:    http://localhost:8000/health")
    print("Services run in the background. Stop them with: docker compose stop")
    print("Current voice support is the Twilio audio test; see PROGRESS.md for pending AI features.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
