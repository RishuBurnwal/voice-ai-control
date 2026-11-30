"""Provision the VoIP.ms inbound trunk in the local LiveKit SIP bridge.

Run once after redis, livekit-server and livekit-sip are up:

    python tools/provision_inbound_trunk.py
"""

from __future__ import annotations

import asyncio
import os
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parent.parent
ENV = dotenv_values(ROOT / ".env")


async def main() -> int:
    from livekit import api

    username = (ENV.get("VOIPMS_SIP_USERNAME") or "").strip()
    password = (ENV.get("VOIPMS_SIP_PASSWORD") or "").strip()
    did = (ENV.get("VOIPMS_DID") or "").strip()
    server = (ENV.get("VOIPMS_SIP_SERVER") or "sip.voip.ms").strip()
    if not (username and password and did):
        print("VOIPMS_SIP_USERNAME, VOIPMS_SIP_PASSWORD and VOIPMS_DID are required")
        return 2

    client = api.LiveKitAPI(
        url=os.environ.get("LIVEKIT_URL", "ws://127.0.0.1:7880"),
        api_key=os.environ.get("LIVEKIT_API_KEY", "devkey"),
        api_secret=os.environ.get("LIVEKIT_API_SECRET", "secret"),
    )
    try:
        trunk = await client.sip.create_inbound_trunk(
            api.CreateSIPInboundTrunkRequest(
                trunk=api.SIPInboundTrunkInfo(
                    name="voipms-inbound",
                    numbers=[did],
                    address=server,
                    auth_username=username,
                    auth_password=password,
                )
            )
        )
        print("trunk:", trunk.sip_trunk_id)
        rule = await client.sip.create_dispatch_rule(
            api.CreateSIPDispatchRuleRequest(
                name="voipms-inbound",
                trunk_ids=[trunk.sip_trunk_id],
                hide_phone_number=True,
                rule=api.SIPDispatchRule(
                    dispatch_rule_individual=api.SIPDispatchRuleIndividual(
                        room_prefix="voice-in-"
                    )
                ),
            )
        )
        print("dispatch:", rule.sip_dispatch_rule_id)
    finally:
        await client.aclose()
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
