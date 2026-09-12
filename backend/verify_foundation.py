"""Real PostgreSQL + HTTP verification. Run: python -m backend.verify_foundation.

Requires DATABASE_URL in .env (or environment), pointing to a reachable PostgreSQL.
Uses a temporary SQL table and rolls it back; never changes permanent tables.
"""

import os
import socket
import subprocess
import sys
import time
import urllib.request
import json

import psycopg

from backend.config import Settings


def main():
    settings = Settings()
    with psycopg.connect(
        settings.database_url.get_secret_value(), connect_timeout=settings.db_connect_timeout
    ) as connection:
        with connection.transaction(force_rollback=True):
            connection.execute("CREATE TEMP TABLE ivr_connection_probe (value text NOT NULL)")
            connection.execute("INSERT INTO ivr_connection_probe VALUES (%s)", ("verified",))
            assert connection.execute("SELECT value FROM ivr_connection_probe").fetchone() == ("verified",)
        print("PASS: PostgreSQL connection and transactional write/read/rollback")

    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    process = subprocess.Popen([
        sys.executable, "-m", "uvicorn", "backend.main:create_app", "--factory",
        "--host", "127.0.0.1", "--port", str(port),
        "--log-config", "backend/logging.json",
    ], env=os.environ.copy())
    try:
        deadline = time.monotonic() + settings.db_startup_timeout + 10
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise RuntimeError("API exited during startup")
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2) as response:
                    assert response.status == 200
                    assert json.load(response) == {"status": "ok", "database": "connected"}
                    print("PASS: Uvicorn startup and real HTTP database health check")
                    return
            except (OSError, TimeoutError):
                time.sleep(0.2)
        raise RuntimeError("API did not become ready before the deadline")
    finally:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)


if __name__ == "__main__":
    main()
