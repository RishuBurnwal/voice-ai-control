"""Registration-based SIP user agent for inbound calls.

Consumer SIP providers such as VoIP.ms hand a call to whichever address the subaccount last
registered from, which is the only routing that works behind NAT. LiveKit's SIP bridge has no
REGISTER client, so this module implements the small part of SIP the agent actually needs:
register with digest auth, answer one INVITE at a time, and carry G.711 audio over RTP.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
import hashlib
import logging
import os
import random
import re
import socket
import struct
import time
from typing import Callable

logger = logging.getLogger(__name__)

SAMPLE_RATE = 8000
FRAME_MS = 20
FRAME_SAMPLES = SAMPLE_RATE * FRAME_MS // 1000


# --- G.711 ---------------------------------------------------------------


def _ulaw_table() -> list[bytes]:
    table = []
    for value in range(256):
        u = ~value & 0xFF
        sign = u & 0x80
        exponent = (u >> 4) & 0x07
        mantissa = u & 0x0F
        sample = ((mantissa << 3) + 0x84) << exponent
        sample -= 0x84
        table.append(struct.pack("<h", -sample if sign else sample))
    return table


_ULAW_TO_PCM = _ulaw_table()


def ulaw_to_pcm(data: bytes) -> bytes:
    return b"".join(_ULAW_TO_PCM[byte] for byte in data)


def pcm_to_ulaw(data: bytes) -> bytes:
    count = len(data) // 2
    samples = struct.unpack("<%dh" % count, data[: count * 2])
    out = bytearray(count)
    for index, sample in enumerate(samples):
        sign = 0x80 if sample < 0 else 0
        value = -sample if sample < 0 else sample
        if value > 32635:
            value = 32635
        value += 0x84
        exponent = value.bit_length() - 8
        if exponent < 0:
            exponent = 0
        elif exponent > 7:
            exponent = 7
        mantissa = (value >> (exponent + 3)) & 0x0F
        out[index] = ~(sign | (exponent << 4) | mantissa) & 0xFF
    return bytes(out)


# --- helpers -------------------------------------------------------------


def _md5(text: str) -> str:
    return hashlib.md5(text.encode("utf-8")).hexdigest()


def _header(message: str, name: str) -> str:
    match = re.search(rf"^{name}\s*:\s*(.+)$", message, re.IGNORECASE | re.MULTILINE)
    return match.group(1).strip() if match else ""


def _tag(value: str) -> str:
    match = re.search(r";tag=([^;\s]+)", value)
    return match.group(1) if match else ""


def _random_token(length: int = 12) -> str:
    return "".join(random.choice("abcdefghijklmnopqrstuvwxyz0123456789") for _ in range(length))


def _is_public(address: str) -> bool:
    """Carrier replies sometimes echo their own RFC1918 hop; that is never dialable."""
    return not (
        address.startswith(("10.", "127.", "192.168.", "172.", "169.254.", "0."))
    )


def _uri_user(header: str) -> str:
    """Pull the phone number or account out of a From/To header."""
    match = re.search(r"sip:([^@;>\s]+)", header)
    return match.group(1) if match else ""


@dataclass
class SipCredentials:
    username: str
    password: str
    server: str = "sip.voip.ms"
    port: int = 5060
    did: str = ""

    @classmethod
    def from_env(cls) -> "SipCredentials":
        return cls(
            username=os.environ.get("VOIPMS_SIP_USERNAME", "").strip(),
            password=os.environ.get("VOIPMS_SIP_PASSWORD", "").strip(),
            server=(os.environ.get("VOIPMS_SIP_SERVER", "sip.voip.ms").strip() or "sip.voip.ms"),
            port=int(os.environ.get("VOIPMS_SIP_PORT", "5060")),
            did=os.environ.get("VOIPMS_DID", "").strip(),
        )


@dataclass
class SipCall:
    call_id: str
    from_header: str
    to_header: str
    remote_host: str
    remote_port: int
    caller: str = ""
    callee: str = ""
    payload_type: int = 0
    local_tag: str = field(default_factory=lambda: _random_token(10))
    answered: bool = False


class SipUserAgent(asyncio.DatagramProtocol):
    """Registers a subaccount and answers inbound calls; audio is passed as 8 kHz PCM16."""

    def __init__(
        self,
        credentials: SipCredentials,
        on_call: Callable[[SipCall], None],
        on_audio: Callable[[bytes], None],
        on_hangup: Callable[[], None] | None = None,
    ) -> None:
        self.credentials = credentials
        self.on_call = on_call
        self.on_audio = on_audio
        self.on_hangup = on_hangup or (lambda: None)
        self.transport: asyncio.DatagramTransport | None = None
        self.local_port = 0
        self.public_port = 0
        self.server_addr: tuple[str, int] = ("", 0)
        self.public_ip = ""
        self.rtp_transport: asyncio.DatagramTransport | None = None
        self.rtp_port = 0
        self.rtp_remote: tuple[str, int] | None = None
        self.call: SipCall | None = None
        self.registered = False
        self._force_register = False
        self._rtp_out_seen = False
        self._rtp_in_seen = False
        self._nonce = ""
        self._realm = ""
        self._qop = ""
        self._cseq = 1
        # A registrar binds the challenge nonce to one dialog; retries must reuse these.
        self._reg_call_id = f"{_random_token(20)}@voice-agent"
        self._reg_tag = _random_token(10)
        self._register_task: asyncio.Task | None = None
        self._last_ok: str = ""
        self._ack_timer: asyncio.TimerHandle | None = None

    # --- transport ------------------------------------------------------

    async def start(self) -> None:
        loop = asyncio.get_running_loop()
        self.transport, _ = await loop.create_datagram_endpoint(
            lambda: self, local_addr=("0.0.0.0", 0)
        )
        self.local_port = self.transport.get_extra_info("sockname")[1]
        self.public_port = self.local_port
        self.server_addr = await loop.run_in_executor(
            None,
            lambda: socket.getaddrinfo(
                self.credentials.server, self.credentials.port, type=socket.SOCK_DGRAM
            )[0][4],
        )
        self.public_ip = await self._discover_public_ip()
        logger.info(
            "SIP UA on port %s, public %s, carrier %s",
            self.local_port, self.public_ip, self.server_addr[0],
        )
        self._register_task = asyncio.create_task(self._register_loop())
        self._keepalive_task = asyncio.create_task(self._keepalive_loop())

    async def _keepalive_loop(self) -> None:
        """Hold the NAT mapping open; a browser-style tunnel drops UDP state quickly."""
        while True:
            await asyncio.sleep(20)
            if not self.transport:
                return
            user = self.credentials.username
            server = self._realm or self.credentials.server
            self._cseq += 1
            options = "\r\n".join(
                [
                    f"OPTIONS sip:{server} SIP/2.0",
                    f"Via: SIP/2.0/UDP {self.public_ip}:{self.public_port};branch=z9hG4bK{_random_token()};rport",
                    "Max-Forwards: 70",
                    f"From: <sip:{user}@{server}>;tag={self._reg_tag}",
                    f"To: <sip:{server}>",
                    f"Call-ID: {self._reg_call_id}",
                    f"CSeq: {self._cseq} OPTIONS",
                    "User-Agent: voice-agent",
                    "Content-Length: 0",
                ]
            )
            try:
                self._send(options + "\r\n\r\n")
            except OSError:
                return
    async def stop(self) -> None:
        for task in (getattr(self, "_register_task", None), getattr(self, "_keepalive_task", None)):
            if task:
                task.cancel()
        if self.transport:
            self.transport.close()

    async def _discover_public_ip(self) -> str:
        """Ask a STUN server for the mapping of *this* socket.

        A separate probe socket can leave through a different tunnel node, and then the
        Contact address we register is not the one the carrier can reach us on.
        """
        loop = asyncio.get_running_loop()
        stun_address = await loop.run_in_executor(
            None,
            lambda: socket.getaddrinfo("stun.l.google.com", 19302, type=socket.SOCK_DGRAM)[0][4],
        )
        transaction = os.urandom(12)
        future: asyncio.Future = loop.create_future()
        self._stun_future = future
        if not self.transport:
            return "127.0.0.1"
        self.transport.sendto(
            struct.pack(">HHI", 0x0001, 0, 0x2112A442) + transaction, stun_address
        )
        try:
            data = await asyncio.wait_for(future, timeout=4)
            return self._mapped_address(data, transaction)
        except Exception as error:  # noqa: BLE001 - STUN is best effort
            logger.debug("STUN lookup failed (%s)", type(error).__name__)
            return "127.0.0.1"
        finally:
            self._stun_future = None

    @staticmethod
    def _mapped_address(data: bytes, transaction: bytes) -> str:
        """Read XOR-MAPPED-ADDRESS (or legacy MAPPED-ADDRESS) from a STUN reply."""
        index = 20
        while index + 4 <= len(data):
            attribute, length = struct.unpack(">HH", data[index : index + 4])
            value = data[index + 4 : index + 4 + length]
            if attribute == 0x0020 and len(value) >= 8:
                masked = bytes(a ^ b for a, b in zip(value[4:8], struct.pack(">I", 0x2112A442)))
                return socket.inet_ntoa(masked)
            if attribute == 0x0001 and len(value) >= 8:
                return socket.inet_ntoa(value[4:8])
            index += 4 + length + ((4 - length % 4) % 4)
        raise ValueError("no mapped address in STUN reply")

    # --- registration ---------------------------------------------------

    def _send(self, message: str) -> None:
        if self.transport:
            self.transport.sendto(message.encode("utf-8"), self.server_addr)

    async def _register_loop(self) -> None:
        backoff = 5
        while True:
            try:
                await self._register_once()
                self.registered = True
                logger.info(
                    "Registered %s at %s:%s (carrier-visible)",
                    self.credentials.username, self.public_ip, self.public_port,
                )
                backoff = 5
                self._force_register = False
                for _ in range(45):
                    if self._force_register:
                        break
                    await asyncio.sleep(1)
            except Exception as error:  # noqa: BLE001 - keep the line alive
                self.registered = False
                logger.warning("SIP register failed (%s); retrying", type(error).__name__)
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 60)

    def _observe_mapping(self, message: str) -> None:
        """The tunnel can move us to a new address; the carrier then dials a dead Contact.

        Only the auth challenge carries the SBC's view of our public address; success
        replies are rewritten by an internal hop (172.x), which is never dialable.
        """
        if not message.startswith(("SIP/2.0 401", "SIP/2.0 407")):
            return
        via = _header(message, "Via")
        received = re.search(r"received=([0-9.]+)", via)
        rport = re.search(r"rport=(\d+)", via)
        if not (received and rport):
            return
        address, port = received.group(1), int(rport.group(1))
        if not _is_public(address):
            return
        if (address, port) == (self.public_ip, self.public_port):
            return
        logger.info("Tunnel mapping moved to %s:%s; refreshing registration", address, port)
        self.public_ip, self.public_port = address, port
        self._force_register = True

    async def _register_once(self) -> None:
        loop = asyncio.get_running_loop()
        future: asyncio.Future = loop.create_future()
        self._register_future = future
        self._send(self._register_message(auth=False))
        reply = await asyncio.wait_for(future, timeout=10)
        if reply.startswith("SIP/2.0 401") or reply.startswith("SIP/2.0 407"):
            # The carrier echoes what it saw in Via: received=/rport=. That address is the
            # only one the carrier can actually dial back, so prefer it over any STUN guess.
            via = _header(reply, "Via")
            received = re.search(r"received=([0-9.]+)", via)
            if received and _is_public(received.group(1)):
                self.public_ip = received.group(1)
            rport = re.search(r"rport=(\d+)", via)
            if rport:
                self.public_port = int(rport.group(1))
            self._read_challenge(reply)
            future = loop.create_future()
            self._register_future = future
            self._send(self._register_message(auth=True))
            reply = await asyncio.wait_for(future, timeout=10)
        if not reply.startswith("SIP/2.0 2"):
            logger.warning("SIP register rejected: %s", reply.splitlines()[0])
            raise RuntimeError(reply.splitlines()[0])

    def _read_challenge(self, reply: str) -> None:
        header = _header(reply, "WWW-Authenticate") or _header(reply, "Proxy-Authenticate")
        logger.warning("SIP challenge: %s", header)
        self._realm = (re.search(r'realm="([^"]*)"', header) or [None, ""])[1]
        self._nonce = (re.search(r'nonce="([^"]*)"', header) or [None, ""])[1]
        qop = re.search(r"qop=\"?([^\",]*)", header)
        self._qop = "auth" if qop and "auth" in qop.group(1) else ""

    def _auth_header(self, method: str, uri: str) -> str:
        user = self.credentials.username
        ha1 = _md5(f"{user}:{self._realm}:{self.credentials.password}")
        ha2 = _md5(f"{method}:{uri}")
        if self._qop == "auth":
            cnonce = _random_token(16)
            nc = "00000001"
            response = _md5(f"{ha1}:{self._nonce}:{nc}:{cnonce}:auth:{ha2}")
            return (
                f'Digest username="{user}", realm="{self._realm}", nonce="{self._nonce}", '
                f'uri="{uri}", response="{response}", qop=auth, nc={nc}, cnonce="{cnonce}"'
            )
        response = _md5(f"{ha1}:{self._nonce}:{ha2}")
        return (
            f'Digest username="{user}", realm="{self._realm}", nonce="{self._nonce}", '
            f'uri="{uri}", response="{response}"'
        )

    def _register_message(self, auth: bool) -> str:
        server = self._realm or self.credentials.server
        user = self.credentials.username
        uri = f"sip:{server}"
        self._cseq += 1
        headers = [
            f"REGISTER {uri} SIP/2.0",
            f"Via: SIP/2.0/UDP {self.public_ip}:{self.public_port};branch=z9hG4bK{_random_token()};rport",
            "Max-Forwards: 70",
            f"From: <sip:{user}@{server}>;tag={self._reg_tag}",
            f"To: <sip:{user}@{server}>",
            f"Call-ID: {self._reg_call_id}",
            f"CSeq: {self._cseq} REGISTER",
            f"Contact: <sip:{user}@{self.public_ip}:{self.public_port};transport=udp>",
            "Expires: 300",
            "User-Agent: voice-agent",
        ]
        if auth:
            headers.append(f"Authorization: {self._auth_header('REGISTER', uri)}")
        headers.append("Content-Length: 0")
        return "\r\n".join(headers) + "\r\n\r\n"

    # --- inbound call ---------------------------------------------------

    def datagram_received(self, data: bytes, addr) -> None:
        if len(data) >= 20 and data[0] == 0x01 and data[1] == 0x01:
            future = getattr(self, "_stun_future", None)
            if future and not future.done():
                future.set_result(data)
            return
        try:
            message = data.decode("utf-8", "replace")
        except Exception:  # noqa: BLE001 - ignore undecodable datagrams
            return
        first = message.split("\r\n", 1)[0]
        if message.startswith("SIP/2.0"):
            self._observe_mapping(message)
            future = getattr(self, "_register_future", None)
            if future and not future.done():
                future.set_result(message)
            self._last_ok = message
            return
        method = first.split(" ")[0].upper()
        if method == "INVITE":
            logger.info("INVITE received from %s", addr[0])
            asyncio.create_task(self._handle_invite(message, addr))
        elif method == "ACK":
            return
        elif method == "BYE":
            self._respond(message, addr, 200, "OK")
            self._hangup()
        elif method == "CANCEL":
            self._respond(message, addr, 200, "OK")
            self._hangup()
        elif method == "OPTIONS":
            self._respond(message, addr, 200, "OK")
        elif method == "REGISTER":
            self._respond(message, addr, 200, "OK")

    def _base_response(self, request: str, code: int, reason: str) -> list[str]:
        return [
            f"SIP/2.0 {code} {reason}",
            f"Via: {_header(request, 'Via')}",
            f"From: {_header(request, 'From')}",
            f"To: {_header(request, 'To')}",
            f"Call-ID: {_header(request, 'Call-ID')}",
            f"CSeq: {_header(request, 'CSeq')}",
            "User-Agent: voice-agent",
        ]

    def _respond(self, request: str, addr, code: int, reason: str) -> None:
        headers = self._base_response(request, code, reason)
        headers.append("Content-Length: 0")
        if self.transport:
            self.transport.sendto(("\r\n".join(headers) + "\r\n\r\n").encode(), addr)

    async def _handle_invite(self, request: str, addr) -> None:
        if self.call is not None:
            self._respond(request, addr, 486, "Busy Here")
            return
        self._respond(request, addr, 100, "Trying")
        to_header = _header(request, "To")
        local_tag = _random_token(10)
        if ";tag=" not in to_header:
            to_header = f"{to_header};tag={local_tag}"
        body = request.split("\r\n\r\n", 1)[1] if "\r\n\r\n" in request else ""
        remote = re.search(r"m=audio\s+(\d+)\s+RTP/AVP\s+([\d ]+)", body)
        connection = re.search(r"c=IN IP4\s+([0-9.]+)", body)
        if not remote or not connection:
            self._respond(request, addr, 488, "Not Acceptable Here")
            return
        remote_port = int(remote.group(1))
        payloads = [int(item) for item in remote.group(2).split()]
        payload = 0 if 0 in payloads else (8 if 8 in payloads else 0)

        await self._open_rtp((connection.group(1), remote_port))
        self.call = SipCall(
            call_id=_header(request, "Call-ID"),
            from_header=_header(request, "From"),
            to_header=to_header,
            remote_host=connection.group(1),
            remote_port=remote_port,
            caller=_uri_user(_header(request, "From")),
            callee=_uri_user(_header(request, "To")) or self.credentials.did,
            payload_type=payload,
            local_tag=local_tag,
        )
        self._respond(request, addr, 180, "Ringing")
        sdp = (
            "v=0\r\n"
            f"o=- {int(time.time())} 1 IN IP4 {self.public_ip}\r\n"
            "s=voice-agent\r\n"
            f"c=IN IP4 {self.public_ip}\r\n"
            "t=0 0\r\n"
            f"m=audio {self.rtp_port} RTP/AVP {payload}\r\n"
            f"a=rtpmap:{payload} {'PCMU' if payload == 0 else 'PCMA'}/8000\r\n"
            "a=ptime:20\r\n"
            "a=sendrecv\r\n"
        )
        headers = self._base_response(request, 200, "OK")
        headers[3] = f"To: {to_header}"
        headers.append("Contact: <sip:" + self.credentials.username + "@" + self.public_ip + ":" + str(self.public_port) + ">")
        headers.append("Content-Type: application/sdp")
        headers.append(f"Content-Length: {len(sdp.encode())}")
        message = "\r\n".join(headers) + "\r\n\r\n" + sdp
        if self.transport:
            self.transport.sendto(message.encode(), addr)
        self.call.answered = True
        logger.info("Inbound call answered from %s", self.call.remote_host)
        self.on_call(self.call)

    async def _open_rtp(self, remote: tuple[str, int]) -> None:
        loop = asyncio.get_running_loop()
        agent = self

        class _Rtp(asyncio.DatagramProtocol):
            def datagram_received(inner, data: bytes, addr) -> None:  # noqa: N805
                if len(data) < 12:
                    return
                if not agent._rtp_in_seen:
                    agent._rtp_in_seen = True
                    logger.info("RTP audio from caller received")
                payload = data[12:]
                agent.on_audio(ulaw_to_pcm(payload))

        self.rtp_remote = remote
        self._rtp_in_seen = False
        self._rtp_out_seen = False
        self.rtp_transport, _ = await loop.create_datagram_endpoint(
            _Rtp, local_addr=("0.0.0.0", 0)
        )
        self.rtp_port = self.rtp_transport.get_extra_info("sockname")[1]
        # A packet to the carrier opens the NAT mapping for inbound RTP.
        self.rtp_transport.sendto(b"\x80\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00", remote)

    def send_audio(self, pcm: bytes) -> None:
        """Send 8 kHz PCM16 audio as 20 ms RTP packets."""
        if not (self.call and self.rtp_transport and self.rtp_remote):
            return
        if self.call.payload_type != 0:
            return
        if not self._rtp_out_seen:
            self._rtp_out_seen = True
            logger.info("RTP audio to caller started")
        for offset in range(0, len(pcm), FRAME_SAMPLES * 2):
            chunk = pcm[offset : offset + FRAME_SAMPLES * 2]
            if not chunk:
                continue
            payload = pcm_to_ulaw(chunk)
            self._rtp_sequence = (getattr(self, "_rtp_sequence", 0) + 1) & 0xFFFF
            self._rtp_timestamp = (getattr(self, "_rtp_timestamp", 0) + FRAME_SAMPLES) & 0xFFFFFFFF
            header = struct.pack(
                ">BBHII",
                0x80,
                self.call.payload_type,
                self._rtp_sequence,
                self._rtp_timestamp,
                0,
            )
            self.rtp_transport.sendto(header + payload, self.rtp_remote)

    def _hangup(self) -> None:
        call = self.call
        self.call = None
        self.rtp_remote = None
        if self.rtp_transport:
            self.rtp_transport.close()
            self.rtp_transport = None
        if call is not None:
            logger.info("Call ended")
            self.on_hangup()
