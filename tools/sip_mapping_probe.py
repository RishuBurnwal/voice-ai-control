"""Measure how often the tunnel changes our carrier-visible SIP address.

    python tools/sip_mapping_probe.py
"""

from __future__ import annotations

import random
import re
import socket
import time
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

SERVER = "sip.voip.ms"
PORT = 5060
USER = __import__("os").environ.get("VOIPMS_SIP_USERNAME", "581365_agent")


def message(tag: str) -> bytes:
    branch = "z9hG4bK" + "".join(random.choice("abcdef0123456789") for _ in range(10))
    return (
        f"REGISTER sip:{SERVER} SIP/2.0\r\n"
        f"Via: SIP/2.0/UDP 0.0.0.0:0;branch={branch};rport\r\n"
        "Max-Forwards: 70\r\n"
        f"From: <sip:{USER}@{SERVER}>;tag={tag}\r\n"
        f"To: <sip:{USER}@{SERVER}>\r\n"
        f"Call-ID: {tag}@probe\r\n"
        "CSeq: 1 REGISTER\r\n"
        "Content-Length: 0\r\n\r\n"
    ).encode()


def main() -> int:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(6)
    address = socket.getaddrinfo(SERVER, PORT, type=socket.SOCK_DGRAM)[0][4]
    tag = "probe" + str(int(time.time()))
    for attempt in range(9):
        sock.sendto(message(tag), address)
        try:
            data, _ = sock.recvfrom(4096)
        except socket.timeout:
            print(f"{attempt}: no reply")
            continue
        via = re.search(rb"Via:[^\r\n]*", data)
        received = re.search(rb"received=([0-9.]+)", data)
        rport = re.search(rb"rport=(\d+)", data)
        print(
            f"{attempt}: {received.group(1).decode() if received else '?i'}:"
            f"{rport.group(1).decode() if rport else '?'}  {data.split(b'\r\n')[0].decode()}",
            flush=True,
        )
        time.sleep(8)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
