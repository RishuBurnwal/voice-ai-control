"""Smoke test: does the SIP agent keep the subaccount registered?

    python tools/sip_ua_smoke.py
"""

from __future__ import annotations

import asyncio
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

from backend.voice.sip_ua import SipCredentials, SipUserAgent  # noqa: E402


async def main() -> int:
    credentials = SipCredentials.from_env()
    if not (credentials.username and credentials.password):
        print("SIP credentials missing in .env")
        return 2
    agent = SipUserAgent(credentials, on_call=lambda call: None, on_audio=lambda pcm: None)
    await agent.start()
    try:
        for _ in range(40):
            await asyncio.sleep(0.5)
            if agent.registered:
                print(f"REGISTERED as {credentials.username} from {agent.public_ip}:{agent.local_port}")
                return 0
        print("NOT REGISTERED")
        return 1
    finally:
        await agent.stop()


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
