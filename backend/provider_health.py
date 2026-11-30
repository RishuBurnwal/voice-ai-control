"""Bounded, authenticated service probes; presence alone is never reported as health."""
from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import datetime, timezone
from io import BytesIO
import threading
import time
import wave

import requests


def unavailable(status: str, **details) -> dict:
    return {"status": status, **details}


def probe_speech(settings) -> dict:
    """Synthesize a synthetic phrase, validate WAV, and transcribe it through Deepgram."""
    key = settings.deepgram_api_key.get_secret_value()
    if not key:
        return {name: unavailable("missing_configuration") for name in ("stt", "tts")}
    headers = {"Authorization": f"Token {key}"}
    result = {"tts": unavailable("unverified"), "stt": unavailable("unverified")}
    try:
        response = requests.post(
            "https://api.deepgram.com/v1/speak", headers=headers,
            params={"model": settings.tts_model, "encoding": "linear16", "sample_rate": 24000, "container": "wav"},
            json={"text": "Health check."}, timeout=(3, 10), allow_redirects=False,
        )
        if response.status_code != 200:
            return {"tts": unavailable("unavailable", http_status=response.status_code), "stt": unavailable("skipped_dependency")}
        with wave.open(BytesIO(response.content), "rb") as audio:
            if audio.getframerate() != 24000 or audio.getnframes() <= 0:
                raise ValueError("Invalid synthetic speech audio")
        result["tts"] = {"status": "healthy", "probe": "synthetic_audio"}
        response = requests.post(
            "https://api.deepgram.com/v1/listen", headers={**headers, "Content-Type": "audio/wav"},
            params={"model": settings.stt_model, "language": "en"}, data=response.content,
            timeout=(3, 10), allow_redirects=False,
        )
        if response.status_code != 200:
            result["stt"] = unavailable("unavailable", http_status=response.status_code)
        else:
            transcript = response.json()["results"]["channels"][0]["alternatives"][0]["transcript"].lower()
            result["stt"] = {"status": "healthy" if "health" in transcript and "check" in transcript else "unexpected_transcript", "probe": "synthetic_audio"}
    except Exception as error:
        # Provider exceptions can contain request URLs or keys. Only return the class.
        for name in result:
            if result[name]["status"] == "unverified":
                result[name] = unavailable("unavailable", error_type=type(error).__name__)
    return result


def probe_llm(settings) -> dict:
    """Exercise the selected model with a synthetic prompt and no automatic retries."""
    if settings.llm_primary_profile:
        from pathlib import Path
        from backend.llm_profiles import ModelRegistry, complete
        try:
            profile = ModelRegistry(settings, Path(".env")).get(settings.llm_primary_profile)
            complete(profile, [{"role": "user", "content": "Reply briefly: OK."}], timeout=10)
            return {"status": "healthy", "profile_id": profile.id, "protocol": profile.protocol, "probe": "synthetic_inference"}
        except Exception as error:
            return unavailable("unavailable", error_type=type(error).__name__)
    keys = {"openai": "openai_api_key", "groq": "groq_api_key", "compatible": "llm_api_key"}
    provider = settings.llm_provider.lower()
    attribute = keys.get(provider)
    if attribute is None:
        return unavailable("unsupported_probe", provider=provider)
    key = getattr(settings, attribute).get_secret_value()
    if not key or not settings.llm_model:
        return unavailable("missing_configuration", provider=provider)
    base_url = settings.llm_base_url if provider == "compatible" else ("https://api.groq.com/openai/v1" if provider == "groq" else None)
    if provider == "compatible" and not base_url:
        return unavailable("missing_configuration", provider=provider)
    try:
        from openai import OpenAI
        with OpenAI(api_key=key, base_url=base_url, timeout=10, max_retries=0) as client:
            response = client.chat.completions.create(model=settings.llm_model, messages=[{"role": "user", "content": "Reply only OK."}], max_completion_tokens=16)
        return {"status": "healthy" if response.choices and response.choices[0].message.content else "empty_response", "provider": provider, "probe": "synthetic_inference"}
    except Exception as error:
        return unavailable("unavailable", provider=provider, error_type=type(error).__name__)


def probe_livekit(settings) -> dict:
    """List rooms through the official SDK; never create a room or place a call."""
    if not all((settings.livekit_url, settings.livekit_api_key.get_secret_value(), settings.livekit_api_secret.get_secret_value())):
        return unavailable("missing_configuration")
    async def probe():
        from livekit import api
        client = api.LiveKitAPI(url=settings.livekit_url, api_key=settings.livekit_api_key.get_secret_value(), api_secret=settings.livekit_api_secret.get_secret_value())
        try:
            await asyncio.wait_for(client.room.list_rooms(api.ListRoomsRequest()), timeout=10)
        finally:
            await client.aclose()
    try:
        asyncio.run(probe())
        return {"status": "healthy", "probe": "list_rooms"}
    except Exception as error:
        return unavailable("unavailable", error_type=type(error).__name__)


class ProviderHealth:
    """Per-app probe cache; concurrent requests share one bounded set of service checks."""

    def __init__(self, settings, ttl_seconds: int = 60):
        self.settings = settings
        self.ttl = ttl_seconds
        self._lock = threading.Lock()
        self._expires = 0.0
        self._report = None

    def report(self) -> dict:
        with self._lock:
            if self._report is None or time.monotonic() >= self._expires:
                with ThreadPoolExecutor(max_workers=3) as executor:
                    speech = executor.submit(probe_speech, self.settings)
                    llm = executor.submit(probe_llm, self.settings)
                    livekit = executor.submit(probe_livekit, self.settings)
                    checks = {**speech.result(), "llm": llm.result(), "livekit": livekit.result()}
                self._report = {"checks": checks, "checked_at": datetime.now(timezone.utc).isoformat(), "cache_seconds": self.ttl, "live_call_verified": False, "scope": "provider_services_only", "voice_pipeline_verified": False}
                self._expires = time.monotonic() + self.ttl
            return deepcopy(self._report)
