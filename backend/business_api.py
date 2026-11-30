"""Authenticated call history, agent configuration, and outbound attempt APIs."""

from __future__ import annotations

import csv
import asyncio
import hmac
import io
import ipaddress
import json
import logging
import re
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request, WebSocket
from fastapi.responses import FileResponse, StreamingResponse

from backend import call_store, soul_store
from backend.config import Settings
from backend.provider_settings import capabilities_of
from backend.soul_store import build_system_prompt
from backend.session_files import has_recording, recording_path, write_session_files

logger = logging.getLogger(__name__)


def require_admin(request: Request, settings: Settings) -> None:
    expected = settings.admin_api_token.get_secret_value()
    if not expected:
        raise HTTPException(503, "Set ADMIN_API_TOKEN in .env before using control APIs")
    authorization = request.headers.get("authorization", "")
    if not hmac.compare_digest(authorization.encode(), f"Bearer {expected}".encode()):
        raise HTTPException(401, "Add your admin API token in Settings")


def _matches_admin_token(token: str, settings: Settings) -> bool:
    """Constant-time admin check for callers that cannot send an Authorization header."""
    expected = settings.admin_api_token.get_secret_value()
    if not expected or not token:
        return False
    return hmac.compare_digest(token.encode(), expected.encode())


def _is_loopback(request: Request) -> bool:
    """True only when the request arrived over a loopback interface.

    Anything else fails closed: an unparseable or absent peer address is not local.
    """
    client = request.client
    if client is None or not client.host:
        return False
    try:
        return ipaddress.ip_address(client.host).is_loopback
    except ValueError:
        return False


def _require_capability(settings: Settings, capability: str) -> None:
    """Refuse a provider-specific action when the active provider cannot do it.

    A clear refusal is deliberate. These routes must never quietly fall back to whichever
    provider happens to hold credentials: selecting a provider is what decides the work.
    """
    if capability not in capabilities_of(settings.telephony_provider):
        raise HTTPException(
            409,
            f"The active provider ({settings.telephony_provider or 'none'}) does not "
            f"support {capability}.",
        )


def create_business_router(settings: Settings) -> APIRouter:
    router = APIRouter(prefix="/api", tags=["Calling agent"])

    @router.get("/readiness")
    def readiness(request: Request):
        from backend.preflight import readiness as report

        values = {
            "DATABASE_URL": "set" if settings.database_url.get_secret_value() else "",
            "ADMIN_API_TOKEN": settings.admin_api_token.get_secret_value(),
            "TELEPHONY_PROVIDER": settings.telephony_provider,
            "VOIPMS_API_USERNAME": settings.voipms_api_username,
            "VOIPMS_API_PASSWORD": settings.voipms_api_password.get_secret_value(),
            "VOIPMS_DID": settings.voipms_did,
            "VOIPMS_SIP_USERNAME": settings.voipms_sip_username,
            "VOIPMS_SIP_PASSWORD": settings.voipms_sip_password.get_secret_value(),
            "VOIPMS_SIP_SERVER": settings.voipms_sip_server,
            "STT_PROVIDER": settings.stt_provider,
            "DEEPGRAM_API_KEY": settings.deepgram_api_key.get_secret_value(),
            "LLM_PROVIDER": settings.llm_provider,
            "LLM_MODEL": settings.llm_model,
            "LLM_PRIMARY_PROFILE": settings.llm_primary_profile,
            "LLM_PROFILES_JSON": settings.llm_profiles_json.get_secret_value(),
            "OPENAI_API_KEY": settings.openai_api_key.get_secret_value(),
            "ANTHROPIC_API_KEY": settings.anthropic_api_key.get_secret_value(),
            "GROQ_API_KEY": settings.groq_api_key.get_secret_value(),
            "TTS_PROVIDER": settings.tts_provider,
            "CARTESIA_API_KEY": settings.cartesia_api_key.get_secret_value(),
        }
        payload = report(values)
        payload["llm_prompt_ready"] = True
        payload["session_auto_sync"] = settings.session_sync_enabled
        return payload

    # The dashboard would otherwise make the operator paste a secret from `.env` into every
    # tab it opens. Serving that secret to a browser on this machine removes the toil without
    # widening anything: a loopback caller can already read `.env`. A remote caller is
    # refused, which matters because anyone who can reach this API with the token can place
    # and end calls. There is no way to authenticate this request with the token itself, so
    # the peer address is the only check available - and it fails closed.
    @router.get("/admin/token")
    def admin_token(request: Request):
        if not _is_loopback(request):
            raise HTTPException(403, "The admin token is only served to a browser on this machine")
        expected = settings.admin_api_token.get_secret_value()
        if not expected:
            raise HTTPException(503, "Set ADMIN_API_TOKEN in .env and restart the app")
        return {"token": expected, "source": "env"}

    @router.get("/agent")
    def get_agent(request: Request):
        require_admin(request, settings)
        return _soul_response(request)

    @router.put("/agent")
    async def put_agent(request: Request):
        require_admin(request, settings)
        payload = await _json_body(request)
        soul_store.save_soul(request.app.state.db, payload)
        return _soul_response(request)

    @router.get("/calls")
    def calls(request: Request, page: int = 1):
        require_admin(request, settings)
        root = Path(settings.call_session_root)
        try:
            call_store.import_session_files(request.app.state.db, root)
        except Exception:
            logger.exception("Session import into call history failed")
        payload = call_store.list_calls(request.app.state.db, page=page, per_page=25)
        call_store.attach_session_media(payload["items"], root)
        return payload

    @router.post("/calls/delete")
    async def delete_calls(request: Request):
        require_admin(request, settings)
        payload = await _json_body(request)
        ids = payload.get("ids")
        if not isinstance(ids, list) or not ids:
            raise HTTPException(400, "ids list required")
        if len(ids) > 200:
            raise HTTPException(400, "Too many calls")
        root = Path(settings.call_session_root)
        deleted = 0
        for call_id in ids:
            if call_store.delete_call(request.app.state.db, str(call_id), root):
                deleted += 1
        return {"deleted": deleted}

    @router.delete("/calls/{call_id}")
    def delete_one_call(call_id: str, request: Request):
        require_admin(request, settings)
        if not call_store.delete_call(request.app.state.db, call_id, Path(settings.call_session_root)):
            raise HTTPException(404, "Call not found")
        return {"deleted": 1}

    @router.post("/calls/log")
    async def log_call(request: Request):
        require_admin(request, settings)
        payload = await _json_body(request)
        if not isinstance(payload, dict):
            raise HTTPException(400, "Call log body required")
        payload.setdefault("provider", settings.telephony_provider or "voipms")
        payload.setdefault("direction", "outbound")
        payload.setdefault("call_id", str(uuid4()))
        payload.setdefault("created_at", datetime.now(timezone.utc).isoformat())
        write_session_files(payload, {"source": "manual_pad"}, Path(settings.call_session_root))
        call_id = call_store.record_provider_call(request.app.state.db, payload)
        return {"ok": True, "id": call_id}

    @router.post("/calls/{call_id}/recording")
    async def upload_call_recording(call_id: str, request: Request):
        require_admin(request, settings)
        if not re.fullmatch(r"[\w.-]{1,64}", call_id):
            raise HTTPException(400, "Invalid call id")
        data = bytearray()
        async for chunk in request.stream():
            data.extend(chunk)
            if len(data) > 40 * 1024 * 1024:
                raise HTTPException(413, "Recording too large")
        if not data:
            raise HTTPException(400, "Empty recording")
        root = Path(settings.call_session_root)
        matches = [path for path in root.glob(f"*/{call_id}") if path.is_dir()]
        if not matches:
            write_session_files(
                {
                    "call_id": call_id,
                    "created_at": datetime.now(timezone.utc).isoformat(),
                    "provider": settings.telephony_provider or "voipms",
                    "direction": "outbound",
                    "status": "ended",
                },
                {"source": "manual_pad"},
                root,
            )
            matches = [path for path in root.glob(f"*/{call_id}") if path.is_dir()]
        folder = matches[0]
        audio_path = folder / "recording.webm"
        audio_path.write_bytes(bytes(data))
        turns = []
        key = settings.deepgram_api_key.get_secret_value()
        already = False
        with request.app.state.db.connection() as connection:
            row = connection.execute(
                "SELECT c.id FROM calls c JOIN transcript_turns t ON t.call_id = c.id WHERE c.provider_call_id = %s LIMIT 1",
                (call_id,),
            ).fetchone()
            already = bool(row)
        if key and not already:
            from backend.file_stt import transcribe_file

            turns = await asyncio.to_thread(transcribe_file, audio_path, key, settings.stt_model)
        if turns:
            session_file = folder / "session.json"
            summary = json.loads(session_file.read_text(encoding="utf-8")) if session_file.is_file() else {"call_id": call_id}
            summary["messages"] = [
                {"role": "user" if turn["speaker"] == "you" else "assistant", "content": turn["text"], "timestamp": turn["start"]}
                for turn in turns
            ]
            summary["transcript"] = "\n".join(f"{turn['speaker']}: {turn['text']}" for turn in turns)
            write_session_files(summary, {"source": "manual_pad", "stt": "deepgram"}, root)
            call_store.replace_turns_for_provider_call(
                request.app.state.db, call_id, turns, str(summary.get("created_at") or "")
            )
        return {"ok": True, "turns": len(turns)}

    @router.post("/calls/{call_id}/transcript")
    async def save_live_transcript(call_id: str, request: Request):
        require_admin(request, settings)
        if not re.fullmatch(r"[\w.-]{1,64}", call_id):
            raise HTTPException(400, "Invalid call id")
        payload = await _json_body(request)
        turns = payload.get("turns") if isinstance(payload, dict) else None
        if not isinstance(turns, list):
            raise HTTPException(400, "turns list required")
        cleaned = []
        for item in turns:
            if not isinstance(item, dict):
                continue
            text = str(item.get("text") or "").strip()
            if not text:
                continue
            cleaned.append(
                {
                    "speaker": str(item.get("speaker") or "them"),
                    "text": text,
                    "start": float(item.get("start") or 0),
                }
            )
        call_store.replace_turns_for_provider_call(request.app.state.db, call_id, cleaned, None)
        return {"ok": True, "turns": len(cleaned)}

    @router.websocket("/calls/stt-live")
    async def stt_live(ws: WebSocket):
        token = ws.query_params.get("token") or ""
        if not _matches_admin_token(token, settings):
            await ws.close(code=4401)
            return
        speaker = ws.query_params.get("speaker") or "them"
        if speaker not in {"you", "them"}:
            speaker = "them"
        try:
            rate = int(ws.query_params.get("sample_rate") or "16000")
        except ValueError:
            rate = 16000
        await ws.accept()
        from backend.live_stt import proxy_deepgram

        await proxy_deepgram(
            ws,
            settings.deepgram_api_key.get_secret_value(),
            settings.stt_model,
            speaker,
            rate,
        )

    @router.get("/calls/{call_id}")
    def call_detail(call_id: str, request: Request):
        require_admin(request, settings)
        call = call_store.get_call(request.app.state.db, call_id)
        if not call:
            raise HTTPException(404, "Call not found")
        call_store.attach_session_media([call], Path(settings.call_session_root))
        return call

    @router.get("/appointments")
    def appointments(request: Request, page: int = 1):
        require_admin(request, settings)
        return call_store.list_appointments(request.app.state.db, page=page)

    @router.get("/appointments/export")
    def export_appointments(request: Request):
        require_admin(request, settings)
        rows = call_store.all_appointments(request.app.state.db)
        buffer = io.StringIO()
        writer = csv.DictWriter(
            buffer,
            fieldnames=["id", "caller_name", "phone", "requested_at", "purpose", "call_id"],
        )
        writer.writeheader()
        writer.writerows(rows)
        buffer.seek(0)
        return StreamingResponse(
            iter([buffer.getvalue()]),
            media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=appointments.csv"},
        )

    @router.get("/sessions/status")
    def sessions_status(request: Request):
        require_admin(request, settings)
        scheduler = getattr(request.app.state, "session_sync", None)
        if scheduler is None:
            return {"enabled": False, "running": False, "last_result": "not-initialised"}
        return scheduler.status()

    @router.post("/sessions/sync")
    def sync_sessions(request: Request, limit: int = 0):
        require_admin(request, settings)
        _require_capability(settings, "session_sync")
        from backend.session_sync import SyncUnavailable, sync_sessions as run_sync

        try:
            result = run_sync(
                settings,
                Path(settings.call_session_root),
                limit or settings.session_sync_limit,
                request.app.state.db,
            )
        except SyncUnavailable as error:
            # Cannot sync as configured. Retrying will not help until the operator acts.
            raise HTTPException(503, str(error)) from None
        except RuntimeError as error:
            # The provider was reachable in principle but the attempt failed.
            raise HTTPException(502, str(error)) from None
        return {**result, "root": settings.call_session_root}

    @router.get("/sessions")
    def list_sessions(request: Request):
        require_admin(request, settings)
        from backend.session_files import list_sessions as read_sessions

        items = read_sessions(Path(settings.call_session_root))
        return {"items": items, "total": len(items)}

    @router.post("/sessions/delete")
    async def delete_sessions(request: Request):
        require_admin(request, settings)
        payload = await _json_body(request)
        items = payload.get("sessions")
        if not isinstance(items, list) or not items:
            raise HTTPException(400, "sessions list required")
        if len(items) > 200:
            raise HTTPException(400, "Too many sessions")
        from backend.session_files import delete_session as remove_session

        root = Path(settings.call_session_root)
        deleted = 0
        missing = 0
        for item in items:
            if not isinstance(item, dict):
                raise HTTPException(400, "Each session needs date and call_id")
            day = str(item.get("date") or "")
            call_id = str(item.get("call_id") or "")
            _validate_session_path(day, call_id)
            if remove_session(day, call_id, root):
                deleted += 1
            else:
                missing += 1
        return {"deleted": deleted, "missing": missing}

    @router.delete("/sessions/{day}/{call_id}")
    def delete_one_session(day: str, call_id: str, request: Request):
        require_admin(request, settings)
        _validate_session_path(day, call_id)
        from backend.session_files import delete_session as remove_session

        if not remove_session(day, call_id, Path(settings.call_session_root)):
            raise HTTPException(404, "Session not found")
        return {"deleted": 1}

    @router.get("/sessions/{day}/{call_id}")
    def session_detail(day: str, call_id: str, request: Request):
        require_admin(request, settings)
        _validate_session_path(day, call_id)
        path = Path(settings.call_session_root) / day / call_id / "session.json"
        if not path.is_file():
            raise HTTPException(404, "Session not found")
        return json.loads(path.read_text(encoding="utf-8"))

    @router.get("/sessions/{day}/{call_id}/recording")
    def download_recording_file(day: str, call_id: str, request: Request):
        require_admin(request, settings)
        _validate_session_path(day, call_id)
        path = recording_path(Path(settings.call_session_root), day, call_id)
        if not path.is_file():
            raise HTTPException(404, "No recording stored for this call")
        return FileResponse(
            path,
            media_type=_audio_type(path),
            filename=f"{call_id}{path.suffix}",
        )

    @router.get("/sessions/{day}/{call_id}/recording/stream")
    def stream_recording(day: str, call_id: str, request: Request):
        require_admin(request, settings)
        _validate_session_path(day, call_id)
        path = recording_path(Path(settings.call_session_root), day, call_id)
        if not path.is_file():
            raise HTTPException(404, "No recording stored for this call")
        ranged = range_response(path, request.headers.get("range"))
        if ranged is not None:
            return ranged
        return FileResponse(path, media_type=_audio_type(path))

    @router.get("/sessions/{day}/{call_id}/recording/url")
    def recording_source_url(day: str, call_id: str, request: Request):
        """Report where the audio can be fetched from, without exposing credentials."""
        require_admin(request, settings)
        _validate_session_path(day, call_id)
        root = Path(settings.call_session_root)
        session_file = root / day / call_id / "session.json"
        if not session_file.is_file():
            raise HTTPException(404, "Session not found")
        data = json.loads(session_file.read_text(encoding="utf-8"))
        return {
            "stored_locally": has_recording(root, day, call_id),
            "provider_url_present": bool(data.get("recording_url")),
            "hint": "Enable recording on the provider assistant, then POST /api/sessions/sync.",
        }

    # ------------------------------ soul ------------------------------

    @router.get("/soul")
    def get_soul(request: Request):
        require_admin(request, settings)
        return _soul_response(request)

    @router.put("/soul")
    async def put_soul(request: Request):
        require_admin(request, settings)
        payload = await _json_body(request)
        soul_store.save_soul(request.app.state.db, payload)
        return _soul_response(request)

    @router.post("/soul/knowledge")
    async def add_knowledge(request: Request):
        require_admin(request, settings)
        payload = await _json_body(request)
        topic = str(payload.get("topic") or "").strip()
        content = str(payload.get("content") or "").strip()
        if not topic or not content:
            raise HTTPException(400, "topic and content are required")
        entry = soul_store.add_knowledge(request.app.state.db, topic, content)
        return {"entry": entry, "soul": _soul_response(request)}

    @router.post("/soul/documents")
    async def upload_company_document(request: Request):
        require_admin(request, settings)
        from urllib.parse import unquote
        from backend.company_documents import MAX_BYTES, extract_document
        data = bytearray()
        async for chunk in request.stream():
            data.extend(chunk)
            if len(data) > MAX_BYTES:
                raise HTTPException(413, "Company document must be 5MB or smaller")
        filename = unquote(request.headers.get("x-filename", ""))
        content = await asyncio.to_thread(extract_document, filename, bytes(data))
        entry = soul_store.add_knowledge(request.app.state.db, filename, content)
        return {"entry": entry, "soul": _soul_response(request)}

    @router.delete("/soul/knowledge/{entry_id}")
    def remove_knowledge(entry_id: str, request: Request):
        require_admin(request, settings)
        if not soul_store.delete_knowledge(request.app.state.db, entry_id):
            raise HTTPException(404, "Knowledge entry not found")
        return _soul_response(request)

    @router.post("/soul/memory")
    async def add_memory(request: Request):
        require_admin(request, settings)
        payload = await _json_body(request)
        note = str(payload.get("note") or "").strip()
        if not note:
            raise HTTPException(400, "note is required")
        caller = str(payload.get("caller_number") or "").strip()
        entry = soul_store.add_memory(request.app.state.db, note, caller)
        return {"entry": entry, "soul": _soul_response(request)}

    @router.delete("/soul/memory/{entry_id}")
    def remove_memory(entry_id: str, request: Request):
        require_admin(request, settings)
        if not soul_store.delete_memory(request.app.state.db, entry_id):
            raise HTTPException(404, "Memory entry not found")
        return _soul_response(request)

    return router


def _audio_type(path: Path) -> str:
    if path.suffix == ".wav":
        return "audio/wav"
    if path.suffix == ".webm":
        return "audio/webm"
    return "audio/mpeg"


def _validate_session_path(day: str, call_id: str) -> None:
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day) or not re.fullmatch(r"[\w.-]{1,64}", call_id):
        raise HTTPException(400, "Invalid session path")


async def _json_body(request: Request) -> dict:
    try:
        payload = await request.json()
    except json.JSONDecodeError:
        raise HTTPException(400, "JSON body required") from None
    if not isinstance(payload, dict):
        raise HTTPException(400, "JSON object required")
    return payload


def _soul_response(request: Request) -> dict:
    soul = soul_store.get_soul(request.app.state.db)
    if not soul:
        raise HTTPException(404, "Default agent is missing")
    soul["compiled_prompt"] = soul_store.build_system_prompt(soul)
    return soul


def range_response(path: Path, range_header: str | None):
    """Serve an audio byte range so browsers can seek. None when no range requested."""
    if not range_header or not range_header.startswith("bytes="):
        return None
    size = path.stat().st_size
    spec = range_header.split("=", 1)[1].split(",")[0].strip()
    start_text, _, end_text = spec.partition("-")
    try:
        start = int(start_text) if start_text else 0
        end = int(end_text) if end_text else size - 1
    except ValueError:
        raise HTTPException(400, "Invalid Range header") from None
    if start >= size or start < 0:
        raise HTTPException(
            416, "Requested range not satisfiable", headers={"Content-Range": f"bytes */{size}"}
        )
    end = min(end, size - 1)
    length = end - start + 1

    def chunks():
        with path.open("rb") as handle:
            handle.seek(start)
            remaining = length
            while remaining > 0:
                block = handle.read(min(65536, remaining))
                if not block:
                    break
                remaining -= len(block)
                yield block

    return StreamingResponse(
        chunks(),
        status_code=206,
        media_type=_audio_type(path),
        headers={
            "Content-Range": f"bytes {start}-{end}/{size}",
            "Accept-Ranges": "bytes",
            "Content-Length": str(length),
        },
    )
