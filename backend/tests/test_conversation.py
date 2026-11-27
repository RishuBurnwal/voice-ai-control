from backend.voice.conversation import build_system_prompt, llm_configured
from pydantic import SecretStr

from backend.config import Settings


def test_prompt_is_data_driven():
    prompt = build_system_prompt(
        {
            "name": "Maya",
            "company_name": "Clinic",
            "role": "receptionist",
            "language": "en-US",
            "personality": "warm",
            "system_prompt": "Do not invent slots.",
            "instructions": "Ask for a callback number.",
            "objectives": "Record appointment intent.",
            "fallback_message": "Please repeat that.",
        }
    )
    assert "Maya" in prompt
    assert "Do not invent slots." in prompt
    assert "Please repeat that." in prompt


def test_llm_configured_requires_key_and_model():
    settings = Settings(
        _env_file=None,
        database_url=SecretStr("postgresql://test:test@localhost/test"),
        llm_provider="openai",
        llm_model="",
        openai_api_key=SecretStr(""),
    )
    assert llm_configured(settings) is False
    settings = Settings(
        _env_file=None,
        database_url=SecretStr("postgresql://test:test@localhost/test"),
        llm_provider="openai",
        llm_model="gpt-4o-mini",
        openai_api_key=SecretStr("sk-test"),
    )
    assert llm_configured(settings) is True
