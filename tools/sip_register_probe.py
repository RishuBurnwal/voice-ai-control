"""One-shot SIP REGISTER probe.

Sends an unauthenticated REGISTER so the answer tells us two things at once: whether the
network reaches the POP at all, and whether the subaccount exists (a 401 with a
WWW-Authenticate header means the credentials will be challenged, not that they are wrong).

    python tools/sip_register_probe.py 581365_agent
"""

from __future__ import annotations

import random
import socket
import sys


def register(server: str, port: int, user: str) -> str:
    branch = "z9hG4bK" + str(random.randint(10**9, 10**10))
    call_id = str(random.randint(10**9, 10**10))
    tag = str(random.randint(10**6, 10**7))
    message = (
        f"REGISTER sip:{server} SIP/2.0\r\n"
        f"Via: SIP/2.0/UDP 0.0.0.0:5098;branch={branch};rport\r\n"
        "Max-Forwards: 70\r\n"
        f"From: <sip:{user}@{server}>;tag={tag}\r\n"
        f"To: <sip:{user}@{server}>\r\n"
        f"Call-ID: {call_id}\r\n"
        "CSeq: 1 REGISTER\r\n"
        f"Contact: <sip:{user}@0.0.0.0:5098>\r\n"
        "Expires: 60\r\n"
        "User-Agent: probe\r\n"
        "Content-Length: 0\r\n\r\n"
    )
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(8)
    try:
        sock.sendto(message.encode(), (server, port))
        reply, _ = sock.recvfrom(2048)
        return reply.decode("latin-1", "replace").splitlines()[0]
    finally:
        sock.close()


def main() -> int:
    user = sys.argv[1] if len(sys.argv) > 1 else ""
    if not user:
        print("usage: sip_register_probe.py <subaccount>")
        return 2
    for server in ("sip.voip.ms", "sanjose2.voip.ms"):
        try:
            print(f"{server}:5060 -> {register(server, 5060, user)}")
        except Exception as error:  # noqa: BLE001 - report the failure verbatim
            print(f"{server}:5060 -> {type(error).__name__}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
