"""Proxy browser PCM to Deepgram streaming listen. One WebSocket per speaker."""

from __future__ import annotations

import asyncio
import json
import logging

from fastapi import WebSocket, WebSocketDisconnect

logger = logging.getLogger(__name__)


async def proxy_deepgram(ws: WebSocket, api_key: str, model: str, speaker: str, sample_rate: int) -> None:
    if not api_key:
        await ws.close(code=4403)
        return
    rate = sample_rate if 8000 <= sample_rate <= 48000 else 16000
    url = (
        "wss://api.deepgram.com/v1/listen"
        f"?model={model}&encoding=linear16&sample_rate={rate}"
        "&channels=1&punctuate=true&interim_results=false&smart_format=true"
    )
    try:
        import websockets
    except ImportError:
        await ws.close(code=1011)
        return
    try:
        headers = {"Authorization": f"Token {api_key}"}
        try:
            connection = websockets.connect(url, additional_headers=headers, max_size=None)
        except TypeError:
            connection = websockets.connect(url, extra_headers=headers, max_size=None)
        async with connection as deepgram:
            async def client_to_deepgram() -> None:
                try:
                    while True:
                        message = await ws.receive()
                        if message.get("type") == "websocket.disconnect":
                            break
                        data = message.get("bytes")
                        if data:
                            await deepgram.send(data)
                except WebSocketDisconnect:
                    pass
                try:
                    await deepgram.send(json.dumps({"type": "CloseStream"}))
                except Exception:
                    pass

            async def deepgram_to_client() -> None:
                async for raw in deepgram:
                    try:
                        body = json.loads(raw)
                    except json.JSONDecodeError:
                        continue
                    alts = body.get("channel", {}).get("alternatives") or []
                    text = str((alts[0] if alts else {}).get("transcript") or "").strip()
                    if not text or not body.get("is_final", True):
                        continue
                    await ws.send_json(
                        {
                            "speaker": speaker,
                            "text": text,
                            "start": float(body.get("start") or 0),
                        }
                    )

            await asyncio.gather(client_to_deepgram(), deepgram_to_client())
    except Exception:
        logger.exception("Deepgram live proxy failed")
        try:
            await ws.close(code=1011)
        except Exception:
            pass
