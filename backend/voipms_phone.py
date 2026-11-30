"""Local, authenticated provisioning for the VoIP.ms browser softphone.

The browser registers the VoIP.ms SIP subaccount directly over WebSocket, exactly as a
desk phone would. This module only hands the browser that subaccount's SIP credentials
after an admin-authenticated, loopback-only request; the API account password never
leaves the server.
"""

from fastapi import APIRouter, HTTPException, Request, Response

import time

from backend.business_api import _is_loopback, require_admin
from backend.telephony.voipms_client import VoipMsClient, VoipMsError

# VoIP.ms takes seconds to answer a registration query; the dashboard polls this, so keep
# the last answer and refresh it at most every 20 seconds with a short request timeout.
STATUS_TTL_SECONDS = 20
STATUS_TIMEOUT_SECONDS = 5


def create_manual_phone_router(settings):
    router = APIRouter(prefix="/api/manual-phone", tags=["Manual calling"])
    registration_cache: dict = {}

    def require_loopback(request: Request) -> None:
        require_admin(request, settings)
        if not _is_loopback(request):
            raise HTTPException(403, "Use localhost for manual calling")

    def require_sip() -> None:
        if settings.telephony_provider != "voipms":
            raise HTTPException(409, "Select VoIP.ms in Provider setup")
        if not settings.voipms_did.strip():
            raise HTTPException(409, "Set VOIPMS_DID to the number the agent answers on")
        if not (settings.voipms_sip_username.strip() and settings.voipms_sip_password.get_secret_value()):
            raise HTTPException(409, "Set VOIPMS_SIP_USERNAME and VOIPMS_SIP_PASSWORD to the SIP subaccount")

    def permissions() -> dict:
        did = settings.voipms_did.strip()
        return {
            "from_number": did,
            "inbound_number": did,
            "voip_calling": bool(settings.voipms_sip_username.strip()),
            "international_calling": settings.voipms_international_calling,
            "international_reason": None,
            "domestic_prefix": "+1" if did.startswith("+1") else None,
        }

    @router.get("/status")
    def status(request: Request, response: Response):
        require_loopback(request)
        require_sip()
        response.headers["Cache-Control"] = "no-store"
        data = permissions()
        # The SIP registration is the closest thing VoIP.ms has to "is the line up".
        cached = registration_cache.get("value")
        fresh = time.monotonic() - registration_cache.get("at", 0.0) < STATUS_TTL_SECONDS
        if fresh:
            data["registration"] = cached or ""
            return data
        try:
            client = VoipMsClient(settings)
            value = client.registration_status(
                settings.voipms_sip_username, timeout=STATUS_TIMEOUT_SECONDS
            )
            registration_cache.update({"value": value, "at": time.monotonic()})
            data["registration"] = value
        except VoipMsError:
            # Keep the last known answer instead of blanking the line during a slow call.
            data["registration"] = cached or ""
            data["registration_stale"] = True
        return data

    @router.post("/register")
    def register(request: Request, response: Response):
        require_loopback(request)
        require_sip()
        response.headers["Cache-Control"] = "no-store"
        server = settings.voipms_sip_server.strip() or "atlanta.voip.ms"
        websocket_host = settings.voipms_sip_websocket_host.strip() or "ws.voip.ms"
        port = settings.voipms_sip_websocket_port
        return {
            "permissions": permissions(),
            "sip_info": {
                "username": settings.voipms_sip_username.strip(),
                "password": settings.voipms_sip_password.get_secret_value(),
                "server": server,
                "websocket": f"wss://{websocket_host}:{port}/ws",
                "caller_id": settings.voipms_did.strip(),
                "stun": ["stun:stun.l.google.com:19302"],
            },
        }

    return router
