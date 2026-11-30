"""Probe whether a SIP WebSocket endpoint answers, over TLS or plain.

`wss://host:8089/ws` is what SIP.js in the browser expects. If the port answers nothing at
all, the provider has no browser endpoint and the page can never register, no matter what
credentials we hand it.

    python tools/ws_probe.py ws.voip.ms 8089 /ws
"""

from __future__ import annotations

import base64
import os
import socket
import ssl
import sys


def handshake(host: str, port: int, path: str, tls: bool) -> str:
    key = base64.b64encode(os.urandom(16)).decode()
    request = (
        f"GET {path} HTTP/1.1\r\n"
        f"Host: {host}:{port}\r\n"
        "Upgrade: websocket\r\n"
        "Connection: Upgrade\r\n"
        f"Sec-WebSocket-Key: {key}\r\n"
        "Sec-WebSocket-Version: 13\r\n"
        "Sec-WebSocket-Protocol: sip\r\n\r\n"
    )
    raw = socket.create_connection((host, port), timeout=8)
    try:
        if tls:
            raw = ssl._create_unverified_context().wrap_socket(raw, server_hostname=host)
        raw.sendall(request.encode())
        raw.settimeout(8)
        reply = raw.recv(200)
        return reply.decode("latin-1", "replace").splitlines()[0] if reply else "<empty>"
    finally:
        raw.close()


def main() -> int:
    host = sys.argv[1] if len(sys.argv) > 1 else "ws.voip.ms"
    port = int(sys.argv[2]) if len(sys.argv) > 2 else 8089
    path = sys.argv[3] if len(sys.argv) > 3 else "/ws"
    for tls in (True, False):
        scheme = "wss" if tls else "ws"
        try:
            print(f"{scheme}://{host}:{port}{path} -> {handshake(host, port, path, tls)}")
        except Exception as error:  # noqa: BLE001 - report whatever the network says
            print(f"{scheme}://{host}:{port}{path} -> {type(error).__name__}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
