"""Provider outage/auth/cache tests use synthetic responses, never real account keys."""
from io import BytesIO
import wave
from unittest.mock import Mock

from backend.config import Settings
from backend.provider_health import ProviderHealth, probe_speech, probe_llm, probe_livekit


def settings(**values):
    return Settings(_env_file=None, **values)


def test_missing_credentials_do_not_trigger_network(monkeypatch):
    post = Mock(side_effect=AssertionError("network must not run"))
    monkeypatch.setattr("backend.provider_health.requests.post", post)
    configured = settings(deepgram_api_key="", openai_api_key="", llm_model="", livekit_url="")
    assert probe_speech(configured)["stt"]["status"] == "missing_configuration"
    assert probe_llm(configured)["status"] == "missing_configuration"
    assert probe_livekit(configured)["status"] == "missing_configuration"
    post.assert_not_called()


def test_speech_probe_checks_wav_and_transcription(monkeypatch):
    output = BytesIO()
    with wave.open(output, "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(24000)
        audio.writeframes(b"\0\0" * 2400)
    tts = Mock(status_code=200, content=output.getvalue())
    stt = Mock(status_code=200)
    stt.json.return_value = {"results": {"channels": [{"alternatives": [{"transcript": "Health check."}]}]}}
    post = Mock(side_effect=[tts, stt])
    monkeypatch.setattr("backend.provider_health.requests.post", post)
    assert all(check["status"] == "healthy" for check in probe_speech(settings(deepgram_api_key="synthetic-key")).values())
    assert post.call_args_list[1].kwargs["data"] == output.getvalue()
    assert all(call.kwargs["allow_redirects"] is False for call in post.call_args_list)


def test_provider_error_values_never_escape(monkeypatch):
    monkeypatch.setattr("backend.provider_health.requests.post", Mock(side_effect=RuntimeError("private-key-value")))
    result = probe_speech(settings(deepgram_api_key="synthetic-key"))
    assert result["tts"]["status"] == "unavailable"
    assert "private-key-value" not in str(result)


def test_probe_auth_error_is_not_healthy(monkeypatch):
    monkeypatch.setattr("backend.provider_health.requests.post", Mock(return_value=Mock(status_code=401)))
    report = probe_speech(settings(deepgram_api_key="synthetic-key"))
    assert report["tts"] == {"status": "unavailable", "http_status": 401}
    assert report["stt"]["status"] == "skipped_dependency"


def test_cache_does_not_repeat_external_calls_or_share_mutable_report(monkeypatch):
    speech = Mock(return_value={"stt": {"status": "healthy"}, "tts": {"status": "healthy"}})
    monkeypatch.setattr("backend.provider_health.probe_speech", speech)
    monkeypatch.setattr("backend.provider_health.probe_llm", lambda _: {"status": "missing_configuration"})
    monkeypatch.setattr("backend.provider_health.probe_livekit", lambda _: {"status": "missing_configuration"})
    health = ProviderHealth(settings())
    report = health.report()
    report["checks"]["stt"]["status"] = "changed"
    assert health.report()["checks"]["stt"]["status"] == "healthy"
    assert speech.call_count == 1
