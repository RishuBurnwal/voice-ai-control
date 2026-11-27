"""Opt-in synthetic audio check: real Deepgram, loopback model emulator, no calls.

Run with the optional voice lock installed. Uses a small amount of Deepgram credit.
No transcripts, keys or request bodies are logged. This does not verify a cloud LLM.
"""
from __future__ import annotations

import asyncio
from collections import Counter, deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import time
import wave

import requests

from backend.config import Settings
from backend.llm_profiles import ModelRegistry
from backend.voice.local import build_worker


async def verify(settings, registry, audio, output):
    from loguru import logger
    logger.remove()  # Third-party debug messages can contain transcript text.
    locations = deque(maxlen=20)
    logger.add(lambda message: locations.append(f"{message.record['level'].name}:{message.record['module']}:{message.record['line']}"))
    from pipecat.frames.frames import InputAudioRawFrame, TTSAudioRawFrame
    from pipecat.processors.frame_processor import FrameProcessor
    from pipecat.workers.runner import WorkerRunner

    spoken = bytearray()
    received = asyncio.Event()
    started = None
    first_audio = None
    frame_counts = Counter()

    class Capture(FrameProcessor):
        async def process_frame(self, frame, direction):
            nonlocal first_audio
            await super().process_frame(frame, direction)
            frame_counts[type(frame).__name__] += 1
            if isinstance(frame, TTSAudioRawFrame):
                if first_audio is None:
                    first_audio = time.monotonic()
                spoken.extend(frame.audio)
                received.set()
            await self.push_frame(frame, direction)

    class PassThrough(FrameProcessor):
        async def process_frame(self, frame, direction):
            await super().process_frame(frame, direction)
            await self.push_frame(frame, direction)

    class Transport:
        def input(self):
            return PassThrough()
        def output(self):
            return Capture()

    worker, context = build_worker(Transport(), registry, {})
    runner = WorkerRunner(handle_sigint=False)
    await runner.add_workers(worker)

    async def feed():
        nonlocal started
        await asyncio.sleep(1)
        # 0.5s silence + synthetic English speech + 2s silence, PCM16 mono 16kHz.
        pcm = bytes(16000) + audio + bytes(64000)
        for offset in range(0, len(pcm), 640):
            await worker.queue_frames([InputAudioRawFrame(pcm[offset:offset+640], 16000, 1)])
            await asyncio.sleep(0.02)
        started = time.monotonic() - 2  # Approximate end of submitted speech.
        await asyncio.wait_for(received.wait(), timeout=25)
        await asyncio.sleep(3)  # Collect the short synthetic reply before shutdown.
        await runner.cancel()

    feeder = asyncio.create_task(feed())
    try:
        await asyncio.wait_for(asyncio.gather(runner.run(), feeder), timeout=45)
    except Exception:
        print(json.dumps({"output_frames": dict(frame_counts), "last_log_locations": list(locations)}))
        raise
    finally:
        feeder.cancel()
        await runner.cancel()
    if not spoken or first_audio is None or started is None:
        raise RuntimeError("No synthesized model reply reached the transport")
    if not any(item.get("role") == "user" for item in context.get_messages()):
        raise RuntimeError("No user transcription reached the model context")
    with wave.open(str(output), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(24000)
        wav.writeframes(spoken)
    return {"reply_audio_bytes": len(spoken), "speech_end_to_first_audio_seconds": round(max(0, first_audio-started), 3)}


def main():
    from loguru import logger
    logger.remove()
    settings = Settings(_env_file=os.environ.get("VOICE_ENV_FILE", ".env"))
    if not settings.deepgram_api_key.get_secret_value():
        print("UNVERIFIED: DEEPGRAM_API_KEY is missing")
        return 2
    calls = []

    class Vendor(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            calls.append(bool(any(item["role"] == "user" for item in body["messages"])))
            reply = json.dumps({"choices": [{"message": {"content": "Hello. How may I help you?"}}]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(reply)))
            self.end_headers()
            self.wfile.write(reply)
        def log_message(self, *_):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Vendor)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        response = requests.post("https://api.deepgram.com/v1/speak",
            headers={"Authorization": "Token " + settings.deepgram_api_key.get_secret_value()},
            params={"model": settings.tts_model, "encoding": "linear16", "sample_rate": 16000, "container": "wav"},
            json={"text": "Hello, I would like to leave a message for the office."}, timeout=(3, 10), allow_redirects=False)
        if response.status_code != 200:
            raise RuntimeError("Synthetic input speech unavailable")
        with wave.open(BytesIO(response.content), "rb") as wav:
            assert wav.getframerate() == 16000 and wav.getnchannels() == 1 and wav.getsampwidth() == 2
            audio = wav.readframes(wav.getnframes())
        with TemporaryDirectory(dir=".runtime", prefix="voice-proof-") as temporary:
            env_file = Path(temporary) / ".env"
            env_file.write_text("", encoding="utf-8")
            registry = ModelRegistry(settings, env_file)
            profile = registry.save({"name": "Synthetic loopback only", "provider": "custom",
                "protocol": "openai_chat_completions", "base_url": f"http://127.0.0.1:{server.server_port}/v1",
                "model_id": "synthetic", "context_window": 128000, "max_output_tokens": 128})
            registry.select(profile["id"])
            output = Path("memory/evidence/local-voice-synthetic-reply.wav")
            report = asyncio.run(verify(settings, registry, audio, output))
        assert calls and all(calls), "Speech did not reach the loopback model"
        print(json.dumps({"result": "PASS", "stt": "real_deepgram_stream", "tts": "real_deepgram_stream",
            "llm": "SYNTHETIC_LOOPBACK_EMULATOR", "browser_transport": "UNVERIFIED", "pstn": "UNVERIFIED",
            "model_requests": len(calls), "audio": str(output), **report}))
        return 0
    except Exception as error:
        print("Voice audio verification FAILED (" + type(error).__name__ + "); provider details withheld")
        return 1
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


if __name__ == "__main__":
    raise SystemExit(main())
