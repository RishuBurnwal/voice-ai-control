"""Private per-call WAV and heard-transcript persistence; no provider credentials."""
import asyncio
from datetime import datetime, timezone
from pathlib import Path
import threading
import time
from uuid import uuid4
import wave

from backend.session_files import session_dir, write_session_files

NOTICE = "This call is recorded and transcribed."


class VoiceArchive:
    def __init__(
        self,
        root: Path,
        *,
        transport: str,
        from_number: str = "Internal AI",
        to_number: str = "This browser",
    ):
        self.root = root
        self.started = time.monotonic()
        self.closed = False
        self.lock = threading.Lock()
        self.summary = {
            "call_id": "voice-" + uuid4().hex,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "status": "active", "provider": "local_voice", "transport": transport,
            "from_number": from_number, "to_number": to_number, "messages": [], "transcript": "",
            "recording_notice": NOTICE, "recording_format": "wav", "recording_channels": 2,
        }
        self.folder = session_dir(self.summary['created_at'], self.summary['call_id'], root)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.audio = wave.open(str(self.folder / 'recording.wav'), 'wb')
        self.audio.setnchannels(2)
        self.audio.setsampwidth(2)
        self.audio.setframerate(16000)
        self.audio.writeframes(b'')
        self.persist()

    def persist(self):
        write_session_files(self.summary, {"provider": "local_voice"}, self.root)

    def append_audio(self, audio: bytes, sample_rate: int, channels: int):
        with self.lock:
            if self.closed:
                return
            if sample_rate != 16000 or channels != 2:
                raise ValueError('Recording requires 16kHz stereo PCM')
            self.audio.writeframes(audio)

    def append_text(self, role: str, text: str):
        with self.lock:
            if self.closed or role not in ('user', 'assistant') or not text.strip():
                return
            if len(self.summary['messages']) >= 2000:
                return
            self.summary['messages'].append({"role": role, "content": text[:12000], "timestamp": datetime.now(timezone.utc).isoformat()})
            self.summary['transcript'] = '\n'.join(f"{m['role']}: {m['content']}" for m in self.summary['messages'])
            self.persist()

    def close(self, reason='disconnected'):
        with self.lock:
            if self.closed:
                return
            self.audio.close()
            self.closed = True
            self.summary.update(status='ended', ended_reason=reason,
                ended_at=datetime.now(timezone.utc).isoformat(), duration_seconds=round(time.monotonic()-self.started, 2))
            self.persist()


def transcript_tap(archive: VoiceArchive, role: str):
    from pipecat.frames.frames import TranscriptionFrame, TTSTextFrame
    from pipecat.processors.frame_processor import FrameProcessor, FrameDirection

    class TranscriptTap(FrameProcessor):
        async def process_frame(self, frame, direction):
            await super().process_frame(frame, direction)
            if direction == FrameDirection.DOWNSTREAM:
                if role == 'user' and isinstance(frame, TranscriptionFrame):
                    await asyncio.to_thread(archive.append_text, 'user', frame.text)
                elif role == 'assistant' and isinstance(frame, TTSTextFrame):
                    await asyncio.to_thread(archive.append_text, 'assistant', frame.text)
            await self.push_frame(frame, direction)

    return TranscriptTap()
