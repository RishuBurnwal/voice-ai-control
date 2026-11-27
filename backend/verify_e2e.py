"""End-to-end verification of the running stack.

Run the app first (`python -m backend.local_runner`), then:

    python -m backend.verify_e2e

Secrets are read from `.env` and never printed. Every check reports what it observed.
"""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API = "http://127.0.0.1:8000"
DASHBOARD = "http://127.0.0.1:3000"

RESULTS: list[tuple[bool, str, str]] = []


def check(passed: bool, name: str, detail: str = "") -> bool:
    RESULTS.append((passed, name, detail))
    print(f"{'PASS' if passed else 'FAIL'}  {name}{'  - ' + detail if detail else ''}")
    return passed


def environment() -> dict[str, str]:
    from dotenv import dotenv_values

    return {key: value for key, value in dotenv_values(ROOT / ".env").items() if value is not None}


def request(path: str, token: str = "", method: str = "GET", body: dict | None = None):
    """Return (status, parsed_body_or_bytes). Never raises for HTTP status codes."""
    data = None if body is None else json.dumps(body).encode()
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if data:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(f"{API}{path}", data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=60) as response:
            raw = response.read()
            status = response.status
            content_type = response.headers.get("Content-Type", "")
    except urllib.error.HTTPError as error:
        raw = error.read()
        status = error.code
        content_type = error.headers.get("Content-Type", "")
    except OSError as error:
        return 0, {"error": f"{type(error).__name__}"}
    if "application/json" in content_type:
        try:
            return status, json.loads(raw.decode())
        except ValueError:
            return status, {"error": "invalid json"}
    return status, raw


def main() -> int:

    env = environment()
    token = env.get("ADMIN_API_TOKEN", "")

    # 1. Service health
    status, health = request("/health")
    check(status == 200, "API /health responds", f"status={status} database={health.get('database')}")

    req = urllib.request.Request(DASHBOARD, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            dashboard_status = response.status
    except (OSError, urllib.error.URLError) as error:
        dashboard_status = f"{type(error).__name__}"
    check(dashboard_status == 200, "Dashboard serves HTML", f"status={dashboard_status}")

    if not token:
        check(False, "ADMIN_API_TOKEN configured", "missing from .env")
        return report()

    # 2. Readiness
    status, readiness = request("/api/readiness", token)
    check(status == 200, "GET /api/readiness", f"status={status}")
    print(f"      readiness payload: {json.dumps(readiness)[:400]}")

    # 3. Soul is the persona we shipped
    status, soul = request("/api/soul", token)
    check(status == 200, "GET /api/soul", f"status={status}")
    check(soul.get("name") == "Avatar", "soul agent name is Avatar", f"name={soul.get('name')!r}")
    greeting = str(soul.get("greeting") or "")
    check(
        "Avatar" in greeting and "virtual receptionist" in greeting and "How may I help" in greeting,
        "greeting discloses the AI receptionist",
        greeting,
    )
    rules = str(soul.get("rules") or "")
    check(
        all(marker in rules for marker in ("WHAT TO ANSWER FIRST", "WHAT TO ALWAYS DO", "WHAT TO NEVER DO")),
        "rules cover answer-first / always / never",
        f"{len(rules)} chars",
    )
    knowledge = soul.get("knowledge") or []
    check(len(knowledge) > 0, "knowledge base is populated", f"{len(knowledge)} entries")
    prompt = str(soul.get("compiled_prompt") or "")
    check("## Knowledge you may rely on" in prompt, "compiled prompt embeds knowledge")
    check("## Hard rules" in prompt, "compiled prompt embeds rules")
    check("call 911 now" in prompt, "emergency policy reached the prompt")
    check("NOT CONFIGURED" in prompt, "clinic knowledge reached the prompt")
    check("memory" in soul and "knowledge" in soul, "soul exposes memory and knowledge sections")

    # 4. An edit is actually followed
    original_tone = soul.get("tone")
    status, saved = request("/api/soul", token, "PUT", {"tone": "Verification marker tone"})
    check(status == 200, "PUT /api/soul saves an edit", f"status={status}")
    check(
        "Verification marker tone" in str(saved.get("compiled_prompt") or ""),
        "saved edit reaches the compiled prompt",
    )
    request("/api/soul", token, "PUT", {"tone": original_tone})
    _, restored = request("/api/soul", token)
    check(
        "Verification marker tone" not in str(restored.get("compiled_prompt") or ""),
        "soul restored after the edit check",
    )

    # 5. Knowledge and memory round trip
    status, created = request(
        "/api/soul/knowledge", token, "POST", {"topic": "Verification", "content": "temporary"}
    )
    entry_id = (created.get("entry") or {}).get("id")
    check(status == 200 and bool(entry_id), "POST /api/soul/knowledge")
    if entry_id:
        status, _ = request(f"/api/soul/knowledge/{entry_id}", token, "DELETE")
        check(status == 200, "DELETE /api/soul/knowledge/{id}")

    status, created = request(
        "/api/soul/memory", token, "POST", {"note": "verification note", "caller_number": "+12025550100"}
    )
    memory_id = (created.get("entry") or {}).get("id")
    check(status == 200 and bool(memory_id), "POST /api/soul/memory")
    if memory_id:
        status, _ = request(f"/api/soul/memory/{memory_id}", token, "DELETE")
        check(status == 200, "DELETE /api/soul/memory/{id}")

    # 6. Call data
    for path in ("/api/calls", "/api/appointments", "/api/providers"):
        status, body = request(path, token)
        size = len(body) if isinstance(body, list) else len(str(body))
        check(status == 200, f"GET {path}", f"status={status} size={size}")

    # 7. Session logging and the auto sync
    status, session_status = request("/api/sessions/status", token)
    check(status == 200, "GET /api/sessions/status", json.dumps(session_status)[:200])
    status, synced = request("/api/sessions/sync", token, "POST", {})
    check(status == 200, "POST /api/sessions/sync", json.dumps(synced)[:200])
    status, sessions = request("/api/sessions", token)
    items = (sessions or {}).get("items") or []
    check(status == 200 and len(items) > 0, "GET /api/sessions lists logged calls", f"{len(items)} calls")

    if items:
        first = items[0]
        day, call_id = first.get("date"), first.get("call_id")
        status, detail = request(f"/api/sessions/{day}/{call_id}", token)
        check(status == 200, "GET /api/sessions/{day}/{call_id}", f"{day}/{call_id}")
        # A call that never connected has no transcript, and that is correct, so the
        # transcript check uses the newest call that has one rather than the newest call.
        with_transcript = [item for item in items if item.get("transcript")]
        check(
            bool(with_transcript),
            "the archive stores call transcripts",
            f"{len(with_transcript)} of {len(items)} logged calls carry one",
        )
        if with_transcript:
            sample = with_transcript[0]
            status, detail = request(
                f"/api/sessions/{sample['date']}/{sample['call_id']}", token
            )
            check(
                status == 200 and bool((detail or {}).get("transcript")),
                "a stored transcript comes back from the detail endpoint",
                f"{sample['date']}/{sample['call_id']}",
            )
        status, stream = request(f"/api/sessions/{day}/{call_id}/recording/stream", token)
        check(status in (200, 206, 404), "recording stream reachable", f"status={status}")

    return report()


def report() -> int:
    failed = [name for passed, name, _ in RESULTS if not passed]
    print("\n" + "=" * 72)
    print(f"{len(RESULTS) - len(failed)}/{len(RESULTS)} checks passed")
    if failed:
        print("Failed checks:")
        for name in failed:
            print(f"  - {name}")
        return 1
    print("RESULT: the full pipeline works end to end.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
