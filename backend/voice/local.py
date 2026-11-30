"""Optional native browser voice worker. Run python -m backend.voice.local --check first."""
from __future__ import annotations

import argparse
import asyncio
import os
from pathlib import Path
import sys
import logging
import re

from backend.config import Settings
from backend.llm_profiles import ModelRegistry, ModelRequestError, complete_selected
from backend.safety import EMERGENCY_SCRIPT, classify_turn, check_response_quality
from backend.soul_store import build_system_prompt

ACTIVE_BOTS = 0


def local_voice_allowed_origins(voice_port: int, extra: list[str] | None = None) -> set[str]:
    allowed = {f"http://localhost:{voice_port}", f"http://127.0.0.1:{voice_port}"}
    for origin in extra or []:
        host = origin.rstrip("/")
        if host.startswith("http://localhost:") or host.startswith("http://127.0.0.1:"):
            allowed.add(host)
    return allowed


def is_loopback_http_origin(origin: str) -> bool:
    return bool(re.fullmatch(r"http://(?:localhost|127\.0\.0\.1):\d{2,5}", origin.rstrip("/")))


def voice_origin_blocked(origin: str | None, allowed: set[str]) -> bool:
    if not origin:
        return False
    host = origin.rstrip("/")
    return host not in allowed and not is_loopback_http_origin(host)


def voice_cors_headers(origin: str | None, allowed: set[str]) -> dict[str, str]:
    if not origin or voice_origin_blocked(origin, allowed):
        return {}
    return {
        "Access-Control-Allow-Origin": origin.rstrip("/"),
        "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
        "Access-Control-Allow-Headers": "content-type",
    }


def voice_settings():
    """Refresh saved model credentials even when the launcher exported older env values."""
    from dotenv import dotenv_values
    from pydantic import SecretStr
    path = Path(os.environ.get("VOICE_ENV_FILE", ".env"))
    settings = Settings(_env_file=path)
    values = dotenv_values(path)
    for name in ("llm_profiles_json", "llm_primary_profile", "llm_fallback_profile", "deepgram_api_key"):
        if name.upper() in values:
            value = values[name.upper()] or ""
            setattr(settings, name, SecretStr(value) if name in ("llm_profiles_json", "deepgram_api_key") else value)
    return settings


def configure_voice_logging():
    """Pipecat's runner replaces sinks; redact records before any sink can format them."""
    from loguru import logger
    def redact(record):
        record["message"] = f"Voice runtime event ({record['module']}:{record['line']})"
        record["exception"] = None
        record["extra"] = {}
    logger.configure(patcher=redact)


def configuration_problems(settings: Settings) -> list[str]:
    """Return setting names only; never print configured values or keys."""
    missing = []
    if not settings.deepgram_api_key.get_secret_value():
        missing.append("DEEPGRAM_API_KEY")
    if not settings.llm_primary_profile:
        missing.append("LLM_PRIMARY_PROFILE (select a model in dashboard Settings)")
    else:
        registry = ModelRegistry(settings, Path(".env"))
        profile = registry.get(settings.llm_primary_profile)
        if not profile.api_key.get_secret_value() and profile.provider != "custom":
            missing.append("API key for the selected primary model")
    return missing


def safe_reply(registry: ModelRegistry, messages: list[dict], *, generic: bool = False) -> str:
    """Apply receptionist gates before any model output can reach text-to-speech."""
    latest = next((message["content"] for message in reversed(messages) if message.get("role") == "user"), "")
    classification = classify_turn(latest)
    if classification.is_emergency:
        return EMERGENCY_SCRIPT
    generic_business_question = generic and classification.primary_intent == "unclassified" and classification.error is None
    identity_question = (
        classification.primary_intent == "unclassified"
        and classification.error is None
        and not classification.requires_clinical_escalation
        and classification.risk_level.value == "routine"
        and re.fullmatch(
            r"(?:what(?:'s| is) your name(?:,? and which company do you represent)?|"
            r"who are you|which company do you (?:represent|work for))[?.! ]*",
            latest.strip(), re.IGNORECASE,
        ) is not None
    )
    # Clinic classifier fail-closes unclassified speech to a human. This local bot has
    # no human; only real handoff intents, clinical risk, or classifier errors skip the model.
    local_handoff = (
        classification.primary_intent == "human_request"
        or classification.requires_clinical_escalation
        or classification.error is not None
    )
    if local_handoff and not (generic_business_question or identity_question):
        return "This local voice session cannot connect a human. Please contact the business directly."
    if (re.search(r"\b(?:contact|connect|reach|transfer|speak|talk)\b", latest, re.IGNORECASE)
            and re.search(r"\b(?:office|business|team|human|person|staff|employee|someone)\b", latest, re.IGNORECASE)):
        return "This voice session cannot transfer calls or send messages to a team. Please use the business's published contact details."
    result = complete_selected(registry, messages)
    unavailable_offer = r"\b(?:i|we)\s+(?:can|will|shall)\s+(?:help\s+)?(?:transfer\s+(?:you|your call)|connect\s+you\s+(?:to|with)|route\s+your\s+call|(?:pass|send|forward|deliver)\b.{0,100}\b(?:message|along|team|office))\b"
    if re.search(unavailable_offer, result["text"], re.IGNORECASE | re.DOTALL):
        return "This voice session cannot transfer calls or send messages to a team. Please contact the business directly."
    checked = check_response_quality(result["text"])
    if generic:
        # Verified company facts are allowed in generic mode; clinical/credential gates remain.
        blocked = set(checked.violations) - {"22_invented_clinic_fact"}
        if not blocked:
            return result["text"]
    if not checked.approved:
        return "I don't have verified information about that. Please contact the business directly."
    return result["text"]

def build_worker(transport, registry: ModelRegistry, soul: dict, *, archive=None, sample_in: int = 16000, sample_out: int = 24000):
    """Assemble the installed Pipecat pipeline; network connections start only on run."""
    from pipecat.audio.vad.silero import SileroVADAnalyzer
    from pipecat.audio.vad.vad_analyzer import VADParams
    from pipecat.frames.frames import (
        ClientConnectedFrame,
        LLMContextFrame,
        LLMFullResponseStartFrame,
        LLMFullResponseEndFrame,
        LLMTextFrame,
        StartFrame,
    )
    from pipecat.pipeline.pipeline import Pipeline
    from pipecat.pipeline.worker import PipelineParams, PipelineWorker
    from pipecat.processors.aggregators.llm_context import LLMContext
    from pipecat.processors.aggregators.llm_response_universal import LLMContextAggregatorPair, LLMUserAggregatorParams
    from pipecat.processors.frame_processor import FrameProcessor, FrameDirection
    from pipecat.turns.user_turn_strategies import UserTurnStrategies
    from pipecat.turns.user_stop.speech_timeout_user_turn_stop_strategy import SpeechTimeoutUserTurnStopStrategy
    from pipecat.services.deepgram.stt import DeepgramSTTService
    from pipecat.services.deepgram.tts import DeepgramTTSService

    runtime_note = (
        "Runtime capabilities: no human transfer, message delivery, booking or scheduling tools are "
        "connected. Never offer or claim to perform those actions; provide verified contact instructions instead."
    )

    class ConfiguredModelProcessor(FrameProcessor):
        """Runs the selected model for every turn, including the opening line.

        The opening is produced by the model from the persona itself, so the first thing a caller
        hears uses the same voice, rules and tone as every later turn.
        """

        def __init__(self, greeting: str, notice: str = ""):
            super().__init__()
            self._greeting = greeting
            self._notice = notice
            self._opened = False

        async def _opening_reply(self, system_prompt: str) -> str:
            directive = (
                "The call has just connected and the caller has not spoken yet. Deliver your opening "
                "line now, in your own voice, in one or two short spoken sentences. Never use brackets "
                "or placeholders."
            )
            if self._notice:
                directive = f'Begin with exactly: "{self._notice}" Then ' + directive
            messages = [
                {"role": "system", "content": system_prompt + "\n" + directive},
                # Providers reject a system-only request, so the connection is framed as an event.
                {"role": "user", "content": "(the call has just connected and the caller has not spoken yet)"},
            ]
            try:
                return (await asyncio.to_thread(complete_selected, registry, messages))["text"].strip()
            except Exception as error:
                logging.getLogger(__name__).warning("Opening greeting model unavailable (%s)", type(error).__name__)
                return f"{self._notice} {self._greeting}".strip()

        async def process_frame(self, frame, direction):
            await super().process_frame(frame, direction)
            if (
                direction == FrameDirection.DOWNSTREAM
                and not self._opened
                and isinstance(frame, (StartFrame, ClientConnectedFrame))
            ):
                self._opened = True
                await self.push_frame(frame, direction)
                await asyncio.sleep(0.8)
                text = await self._opening_reply(build_system_prompt(soul, query="") + "\n" + runtime_note)
                await self.push_frame(LLMFullResponseStartFrame())
                await self.push_frame(LLMTextFrame(text))
                await self.push_frame(LLMFullResponseEndFrame())
                return
            if not isinstance(frame, LLMContextFrame) or direction != FrameDirection.DOWNSTREAM:
                await self.push_frame(frame, direction)
                return
            if frame.speculation:
                return
            messages = [{"role": message["role"], "content": message["content"]} for message in frame.context.get_messages()]
            recent_questions = " ".join(item["content"] for item in messages if item["role"] == "user")[-6000:]
            messages[0] = {"role": "system", "content": build_system_prompt(soul, query=recent_questions) + "\n" + runtime_note}
            await self.push_frame(LLMFullResponseStartFrame())
            try:
                text = await asyncio.to_thread(safe_reply, registry, messages, generic=soul.get("prompt_mode") == "single_prompt")
            except Exception as error:
                logging.getLogger(__name__).warning("Voice model request unavailable (%s)", type(error).__name__)
                text = str(soul.get("fallback_message") or "").strip() or (
                    "I cannot complete that request right now. Please try again later or contact the business directly."
                )
            await self.push_frame(LLMTextFrame(text))
            await self.push_frame(LLMFullResponseEndFrame())

    greeting = str(soul.get("greeting") or "").strip()
    notice = ""
    if archive:
        from backend.voice.recording import NOTICE
        notice = NOTICE
    settings = registry.settings
    context = LLMContext([{"role": "system", "content": build_system_prompt(soul, query="")}])
    user, assistant = LLMContextAggregatorPair(context, user_params=LLMUserAggregatorParams(
        vad_analyzer=SileroVADAnalyzer(params=VADParams(stop_secs=settings.voice_vad_stop_seconds)),
        user_turn_strategies=UserTurnStrategies(stop=[SpeechTimeoutUserTurnStopStrategy(user_speech_timeout=0.8)]),
    ))
    stt = DeepgramSTTService(api_key=settings.deepgram_api_key.get_secret_value(), sample_rate=sample_in,
        settings=DeepgramSTTService.Settings(model=settings.stt_model, language=settings.stt_language))
    tts = DeepgramTTSService(
        api_key=settings.deepgram_api_key.get_secret_value(),
        sample_rate=sample_out,
        settings=DeepgramTTSService.Settings(model=settings.tts_model, voice=settings.tts_model),
    )
    processors = [transport.input(), stt]
    audio_recorder = None
    if archive:
        from backend.voice.recording import transcript_tap
        from pipecat.processors.audio.audio_buffer_processor import AudioBufferProcessor
        processors.append(transcript_tap(archive, 'user'))
        audio_recorder = AudioBufferProcessor(sample_rate=16000, num_channels=2, buffer_size=16000*2*5, auto_start_recording=True)
        @audio_recorder.event_handler("on_audio_data")
        async def save_audio(_, audio, sample_rate, channels):
            await asyncio.to_thread(archive.append_audio, audio, sample_rate, channels)
    processors.extend([user, ConfiguredModelProcessor(greeting, notice), tts, transport.output()])
    if archive:
        processors.extend([transcript_tap(archive, 'assistant'), audio_recorder])
    processors.append(assistant)
    pipeline = Pipeline(processors)
    worker = PipelineWorker(pipeline, idle_timeout_secs=60, params=PipelineParams(audio_in_sample_rate=sample_in, audio_out_sample_rate=sample_out, enable_metrics=True))
    worker.session_audio_recorder = audio_recorder
    return worker, context


async def bot(runner_args):
    global ACTIVE_BOTS
    if ACTIVE_BOTS >= voice_settings().voice_max_sessions:
        raise RuntimeError("Voice session capacity reached")
    ACTIVE_BOTS += 1
    try:
        await _run_bot(runner_args)
    finally:
        ACTIVE_BOTS -= 1


async def _run_bot(runner_args):
    """One browser session with a bounded lifetime and the saved dashboard persona."""
    from pipecat.runner.utils import create_transport
    from pipecat.transports.base_transport import TransportParams
    from pipecat.workers.runner import WorkerRunner
    from backend.database import create_pool
    from backend.soul_store import get_soul

    settings = voice_settings()
    pool = create_pool(settings)
    try:
        pool.open()
        await asyncio.to_thread(pool.wait, timeout=settings.db_startup_timeout)
        soul = await asyncio.to_thread(get_soul, pool)
    finally:
        await asyncio.to_thread(pool.close)
    if not soul:
        raise RuntimeError("Start the dashboard backend once to initialize the agent persona")
    from pipecat.transports.livekit.transport import LiveKitParams
    from pipecat.runner.types import LiveKitRunnerArguments
    is_livekit = isinstance(runner_args, LiveKitRunnerArguments)
    transport = await create_transport(runner_args, {
        "webrtc": lambda: TransportParams(
            audio_in_enabled=True,
            audio_out_enabled=True,
            audio_in_sample_rate=16000,
            audio_out_sample_rate=24000,
        ),
        "livekit": lambda: LiveKitParams(audio_in_enabled=True, audio_out_enabled=True),
    })
    from backend.voice.recording import VoiceArchive
    archive = VoiceArchive(Path(settings.call_session_root), transport="livekit" if is_livekit else "webrtc") if settings.voice_recording_enabled else None
    try:
        worker, _ = build_worker(transport, ModelRegistry(settings, Path(os.environ.get("VOICE_ENV_FILE", ".env"))), soul, archive=archive)
    except BaseException:
        if archive:
            archive.close('startup_failed')
        raise
    runner = WorkerRunner(handle_sigint=runner_args.handle_sigint)
    await runner.add_workers(worker)

    @transport.event_handler("on_client_disconnected")
    async def disconnected(*_):
        await runner.cancel()

    async def duration_guard():
        await asyncio.sleep(min(max(int(soul.get("max_duration_seconds") or 600), 30), 3600))
        await runner.cancel()

    timer = asyncio.create_task(duration_guard())
    try:
        await runner.run()
    finally:
        timer.cancel()
        try:
            await timer
        except asyncio.CancelledError:
            pass
        if archive:
            try:
                await worker.session_audio_recorder.stop_recording()
            finally:
                await asyncio.to_thread(archive.close)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Local Pipecat browser voice worker (loopback only)")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--port", type=int, default=7860)
    args = parser.parse_args(argv)
    try:
        settings = voice_settings()
        problems = configuration_problems(settings)
    except Exception as error:
        print(f"Voice configuration unavailable ({type(error).__name__}); check local settings.")
        return 2
    if problems and args.check:
        print("UNVERIFIED: missing " + ", ".join(problems))
        return 2
    if args.check:
        print("Voice configuration present; service health and audio conversation are UNVERIFIED.")
        return 0
    try:
        configure_voice_logging()
        # The vendor runner calls load_dotenv(override=True) on import. Settings already
        # reads VOICE_ENV_FILE explicitly; do not let the runner load another credential set.
        os.environ["PYTHON_DOTENV_DISABLED"] = "1"
        from pipecat.runner.run import main as run, app
        from starlette.middleware.trustedhost import TrustedHostMiddleware
        from starlette.responses import JSONResponse, Response
        # Development UI is local-only. Do not allow another website to drive billed calls.
        app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])
        @app.middleware("http")
        async def same_origin(request, call_next):
            origin = request.headers.get("origin")
            allowed = local_voice_allowed_origins(args.port, voice_settings().cors_origins)
            if voice_origin_blocked(origin, allowed):
                return JSONResponse(status_code=403, content={"detail": "Use the local voice client"})
            cors = voice_cors_headers(origin, allowed)
            if request.method == "OPTIONS":
                if origin:
                    cors = {
                        "Access-Control-Allow-Origin": origin.rstrip("/"),
                        "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
                        "Access-Control-Allow-Headers": "content-type",
                    }
                return Response(status_code=204, headers=cors)
            if request.method == "POST" and request.url.path in ("/start", "/api/offer"):
                current = voice_settings()
                missing = configuration_problems(current)
                if missing:
                    return JSONResponse(status_code=409, content={"detail": "Configure AI model and speech settings first", "missing": missing}, headers=cors)
                if ACTIVE_BOTS >= current.voice_max_sessions:
                    return JSONResponse(status_code=429, content={"detail": "Voice session capacity reached"}, headers=cors)
            response = await call_next(request)
            for key, value in cors.items():
                response.headers[key] = value
            return response
        sys.argv = [
            sys.argv[0],
            "--host",
            "127.0.0.1",
            "--port",
            str(args.port),
            "--allowed-origins",
            "http://127.0.0.1:3000",
            "http://localhost:3000",
            "http://127.0.0.1:5173",
            "http://localhost:5173",
            f"http://127.0.0.1:{args.port}",
            f"http://localhost:{args.port}",
        ]
        run()
        return 0
    except ImportError:
        print("Install backend/requirements-voice.txt in the project venv before starting voice.")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
