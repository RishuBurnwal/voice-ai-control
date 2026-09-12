"""Signed Twilio inbound audio test. No AI services or paid REST calls yet."""

import asyncio
import base64
import binascii
from dataclasses import dataclass
import json
import logging
import re
import secrets
import time
from urllib.parse import parse_qsl

from fastapi import APIRouter, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import Response
from starlette.datastructures import FormData
from twilio.request_validator import RequestValidator
from twilio.twiml.voice_response import VoiceResponse

from backend.config import Settings
from backend.telephony.base import InboundCall

logger = logging.getLogger(__name__)
VOICE_PATH = "/webhooks/twilio/voice"
MEDIA_PATH = "/webhooks/twilio/media"
MAX_MESSAGE_BYTES = 16_384
CALL_SID = re.compile(r"CA[0-9a-fA-F]{32}\Z")
STREAM_SID = re.compile(r"MZ[0-9a-fA-F]{32}\Z")


@dataclass(frozen=True)
class PendingCall:
    call: InboundCall
    expires: float


class TwilioProvider:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.validator = RequestValidator(settings.twilio_auth_token.get_secret_value())
        self.pending: dict[str, PendingCall] = {}
        self.connections = 0

    @property
    def enabled(self) -> bool:
        return bool(
            self.settings.telephony_provider == "twilio"
            and self.settings.twilio_audio_test_mode
            and self.settings.public_base_url
            and self.settings.twilio_account_sid
            and self.settings.twilio_auth_token.get_secret_value()
            and self.settings.twilio_phone_number
        )

    def prune(self) -> None:
        now = time.monotonic()
        self.pending = {token: item for token, item in self.pending.items() if item.expires > now}

    def receive_inbound_call(self, call: InboundCall) -> str:
        self.prune()
        # Webhook retries return the same pending stream token.
        token = next((key for key, item in self.pending.items() if item.call == call), None)
        if token is None:
            if len(self.pending) >= self.settings.max_audio_test_connections:
                raise HTTPException(503, "Audio test capacity reached")
            token = secrets.token_urlsafe(32)
            self.pending[token] = PendingCall(call, time.monotonic() + 120)
        response = VoiceResponse()
        response.say("This is an audio connection test. Speak to hear your voice played back.")
        stream = response.connect().stream(
            url=self.settings.public_base_url.replace("https://", "wss://", 1) + MEDIA_PATH
        )
        stream.parameter(name="token", value=token)
        response.say("The audio test has ended. Goodbye.")
        response.hangup()
        return str(response)

    def valid_stream_signature(self, signature: str) -> bool:
        # WebSocket upgrade signatures can use the HTTPS handshake URL or WSS URL.
        # Both candidates are fixed configuration, never a client-controlled Host header.
        https_url = self.settings.public_base_url + MEDIA_PATH
        candidates = (https_url, https_url.replace("https://", "wss://", 1))
        return any(
            self.validator.validate(url + suffix, {}, signature)
            for url in candidates for suffix in ("", "/")
        )


async def read_message(websocket: WebSocket) -> dict:
    text = await asyncio.wait_for(websocket.receive_text(), timeout=10)
    if len(text.encode("utf-8")) > MAX_MESSAGE_BYTES:
        raise ValueError("Oversized media message")
    message = json.loads(text)
    if not isinstance(message, dict):
        raise ValueError("Expected a JSON object")
    return message


async def echo_audio(websocket: WebSocket, provider: TwilioProvider) -> None:
    call_id = None
    frames = 0
    try:
        connected = await read_message(websocket)
        if connected.get("event") != "connected" or connected.get("protocol") != "Call":
            raise ValueError("Expected Twilio connected message")
        message = await read_message(websocket)
        start = message.get("start", {})
        if message.get("event") != "start" or not isinstance(start, dict):
            raise ValueError("Expected Twilio start message")
        provider.prune()
        params = start.get("customParameters", {})
        if not isinstance(params, dict) or not isinstance(params.get("token"), str):
            raise ValueError("Missing stream token")
        pending = provider.pending.get(params["token"])
        stream_id = start.get("streamSid", "")
        media_format = start.get("mediaFormat", {})
        if (
            pending is None
            or start.get("accountSid") != provider.settings.twilio_account_sid
            or start.get("callSid") != pending.call.call_id
            or not isinstance(stream_id, str) or not STREAM_SID.fullmatch(stream_id)
            or message.get("streamSid") != stream_id
            or media_format != {"encoding": "audio/x-mulaw", "sampleRate": 8000, "channels": 1}
        ):
            raise ValueError("Invalid stream identity or audio format")
        del provider.pending[params["token"]]  # Single-use binding to this incoming call.
        call_id = pending.call.call_id
        logger.info("Twilio audio test started call_id=%s stream_id=%s", call_id, stream_id)
        async with asyncio.timeout(provider.settings.audio_test_duration_seconds):
            while True:
                message = await read_message(websocket)
                if message.get("streamSid") != stream_id:
                    raise ValueError("Stream identity changed")
                event = message.get("event")
                if event == "stop":
                    await websocket.close(code=1000)
                    break
                if event in ("dtmf", "mark"):
                    continue
                if event != "media":
                    raise ValueError("Unexpected stream event")
                media = message.get("media", {})
                if not isinstance(media, dict) or media.get("track") != "inbound":
                    raise ValueError("Invalid media track")
                payload = media.get("payload")
                if not isinstance(payload, str) or not payload:
                    raise ValueError("Missing audio payload")
                audio = base64.b64decode(payload, validate=True)
                if not audio or len(audio) > 8_000:
                    raise ValueError("Invalid audio payload size")
                # Twilio already provides 8kHz mono mu-law. Echo it without transcoding.
                await websocket.send_json({
                    "event": "media", "streamSid": stream_id, "media": {"payload": payload},
                })
                frames += 1
    except WebSocketDisconnect:
        logger.info("Twilio stream disconnected call_id=%s", call_id)
    except TimeoutError:
        logger.info("Twilio audio test time limit call_id=%s", call_id)
        await websocket.close(code=1000)
    except (ValueError, TypeError, binascii.Error):
        logger.warning("Twilio stream rejected invalid message call_id=%s", call_id)
        await websocket.close(code=1008)
    except Exception:
        logger.exception("Twilio audio stream failure call_id=%s", call_id)
        await websocket.close(code=1011)
    finally:
        logger.info("Twilio audio test ended call_id=%s echoed_frames=%d", call_id, frames)


def create_twilio_router(settings: Settings) -> APIRouter:
    router = APIRouter(tags=["Twilio audio test"])
    provider = TwilioProvider(settings)

    @router.post(VOICE_PATH)
    async def receive_voice(request: Request):
        if not provider.enabled:
            raise HTTPException(503, "Twilio audio test is not configured")
        if request.headers.get("content-type", "").split(";", 1)[0] != "application/x-www-form-urlencoded":
            raise HTTPException(415, "Expected form-encoded webhook")
        body = bytearray()
        async for chunk in request.stream():
            body.extend(chunk)
            if len(body) > MAX_MESSAGE_BYTES:
                raise HTTPException(413, "Webhook too large")
        try:
            form = FormData(parse_qsl(body.decode("utf-8"), keep_blank_values=True, max_num_fields=128))
        except (UnicodeError, ValueError):
            raise HTTPException(400, "Invalid webhook form") from None
        if request.url.query or not provider.validator.validate(
            settings.public_base_url + VOICE_PATH, form, request.headers.get("x-twilio-signature", "")
        ):
            raise HTTPException(403, "Invalid webhook signature")
        call_id = str(form.get("CallSid", ""))
        if (
            form.get("AccountSid") != settings.twilio_account_sid
            or not CALL_SID.fullmatch(call_id)
            or form.get("To") != settings.twilio_phone_number
            or not form.get("From") or len(str(form.get("From"))) > 128
        ):
            raise HTTPException(400, "Invalid call identity")
        call = InboundCall(call_id, str(form["From"]), str(form["To"]))
        return Response(provider.receive_inbound_call(call), media_type="application/xml")

    @router.websocket(MEDIA_PATH)
    async def receive_media(websocket: WebSocket):
        if (not provider.enabled or websocket.query_params or
                not provider.valid_stream_signature(websocket.headers.get("x-twilio-signature", ""))):
            await websocket.close(code=1008)
            return
        if provider.connections >= settings.max_audio_test_connections:
            await websocket.close(code=1013)
            return
        provider.connections += 1
        try:
            await websocket.accept()
            await echo_audio(websocket, provider)
        finally:
            provider.connections -= 1

    return router
