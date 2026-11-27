"""Voice conversation helpers.

Prompt assembly lives in `backend.soul_store` so the dashboard-managed soul is the
single source of truth. Live STT/TTS still require configured provider keys.
"""

from backend.soul_store import build_system_prompt  # noqa: F401  (re-exported)

__all__ = ["build_system_prompt", "llm_configured"]


def llm_configured(settings) -> bool:
    provider = getattr(settings, "llm_provider", "openai")
    keys = {
        "openai": "openai_api_key",
        "anthropic": "anthropic_api_key",
        "groq": "groq_api_key",
    }
    attr = keys.get(provider, "openai_api_key")
    secret = getattr(settings, attr, None)
    value = secret.get_secret_value() if hasattr(secret, "get_secret_value") else (secret or "")
    model = getattr(settings, "llm_model", "") or ""
    return bool(value and model)
