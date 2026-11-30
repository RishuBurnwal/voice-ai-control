"""Exercise the official SDK over real loopback protobuf HTTP, without placing a call."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from backend.config import Settings
from backend.livekit_service import create_livekit_router


@contextmanager
def sip_server():
    api = pytest.importorskip("livekit.api")
    requests = []
    operations = {
        "CreateSIPInboundTrunk": (api.CreateSIPInboundTrunkRequest, api.SIPInboundTrunkInfo(sip_trunk_id="ST_in")),
        "CreateSIPOutboundTrunk": (api.CreateSIPOutboundTrunkRequest, api.SIPOutboundTrunkInfo(sip_trunk_id="ST_out")),
        "CreateSIPDispatchRule": (api.CreateSIPDispatchRuleRequest, api.SIPDispatchRuleInfo(sip_dispatch_rule_id="SD_rule")),
        "CreateRoom": (api.CreateRoomRequest, api.Room(name="synthetic")),
        "CreateSIPParticipant": (api.CreateSIPParticipantRequest, api.SIPParticipantInfo(participant_id="PA_caller")),
        "DeleteRoom": (api.DeleteRoomRequest, api.DeleteRoomResponse()),
        "ListRooms": (api.ListRoomsRequest, api.ListRoomsResponse()),
    }
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            kind = self.path.rsplit("/", 1)[-1]
            cls, reply = operations[kind]
            payload = cls.FromString(self.rfile.read(int(self.headers["Content-Length"])))
            requests.append((kind, payload, self.headers.get("Authorization", "")))
            self.send_response(200); self.send_header("Content-Type", "application/protobuf"); self.end_headers()
            self.wfile.write(reply.SerializeToString())
        def log_message(self, *_):
            pass
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
    try:
        yield "http://127.0.0.1:"+str(server.server_port), requests
    finally:
        server.shutdown(); server.server_close(); thread.join(timeout=2)


def test_actual_sdk_trunk_dispatch_outbound_auth_and_hangup():
    with sip_server() as (url, requests):
        settings = Settings(_env_file=None, admin_api_token="synthetic", livekit_url=url,
            livekit_api_key="test", livekit_api_secret="x"*32, sip_outbound_trunk_id="ST_out", sip_allowed_numbers=["+12025550100"])
        app = FastAPI(); app.include_router(create_livekit_router(settings))
        headers = {"Authorization":"Bearer synthetic"}
        with TestClient(app) as client:
            assert client.get("/api/livekit/status").status_code == 401
            assert client.get("/api/livekit/status",headers=headers).json()["room_service"] == "healthy"
            draft = {"name":"Test carrier", "numbers":["+12025550101"], "allowed_addresses":["192.0.2.0/24"]}
            incoming = client.post("/api/livekit/trunks/inbound", headers=headers, json=draft)
            assert incoming.status_code == 200 and incoming.json()["dispatch_rule_id"] == "SD_rule"
            assert client.post("/api/livekit/trunks/outbound",headers=headers,json={**draft,"address":"sip.carrier.example"}).json()["trunk_id"] == "ST_out"
            assert client.post("/api/livekit/calls",headers=headers,json={"to_number":"+12025550100","consent_confirmed":False}).status_code == 403
            assert client.post("/api/livekit/calls",headers=headers,json={"to_number":"+12025550199","consent_confirmed":True}).status_code == 403
            outgoing = client.post("/api/livekit/calls",headers=headers,json={"to_number":"+12025550100","consent_confirmed":True})
            assert outgoing.status_code == 200 and outgoing.json()["status"] == "dialing"
            room = outgoing.json()["room_name"]
            assert client.post(f"/api/livekit/rooms/{room}/hangup",headers=headers).status_code == 200
            assert client.post("/api/livekit/rooms/unrelated-room/hangup",headers=headers).status_code == 400
        wire = {kind: payload for kind,payload,_ in requests}
        assert wire["CreateSIPDispatchRule"].rule.dispatch_rule_individual.room_prefix == "voice-in-"
        assert wire["CreateSIPDispatchRule"].trunk_ids == ["ST_in"]
        assert wire["CreateSIPParticipant"].ringing_timeout.seconds == 30
        assert wire["CreateSIPParticipant"].max_call_duration.seconds == 600
        assert wire["CreateSIPParticipant"].sip_call_to == "+12025550100"
        assert all(auth.startswith("Bearer ") for _,_,auth in requests)


def test_local_livekit_never_pretends_to_have_a_sip_bridge():
    settings=Settings(_env_file=None,admin_api_token="synthetic",livekit_managed_local=True)
    app=FastAPI();app.include_router(create_livekit_router(settings))
    with TestClient(app) as client:
        assert client.post("/api/livekit/trunks/inbound",headers={"Authorization":"Bearer synthetic"},json={}).status_code == 409
