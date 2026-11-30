"""Real native SQLite + Uvicorn HTTP verification, isolated from .env and user data."""
from __future__ import annotations

import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

from backend import call_store
from backend.config import Settings
from backend.database import create_pool
from backend.schema import apply_schema
from backend.local_runner import stop_process

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    runtime = ROOT / ".runtime"
    runtime.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="native-verify-", dir=runtime) as folder:
        root = Path(folder)
        url = f"sqlite:///{(root / 'verify.db').as_posix()}"
        settings = Settings(_env_file=None, database_url=url, session_sync_enabled=False)
        pool = create_pool(settings)
        try:
            apply_schema(pool)
            call = call_store.create_call(pool, provider="synthetic", direction="inbound", from_number="+12025550100", to_number="+12025550101")
            call_store.add_turn(pool, call["id"], "caller", "Synthetic storage verification")
            try:
                with pool.connection() as connection:
                    connection.execute("UPDATE agents SET tone=%s WHERE id='default'", ("rollback marker",))
                    raise RuntimeError("rollback probe")
            except RuntimeError:
                pass
        finally:
            pool.close()
        print("PASS native SQLite migration and persisted synthetic call/transcript")
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        base = f"http://127.0.0.1:{port}"
        environment = {**os.environ, "DATABASE_URL": url, "ADMIN_API_TOKEN": "isolated-verification-token", "SESSION_SYNC_ENABLED": "false", "CALL_SESSION_ROOT": str(root / "sessions"), "VOICE_ENV_FILE": str(root / "absent.env")}

        def request(path, method="GET", body=None, auth=True):
            headers = {"Content-Type": "application/json"}
            if auth:
                headers["Authorization"] = "Bearer isolated-verification-token"
            req = urllib.request.Request(base + path, method=method, data=None if body is None else json.dumps(body).encode(), headers=headers)
            try:
                response = urllib.request.urlopen(req, timeout=5)
            except urllib.error.HTTPError as error:
                response = error
            with response:
                raw = response.read()
                payload = json.loads(raw) if "application/json" in response.headers.get("content-type", "") else raw.decode()
                return response.status, payload

        def run_checks(restart=False):
            with (root / "server.log").open("ab") as log:
                process = subprocess.Popen([sys.executable, "-m", "uvicorn", "backend.main:create_app", "--factory", "--host", "127.0.0.1", "--port", str(port)], cwd=ROOT, env=environment, stdout=log, stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0)
                try:
                    deadline = time.monotonic() + 25
                    while True:
                        if process.poll() is not None:
                            raise RuntimeError("Isolated API exited; inspect the verification error")
                        try:
                            status, payload = request("/health", auth=False)
                            if status == 200:
                                break
                        except OSError:
                            pass
                        if time.monotonic() > deadline:
                            raise TimeoutError("Isolated API did not become ready")
                        time.sleep(0.1)
                    assert payload["database"] == "connected"
                    assert request("/api/soul", auth=False)[0] == 401
                    status, soul = request("/api/soul")
                    assert status == 200 and soul["tone"] != "rollback marker"
                    if restart:
                        assert soul["tone"] == "native verification marker"
                        print("PASS restart retains saved persona and call rows")
                        return
                    assert request("/api/soul", "PUT", {"tone": "native verification marker"})[1]["tone"] == "native verification marker"
                    for path, body, delete_path in [
                        ("/api/soul/knowledge", {"topic": "Verification", "content": "Synthetic test"}, "/api/soul/knowledge/"),
                        ("/api/soul/memory", {"note": "Synthetic note"}, "/api/soul/memory/"),
                    ]:
                        status, data = request(path, "POST", body)
                        assert status == 200
                        assert request(delete_path + data["entry"]["id"], "DELETE")[0] == 200
                    status, calls = request("/api/calls")
                    assert status == 200 and calls["total"] == 1
                    status, detail = request("/api/calls/" + call["id"])
                    assert status == 200 and detail["transcript"][0]["text"] == "Synthetic storage verification"
                    assert request("/api/appointments/export")[0] == 200
                    assert request("/api/readiness", auth=False)[1]["live_call_verified"] is False
                    assert request("/api/calls/missing")[0] == 404
                    print("PASS real HTTP health, auth 401, persona save, knowledge/memory CRUD, calls/transcript, export, missing-call 404")
                    print("PASS readiness does not claim verified telephony")
                finally:
                    stop_process(process)
                    with socket.socket() as probe:
                        probe.settimeout(2)
                        assert probe.connect_ex(("127.0.0.1", port)) != 0, "Owned API still listening after shutdown"
                    print("PASS owned API process tree stopped and socket closed")
        run_checks()
        run_checks(restart=True)
    print("PASS isolated services stopped; existing .env/database untouched")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
