import base64
from dataclasses import replace
from xml.etree import ElementTree

from fastapi.testclient import TestClient
from pydantic import SecretStr
import pytest
from starlette.websockets import WebSocketDisconnect
from twilio.request_validator import RequestValidator

from backend.config import Settings
from backend.main import create_app
from backend.telephony.base import InboundCall
from backend.telephony.twilio_provider import MEDIA_PATH, VOICE_PATH, TwilioProvider

# Deliberately synthetic identifiers and token; never valid provider credentials.
ACCOUNT = "AC" + "1" * 32
CALL = "CA" + "2" * 32
STREAM = "MZ" + "3" * 32
TOKEN = "synthetic-test-secret"
ORIGIN = "https://voice.example.test"
PHONE = "+12025550100"


def settings(**overrides):
    values = dict(
        _env_file=None,
        database_url=SecretStr("postgresql://test:test@localhost/test"),
        public_base_url=ORIGIN, twilio_account_sid=ACCOUNT,
        twilio_auth_token=SecretStr(TOKEN), twilio_phone_number=PHONE,
        twilio_audio_test_mode=True,
    )
    values.update(overrides)
    return Settings(**values)


@pytest.fixture
def client():
    # No lifespan here: these protocol tests do not pretend to connect to PostgreSQL.
    return TestClient(create_app(settings()))


def post_call(client, data=None, signature=None):
    data = data or {"AccountSid": ACCOUNT, "CallSid": CALL, "From": "+12025550101", "To": PHONE}
    if signature is None:
        signature = RequestValidator(TOKEN).compute_signature(ORIGIN + VOICE_PATH, data)
    return client.post(VOICE_PATH, data=data, headers={"X-Twilio-Signature": signature})


def stream_token(client):
    response = post_call(client)
    assert response.status_code == 200
    root = ElementTree.fromstring(response.text)
    stream = root.find("Connect/Stream")
    assert stream is not None
    assert stream.attrib["url"] == ORIGIN.replace("https://", "wss://") + MEDIA_PATH
    parameter = stream.find("Parameter")
    assert parameter is not None
    return parameter.attrib["value"]


def ws_headers():
    signature = RequestValidator(TOKEN).compute_signature(ORIGIN + MEDIA_PATH, {})
    return {"X-Twilio-Signature": signature}


def start(ws, token, **overrides):
    ws.send_json({"event": "connected", "protocol": "Call", "version": "1.0.0"})
    payload = {
        "accountSid": ACCOUNT, "callSid": CALL, "streamSid": STREAM,
        "customParameters": {"token": token},
        "mediaFormat": {"encoding": "audio/x-mulaw", "sampleRate": 8000, "channels": 1},
    }
    payload.update(overrides)
    ws.send_json({"event": "start", "streamSid": STREAM, "start": payload})


def media(ws, payload=None):
    payload = payload or base64.b64encode(bytes([0xFF, 0x7F, 0xFE, 0x80]) * 40).decode()
    ws.send_json({
        "event": "media", "streamSid": STREAM,
        "media": {"track": "inbound", "payload": payload},
    })
    return payload


def test_valid_webhook_and_bidirectional_audio(client):
    token = stream_token(client)
    with client.websocket_connect(MEDIA_PATH, headers=ws_headers()) as ws:
        start(ws, token)
        payload = media(ws)
        assert ws.receive_json() == {
            "event": "media", "streamSid": STREAM, "media": {"payload": payload},
        }
        ws.send_json({"event": "stop", "streamSid": STREAM})
        with pytest.raises(WebSocketDisconnect) as caught:
            ws.receive_json()
        assert caught.value.code == 1000


def test_retried_webhook_keeps_token(client):
    assert stream_token(client) == stream_token(client)


def test_unsigned_webhook_is_rejected(client):
    assert post_call(client, signature="").status_code == 403


def test_tampered_webhook_is_rejected(client):
    original = {"AccountSid": ACCOUNT, "CallSid": CALL, "From": "+12025550101", "To": PHONE}
    signature = RequestValidator(TOKEN).compute_signature(ORIGIN + VOICE_PATH, original)
    assert post_call(client, {**original, "CallSid": "CA" + "4" * 32}, signature).status_code == 403


def test_signed_wrong_account_is_rejected(client):
    data = {"AccountSid": "AC" + "4" * 32, "CallSid": CALL, "From": "anonymous", "To": PHONE}
    assert post_call(client, data).status_code == 400


def test_disabled_test_mode_fails_closed():
    client = TestClient(create_app(settings(twilio_audio_test_mode=False)))
    assert post_call(client).status_code == 503


def test_unsigned_websocket_is_rejected(client):
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(MEDIA_PATH):
            pytest.fail("Unsigned websocket accepted")


@pytest.mark.parametrize("override", [
    {"callSid": "CA" + "4" * 32},
    {"accountSid": "AC" + "4" * 32},
    {"mediaFormat": {"encoding": "audio/pcm", "sampleRate": 16000, "channels": 1}},
    {"customParameters": {"token": "invented-token"}},
])
def test_invalid_stream_identity_or_codec_is_rejected(client, override):
    token = stream_token(client)
    with client.websocket_connect(MEDIA_PATH, headers=ws_headers()) as ws:
        start(ws, token, **override)
        with pytest.raises(WebSocketDisconnect) as caught:
            ws.receive_json()
        assert caught.value.code == 1008


def test_bad_base64_audio_is_rejected(client):
    token = stream_token(client)
    with client.websocket_connect(MEDIA_PATH, headers=ws_headers()) as ws:
        start(ws, token)
        media(ws, "%%%not-base64%%%")
        with pytest.raises(WebSocketDisconnect) as caught:
            ws.receive_json()
        assert caught.value.code == 1008


def test_stream_token_cannot_be_reused(client):
    token = stream_token(client)
    with client.websocket_connect(MEDIA_PATH, headers=ws_headers()) as ws:
        start(ws, token)
        media(ws)
        ws.receive_json()
    with client.websocket_connect(MEDIA_PATH, headers=ws_headers()) as ws:
        start(ws, token)
        with pytest.raises(WebSocketDisconnect) as caught:
            ws.receive_json()
        assert caught.value.code == 1008


def test_expired_pending_token_is_removed():
    provider = TwilioProvider(settings())
    provider.receive_inbound_call(InboundCall(CALL, "anonymous", PHONE))
    token = next(iter(provider.pending))
    provider.pending[token] = replace(provider.pending[token], expires=0)
    provider.prune()
    assert not provider.pending


def test_oversized_webhook_rejected(client):
    response = client.post(VOICE_PATH, content="x=" + "a" * 16_384,
                           headers={"Content-Type": "application/x-www-form-urlencoded"})
    assert response.status_code == 413


def test_pending_call_limit():
    client = TestClient(create_app(settings(max_audio_test_connections=1)))
    assert post_call(client).status_code == 200
    another = {"AccountSid": ACCOUNT, "CallSid": "CA" + "4" * 32, "From": "anonymous", "To": PHONE}
    assert post_call(client, another).status_code == 503


def test_public_origin_rejects_plain_http():
    with pytest.raises(ValueError):
        settings(public_base_url="http://voice.example.test")
