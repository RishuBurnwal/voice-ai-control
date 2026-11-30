"""Local INVITE probe: exercises the bridge's answer path without the carrier.

    python tools/fake_invite.py <local_sip_port>
"""

from __future__ import annotations

import random
import socket
import sys
import time


def build(method: str, port: int, call_id: str, tag: str, cseq: int, body: str = "") -> bytes:
    branch = "z9hG4bK" + "".join(random.choice("abcdef0123456789") for _ in range(10))
    headers = [
        f"{method} sip:581365_agent@127.0.0.1:{port} SIP/2.0",
        f"Via: SIP/2.0/UDP 127.0.0.1:5099;branch={branch};rport",
        "Max-Forwards: 70",
        f"From: <sip:17472021884@voip.ms>;tag={tag}",
        f"To: <sip:17473775787@voip.ms>",
        f"Call-ID: {call_id}",
        f"CSeq: {cseq} {method}",
        "Contact: <sip:17472021884@127.0.0.1:5099>",
    ]
    if body:
        headers.append("Content-Type: application/sdp")
    headers.append(f"Content-Length: {len(body.encode())}")
    return ("\r\n".join(headers) + "\r\n\r\n" + body).encode()


def main() -> int:
    port = int(sys.argv[1])
    call_id = "probe-call-1"
    tag = "probetag"
    sdp = (
        "v=0\r\n"
        "o=- 1 1 IN IP4 127.0.0.1\r\n"
        "s=probe\r\n"
        "c=IN IP4 127.0.0.1\r\n"
        "t=0 0\r\n"
        "m=audio 40000 RTP/AVP 0\r\n"
        "a=rtpmap:0 PCMU/8000\r\n"
        "a=ptime:20\r\n"
    )
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("127.0.0.1", 5099))
    sock.settimeout(6)
    sock.sendto(build("INVITE", port, call_id, tag, 1, sdp), ("127.0.0.1", port))
    seen = []
    deadline = time.time() + 12
    while time.time() < deadline:
        try:
            data, _ = sock.recvfrom(8192)
        except socket.timeout:
            break
        line = data.split(b"\r\n")[0].decode()
        seen.append(line)
        print(line, flush=True)
        if line.startswith("SIP/2.0 200"):
            # ACK then BYE so the fake call does not linger.
            sock.sendto(build("ACK", port, call_id, tag, 1), ("127.0.0.1", port))
            time.sleep(1.5)
            sock.sendto(build("BYE", port, call_id, tag, 2), ("127.0.0.1", port))
            print("sent ACK + BYE", flush=True)
            break
    if not seen:
        print("no response")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
