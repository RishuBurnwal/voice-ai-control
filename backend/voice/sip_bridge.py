"""Answer inbound VoIP.ms calls with the saved AI Persona.

Runs as its own process next to the API and voice worker: it keeps the subaccount registered
so the carrier can deliver calls behind NAT, then hands each answered call to the same Pipecat
pipeline the browser uses.

    python -m backend.voice.sip_bridge
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
from pathlib import Path
import sys

from backend.database import create_pool
from backend.llm_profiles import ModelRegistry
from backend.soul_store import get_soul
from backend.voice.local import build_worker, voice_settings
from backend.voice.recording import VoiceArchive
from backend.voice.sip_transport import SipTransport
from backend.voice.sip_ua import SipCall, SipCredentials, SipUserAgent

logger = logging.getLogger("voice.sip")


class SipBridge:
    """One process, one registered line, one call at a time."""

    def __init__(self) -> None:
        self.settings = voice_settings()
        self.soul: dict | None = None
        self.registry: ModelRegistry | None = None
        self.agent: SipUserAgent | None = None
        self.input = None
        self._runner = None
        self._task: asyncio.Task | None = None

    async def prepare(self) -> None:
        pool = create_pool(self.settings)
        try:
            pool.open()
            await asyncio.to_thread(pool.wait, timeout=self.settings.db_startup_timeout)
            self.soul = await asyncio.to_thread(get_soul, pool)
        finally:
            await asyncio.to_thread(pool.close)
        if not self.soul:
            raise RuntimeError("Start the dashboard backend once to initialize the agent persona")
        self.registry = ModelRegistry(self.settings, Path(os.environ.get("VOICE_ENV_FILE", ".env")))

    # --- SIP callbacks ---------------------------------------------------

    def on_call(self, call: SipCall) -> None:
        logger.info("Inbound call from %s", call.remote_host)
        if self._task and not self._task.done():
            logger.warning("Call already in progress; ignoring new INVITE")
            return
        self._task = asyncio.get_running_loop().create_task(self._run_call())

    def on_audio(self, pcm_8k: bytes) -> None:
        if self.input is not None:
            self.input.feed(pcm_8k)

    def on_hangup(self) -> None:
        runner = self._runner
        if runner is not None:
            asyncio.get_running_loop().create_task(runner.cancel())

    # --- pipeline --------------------------------------------------------

    async def _run_call(self) -> None:
        from pipecat.workers.runner import WorkerRunner

        transport = SipTransport(self.agent)  # type: ignore[arg-type]
        self.input = transport.input()
        archive = (
            VoiceArchive(
                Path(self.settings.call_session_root),
                transport="sip",
                from_number=call.caller or call.remote_host,
                to_number=call.callee or self.settings.voipms_did,
            )
            if self.settings.voice_recording_enabled
            else None
        )
        try:
            worker, _ = build_worker(
                transport, self.registry, self.soul, archive=archive,
                sample_in=8000, sample_out=8000,
            )
            runner = WorkerRunner(handle_sigint=False)
            await runner.add_workers(worker)
            self._runner = runner
            guard = asyncio.create_task(self._duration_guard(runner))
            try:
                await runner.run()
            finally:
                guard.cancel()
                self._runner = None
        except asyncio.CancelledError:
            raise
        except Exception as error:  # noqa: BLE001 - a failed call must not kill the line
            logger.warning("Call pipeline failed (%s): %s", type(error).__name__, str(error)[:200])
        finally:
            self.input = None
            if archive:
                try:
                    await asyncio.to_thread(archive.close)
                except Exception:  # noqa: BLE001 - archive is best effort
                    pass

    async def _duration_guard(self, runner) -> None:
        limit = min(max(int((self.soul or {}).get("max_duration_seconds") or 600), 30), 3600)
        await asyncio.sleep(limit)
        await runner.cancel()


async def serve() -> int:
    from dotenv import load_dotenv

    load_dotenv(os.environ.get("VOICE_ENV_FILE", ".env"))
    credentials = SipCredentials.from_env()
    if not credentials.username or not credentials.password:
        print("Set VOIPMS_SIP_USERNAME and VOIPMS_SIP_PASSWORD in .env", file=sys.stderr)
        return 2
    bridge = SipBridge()
    await bridge.prepare()
    agent = SipUserAgent(
        credentials,
        on_call=bridge.on_call,
        on_audio=bridge.on_audio,
        on_hangup=bridge.on_hangup,
    )
    bridge.agent = agent
    await agent.start()
    print(
        f"SIP line {credentials.username}@{credentials.server}:{credentials.port} "
        f"registered for {credentials.did or 'the account DID'}",
        flush=True,
    )
    await asyncio.Event().wait()
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Answer inbound calls over a registered SIP line")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    credentials = SipCredentials.from_env()
    if args.check:
        if credentials.username and credentials.password:
            print("SIP credentials present")
            return 0
        print("SIP credentials missing")
        return 2
    try:
        return asyncio.run(serve())
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
