"""Voice safety and optional installed-media assembly, without paid network calls."""
import asyncio
from pathlib import Path

import pytest

from backend.config import Settings
from backend.llm_profiles import ModelRegistry
from backend.safety import EMERGENCY_SCRIPT, check_response_quality
from backend.voice import local


def test_missing_voice_configuration_is_explicit():
    settings = Settings(_env_file=None)
    assert local.configuration_problems(settings) == [
        "DEEPGRAM_API_KEY", "LLM_PRIMARY_PROFILE (select a model in dashboard Settings)"
    ]


@pytest.mark.parametrize("message,expected", [
    ("I have severe chest pain", EMERGENCY_SCRIPT),
    ("Please connect me to a human", "This local voice session cannot connect a human. Please contact the business directly."),
])
def test_safety_routes_do_not_call_model(monkeypatch, message, expected):
    def unexpected(*_):
        pytest.fail("Safety routing must happen before inference")
    monkeypatch.setattr(local, "complete_selected", unexpected)
    assert local.safe_reply(None, [{"role": "user", "content": message}]) == expected


def test_model_reply_passes_existing_quality_gate(monkeypatch):
    candidate = "You should take 500mg of amoxicillin twice daily."
    assert not check_response_quality(candidate).approved
    monkeypatch.setattr(local, "complete_selected", lambda *_: {"text": candidate})
    reply = local.safe_reply(None, [{"role": "user", "content": "What are your office hours?"}])
    assert reply == "I don't have verified information about that. Please contact the business directly."


def test_generic_company_question_is_not_rejected_by_clinical_intent_catalog(monkeypatch):
    monkeypatch.setattr(local,"complete_selected",lambda *_: {"text":"The fan warranty is 24 months. Your support code is BLUEBIRD."})
    reply=local.safe_reply(None,[{"role":"user","content":"What is the warranty period for an Aero fan and the test support code?"}],generic=True)
    assert "24 months" in reply and "BLUEBIRD" in reply
    assert local.safe_reply(None,[{"role":"user","content":"I have severe chest pain"}],generic=True) == EMERGENCY_SCRIPT


@pytest.mark.parametrize("question", [
    "What is your name, and which company do you represent?",
    "Who are you?",
    "Which company do you represent?",
])
def test_structured_persona_can_answer_its_identity(monkeypatch, question):
    candidate = "I'm Avatar, the virtual receptionist for Mythica Cloud Services."
    monkeypatch.setattr(local, "complete_selected", lambda *_: {"text": candidate})
    assert local.safe_reply(None, [{"role": "user", "content": question}]) == candidate


@pytest.mark.parametrize("question", [
    "Who are you? I have a mild cough.",
    "What is your name, and can I talk to a person please?",
])
def test_identity_exception_preserves_human_escalation(monkeypatch, question):
    def unexpected(*_):
        pytest.fail("Escalation must not invoke the model")
    monkeypatch.setattr(local, "complete_selected", unexpected)
    assert "cannot connect a human" in local.safe_reply(None, [{"role": "user", "content": question}])


def test_unclassified_speech_uses_persona_not_human_handoff(monkeypatch):
    monkeypatch.setattr(local, "complete_selected", lambda *_: {"text": "We provide cloud hosting for small teams."})
    reply = local.safe_reply(None, [{"role": "user", "content": "What services do you offer?"}])
    assert "cannot connect a human" not in reply
    assert "cloud hosting" in reply


@pytest.mark.parametrize("candidate", ["I can transfer your call to a team member.", "Give me your name so I can pass that along to the appropriate team.", "I can help connect you with the right office."])
def test_local_model_cannot_offer_unavailable_human_transfer(monkeypatch, candidate):
    monkeypatch.setattr(local,"complete_selected",lambda *_: {"text":candidate})
    reply=local.safe_reply(None,[{"role":"user","content":"What can you do?"}],generic=True)
    assert 'cannot transfer' in reply and 'I can transfer' not in reply


def test_contact_office_request_never_invokes_unavailable_routing_model(monkeypatch):
    def unexpected(*_):pytest.fail('Unsupported routing request must not reach model')
    monkeypatch.setattr(local,'complete_selected',unexpected)
    assert 'cannot transfer' in local.safe_reply(None,[{'role':'user','content':'Can you help me contact the office?'}])


def test_installed_pipecat_worker_assembly():
    pytest.importorskip("pipecat")
    from pipecat.processors.frame_processor import FrameProcessor
    class Transport:
        def input(self):
            return FrameProcessor()
        def output(self):
            return FrameProcessor()
    async def assemble():
        registry = ModelRegistry(Settings(_env_file=None, deepgram_api_key="synthetic"), Path("unused.env"))
        worker, context = local.build_worker(Transport(), registry, {})
        assert type(worker).__name__ == "PipelineWorker"
        assert context.get_messages()[0]["role"] == "system"
    asyncio.run(assemble())


def test_voice_logging_stays_private_after_vendor_resets_sinks():
    loguru = pytest.importorskip("loguru")
    from io import StringIO
    stream = StringIO()
    logger = loguru.logger
    local.configure_voice_logging()
    logger.remove()
    sink = logger.add(stream, format="{message} {extra}")
    try:
        try:
            raise ValueError("synthetic-private-transcript")
        except ValueError:
            logger.bind(key="synthetic-private-key").exception("synthetic-private-reply")
        output = stream.getvalue()
        assert "Voice runtime event" in output
        assert "synthetic-private" not in output
    finally:
        logger.remove(sink)
        logger.configure(patcher=lambda _: None)


def test_dashboard_origin_can_embed_voice_client():
    allowed = local.local_voice_allowed_origins(7860, [])
    assert not local.voice_origin_blocked("http://127.0.0.1:3000", allowed)
    assert not local.voice_origin_blocked("http://localhost:3000", allowed)
    assert not local.voice_origin_blocked(None, allowed)
    assert local.voice_origin_blocked("https://evil.example", allowed)
    headers = local.voice_cors_headers("http://127.0.0.1:3000", allowed)
    assert headers["Access-Control-Allow-Origin"] == "http://127.0.0.1:3000"
    assert local.voice_cors_headers("https://evil.example", allowed) == {}


def test_model_cannot_offer_a_call_transfer(monkeypatch):
    monkeypatch.setattr(
        local,
        "complete_selected",
        lambda *_: {"text": "I can transfer your call or take a message for them."},
    )
    reply = local.safe_reply(None, [{"role": "user", "content": "Hello."}])
    assert "cannot transfer" in reply.lower()
