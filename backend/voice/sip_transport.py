"""Pipecat transport that turns a registered SIP call into agent audio.

The pipeline elsewhere expects `transport.input()` and `transport.output()`; this module
implements exactly that contract on top of the SIP user agent, converting between the
carrier's 8 kHz G.711 stream and the pipeline's 16 kHz in / 24 kHz out.
"""

from __future__ import annotations

import asyncio
import logging

import numpy as np

from pipecat.frames.frames import InputAudioRawFrame, OutputAudioRawFrame, StartFrame
from pipecat.transports.base_input import BaseInputTransport
from pipecat.transports.base_output import BaseOutputTransport
from pipecat.transports.base_transport import BaseTransport, TransportParams

from backend.voice.sip_ua import SipUserAgent

logger = logging.getLogger(__name__)


def resample(pcm: bytes, source_rate: int, target_rate: int) -> bytes:
    """Linear resample of PCM16 mono; returns unchanged bytes when rates match."""
    if source_rate == target_rate or not pcm:
        return pcm
    samples = np.frombuffer(pcm, dtype="<i2")
    count = int(round(len(samples) * target_rate / source_rate))
    if count <= 0:
        return b""
    positions = np.linspace(0, len(samples) - 1, count, dtype=np.float64)
    resampled = np.interp(positions, np.arange(len(samples)), samples.astype(np.float64))
    return np.clip(resampled, -32768, 32767).astype("<i2").tobytes()


class SipInputTransport(BaseInputTransport):
    def __init__(self, params: TransportParams, agent: SipUserAgent):
        super().__init__(params)
        self._agent = agent
        self._rate = params.audio_in_sample_rate or 16000

    async def start(self, frame: StartFrame):
        await super().start(frame)
        await self.set_transport_ready(frame)

    def feed(self, pcm_8k: bytes) -> None:
        """Called from the SIP agent for every 20 ms of carrier audio."""
        frame = InputAudioRawFrame(
            audio=resample(pcm_8k, 8000, self._rate),
            sample_rate=self._rate,
            num_channels=1,
        )
        asyncio.get_running_loop().create_task(self.push_audio_frame(frame))


class SipOutputTransport(BaseOutputTransport):
    def __init__(self, params: TransportParams, agent: SipUserAgent):
        super().__init__(params)
        self._agent = agent

    async def start(self, frame: StartFrame):
        await super().start(frame)
        # Without this the base class has no media sender and every TTS frame is dropped.
        await self.set_transport_ready(frame)

    async def write_audio_frame(self, frame: OutputAudioRawFrame) -> bool:
        self._agent.send_audio(resample(frame.audio, frame.sample_rate, 8000))
        return True


class SipTransport(BaseTransport):
    """Transport bound to one inbound call.

    G.711 is 8 kHz, so the pipeline is configured for 8 kHz in both directions and no
    resampling happens between the carrier and the speech services.
    """

    def __init__(self, agent: SipUserAgent, sample_in: int = 8000, sample_out: int = 8000):
        super().__init__(name="sip")
        self._params = TransportParams(
            audio_in_enabled=True,
            audio_out_enabled=True,
            audio_in_sample_rate=sample_in,
            audio_out_sample_rate=sample_out,
        )
        self._input = SipInputTransport(self._params, agent)
        self._output = SipOutputTransport(self._params, agent)

    def input(self):
        return self._input

    def output(self):
        return self._output
