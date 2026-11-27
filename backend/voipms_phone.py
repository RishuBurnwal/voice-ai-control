"""Local, authenticated provisioning for the VoIP.ms browser softphone.

The browser registers the VoIP.ms SIP subaccount directly over WebSocket, exactly as a
desk phone would. This module only hands the browser that subaccount's SIP credentials
after an admin-authenticated, loopback-only request; the API account password never
leaves the server.
"""

from fastapi import APIRouter, HTTPException, Request, Response

from backend.business_api import _is_loopback, require_admin
from backend.telephony.voipms_client import VoipMsClient, VoipMsError


def create_manual_phone_router(settings):
    router = APIRouter(prefix="/api/manual-phone", tags=["Manual calling"])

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
        try:
            client = VoipMsClient(settings)
            data["registration"] = client.registration_status(settings.voipms_sip_username)
        except VoipMsError:
            data["registration"] = ""
        return data

    @router.post("/register")
    def register(request: Request, response: Response):
        require_loopback(request)
        require_sip()
        response.headers["Cache-Control"] = "no-store"
        server = settings.voipms_sip_server.strip() or "atlanta.voip.ms"
        port = settings.voipms_sip_websocket_port
        return {
            "permissions": permissions(),
            "sip_info": {
                "username": settings.voipms_sip_username.strip(),
                "password": settings.voipms_sip_password.get_secret_value(),
                "server": server,
                "websocket": f"wss://{server}:{port}/ws",
                "caller_id": settings.voipms_did.strip(),
                "stun": ["stun:stun.l.google.com:19302"],
            },
        }

    return router
