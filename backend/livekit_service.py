"""Authenticated LiveKit SIP provisioning and bounded voice-room supervision."""
import asyncio
from datetime import timedelta
import ipaddress
import logging
import re
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, SecretStr, ValidationError, field_validator

from backend.business_api import require_admin
from backend.llm_profiles import body_object

logger = logging.getLogger(__name__)


def configured(settings):
    return bool(settings.livekit_url and settings.livekit_api_key.get_secret_value() and settings.livekit_api_secret.get_secret_value())


def client_for(settings):
    if not configured(settings):
        raise HTTPException(503, "Configure LIVEKIT_URL, LIVEKIT_API_KEY and LIVEKIT_API_SECRET")
    from livekit import api
    import aiohttp
    return api.LiveKitAPI(url=settings.livekit_url, api_key=settings.livekit_api_key.get_secret_value(),
        api_secret=settings.livekit_api_secret.get_secret_value(), timeout=aiohttp.ClientTimeout(total=15), failover=False)


class Trunk(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    name: str = Field(min_length=1, max_length=80)
    numbers: list[str] = Field(min_length=1, max_length=20)
    address: str = Field(default="", max_length=253)
    allowed_addresses: list[str] = Field(default_factory=list, max_length=30)
    auth_username: str = Field(default="", max_length=160)
    auth_password: SecretStr = SecretStr("")

    @field_validator("numbers")
    @classmethod
    def numbers_e164(cls, values):
        if any(not re.fullmatch(r"\+[1-9]\d{7,14}", item) for item in values):
            raise ValueError("Use E.164 phone numbers")
        return values

    @field_validator("allowed_addresses")
    @classmethod
    def networks(cls, values):
        for item in values:
            ipaddress.ip_network(item, strict=False)
        return values

    @field_validator("address")
    @classmethod
    def sip_host(cls, value):
        if value and not re.fullmatch(r"[A-Za-z0-9.-]+(?::\d{1,5})?", value):
            raise ValueError("Use a carrier SIP hostname, optionally with a port")
        return value


class OutboundCall(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    to_number: str = Field(pattern=r"^\+[1-9]\d{7,14}$")
    consent_confirmed: bool = Field(strict=True)


async def parsed(request, model):
    try:
        return model.model_validate(await body_object(request))
    except ValidationError:
        raise HTTPException(400, "Invalid telephony fields; check E.164 numbers, SIP hostname, address ranges and required fields") from None


def require_sip(settings):
    if settings.livekit_managed_local:
        raise HTTPException(409, "Local LiveKit supports browser rooms; PSTN needs LiveKit Cloud or a deployed SIP bridge and carrier trunk")


def create_livekit_router(settings):
    router = APIRouter(prefix="/api/livekit", tags=["LiveKit and PSTN"])

    @router.get("/status")
    async def status(request: Request):
        require_admin(request, settings)
        if not configured(settings):
            return {"configured": False, "mode": "not_configured", "pstn_verified": False}
        client = client_for(settings)
        try:
            from livekit import api
            rooms = await client.room.list_rooms(api.ListRoomsRequest())
            return {"configured": True, "mode": "local" if settings.livekit_managed_local else "external", "room_service": "healthy",
                "active_rooms": len(rooms.rooms), "outbound_trunk_configured": bool(settings.sip_outbound_trunk_id), "pstn_verified": False}
        except Exception:
            raise HTTPException(502, "LiveKit room service check failed; provider details withheld") from None
        finally:
            await client.aclose()

    @router.post("/trunks/{direction}")
    async def trunk(direction: str, request: Request):
        require_admin(request, settings)
        require_sip(settings)
        if direction not in ("inbound", "outbound"):
            raise HTTPException(400, "Choose inbound or outbound")
        data = await parsed(request, Trunk)
        if direction == "inbound" and not data.allowed_addresses and not (data.auth_username and data.auth_password.get_secret_value()):
            raise HTTPException(400, "Inbound trunks need carrier IP ranges or SIP credentials")
        if direction == "outbound" and not data.address:
            raise HTTPException(400, "Outbound trunk needs the carrier SIP address")
        from livekit import api
        client = client_for(settings)
        created = None
        try:
            common = dict(name=data.name, numbers=data.numbers, auth_username=data.auth_username, auth_password=data.auth_password.get_secret_value())
            if direction == "outbound":
                created = await client.sip.create_outbound_trunk(api.CreateSIPOutboundTrunkRequest(trunk=api.SIPOutboundTrunkInfo(**common, address=data.address)))
                return {"trunk_id": created.sip_trunk_id, "direction": direction, "next_step": "Set SIP_OUTBOUND_TRUNK_ID to this ID and SIP_ALLOWED_NUMBERS to authorized test targets; restart main.py"}
            created = await client.sip.create_inbound_trunk(api.CreateSIPInboundTrunkRequest(trunk=api.SIPInboundTrunkInfo(**common, allowed_addresses=data.allowed_addresses)))
            dispatch = await client.sip.create_dispatch_rule(api.CreateSIPDispatchRuleRequest(name=data.name,
                trunk_ids=[created.sip_trunk_id], hide_phone_number=True,
                rule=api.SIPDispatchRule(dispatch_rule_individual=api.SIPDispatchRuleIndividual(room_prefix="voice-in-"))))
            return {"trunk_id": created.sip_trunk_id, "dispatch_rule_id": dispatch.sip_dispatch_rule_id, "room_prefix": "voice-in-", "direction": direction}
        except Exception:
            if created is not None:
                # Do not hide a created remote resource when the second provisioning step fails.
                raise HTTPException(502, {"message": "Trunk created but dispatch setup failed; inspect before retrying", "trunk_id": created.sip_trunk_id}) from None
            raise HTTPException(502, "SIP trunk provisioning failed; credentials/provider details withheld") from None
        finally:
            await client.aclose()

    @router.post("/calls")
    async def call(request: Request):
        require_admin(request, settings)
        require_sip(settings)
        data = await parsed(request, OutboundCall)
        if not data.consent_confirmed or data.to_number not in settings.sip_allowed_numbers:
            raise HTTPException(403, "Outbound calling requires consent and a target in SIP_ALLOWED_NUMBERS")
        if not settings.sip_outbound_trunk_id:
            raise HTTPException(409, "Configure SIP_OUTBOUND_TRUNK_ID")
        from livekit import api
        room = "voice-out-" + uuid4().hex
        client = client_for(settings)
        try:
            await client.room.create_room(api.CreateRoomRequest(name=room, empty_timeout=60, max_participants=2))
            result = await client.sip.create_sip_participant(api.CreateSIPParticipantRequest(sip_trunk_id=settings.sip_outbound_trunk_id,
                sip_call_to=data.to_number, room_name=room, participant_identity="caller", hide_phone_number=True,
                ringing_timeout=timedelta(seconds=30), max_call_duration=timedelta(minutes=10), wait_until_answered=False))
            return {"room_name": room, "participant_id": result.participant_id, "status": "dialing"}
        except Exception:
            try:
                await client.room.delete_room(api.DeleteRoomRequest(room=room))
            except Exception:
                pass
            raise HTTPException(502, "Outbound attempt failed; provider details withheld") from None
        finally:
            await client.aclose()

    @router.post("/rooms/{room}/hangup")
    async def hangup(room: str, request: Request):
        require_admin(request, settings)
        if not re.fullmatch(r"voice-(?:in|out)-[A-Za-z0-9_-]{1,100}", room):
            raise HTTPException(400, "Only application-owned voice rooms can be ended")
        from livekit import api
        client = client_for(settings)
        try:
            await client.room.delete_room(api.DeleteRoomRequest(room=room))
            return {"status": "ended"}
        except Exception:
            raise HTTPException(502, "Could not end LiveKit room") from None
        finally:
            await client.aclose()
    return router


async def poll_sip_rooms(load_settings, run_bot):
    """Only rooms created by our SIP dispatch/dialing prefixes receive a bot."""
    tasks, seen = {}, set()
    try:
        while True:
            settings = load_settings()
            if configured(settings):
                from livekit import api
                from pipecat.runner.types import LiveKitRunnerArguments
                client = client_for(settings)
                try:
                    rooms = await client.room.list_rooms(api.ListRoomsRequest())
                    names = {room.name for room in rooms.rooms if room.name.startswith(("voice-in-", "voice-out-"))}
                    seen.intersection_update(names)
                    tasks = {name: task for name, task in tasks.items() if not task.done()}
                    for name in sorted(names - seen)[:max(0, settings.voice_max_sessions-len(tasks))]:
                        token = api.AccessToken(settings.livekit_api_key.get_secret_value(), settings.livekit_api_secret.get_secret_value()).with_identity("voice-agent").with_ttl(timedelta(minutes=15)).with_grants(api.VideoGrants(room_join=True, room=name, agent=True)).to_jwt()
                        task = asyncio.create_task(run_bot(LiveKitRunnerArguments(room_name=name, url=settings.livekit_url, token=token)))
                        task.add_done_callback(lambda done: done.exception() if not done.cancelled() else None)
                        tasks[name] = task
                        seen.add(name)
                except asyncio.CancelledError:
                    raise
                except Exception as error:
                    logger.warning("LiveKit SIP monitor unavailable (%s)", type(error).__name__)
                finally:
                    await client.aclose()
            await asyncio.sleep(2)
    finally:
        for task in tasks.values():
            task.cancel()
        await asyncio.gather(*tasks.values(), return_exceptions=True)
