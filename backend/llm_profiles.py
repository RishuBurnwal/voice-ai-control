"""Private model profiles and explicit text-LLM protocol adapters."""
from __future__ import annotations

import json
import asyncio
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, SecretStr, ValidationError, field_validator, model_validator
import requests

from backend.business_api import require_admin

from backend.provider_settings import ENV_LOCK, update_env

Protocol = Literal["openai_chat_completions", "anthropic_messages", "openai_responses"]
PRESETS = [
    {"provider": "openai", "name": "ChatGPT (OpenAI)", "base_url": "https://api.openai.com/v1", "protocol": "openai_responses"},
    {"provider": "groq", "name": "Groq", "base_url": "https://api.groq.com/openai/v1", "protocol": "openai_chat_completions"},
    {"provider": "anthropic", "name": "Claude (Anthropic)", "base_url": "https://api.anthropic.com/v1", "protocol": "anthropic_messages"},
    {"provider": "perplexity", "name": "Perplexity", "base_url": "https://api.perplexity.ai", "protocol": "openai_chat_completions"},
    {"provider": "google", "name": "Gemini", "base_url": "https://generativelanguage.googleapis.com/v1beta/openai", "protocol": "openai_chat_completions"},
    {"provider": "nvidia", "name": "NVIDIA", "base_url": "https://integrate.api.nvidia.com/v1", "protocol": "openai_chat_completions"},
    {"provider": "custom", "name": "Other", "base_url": "", "protocol": "openai_chat_completions"},
]


class ModelProfile(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True, str_strip_whitespace=True)
    id: str = Field(default_factory=lambda: uuid4().hex, pattern=r"^[a-f0-9]{32}$")
    name: str = Field(min_length=1, max_length=80)
    provider: Literal["openai", "anthropic", "google", "nvidia", "groq", "perplexity", "custom"] = "custom"
    protocol: Protocol
    base_url: str = Field(min_length=1, max_length=2048)
    model_id: str = Field(min_length=1, max_length=200)
    api_key: SecretStr = SecretStr("")
    context_window: int = Field(default=128000, ge=256, le=10000000, strict=True)
    max_output_tokens: int = Field(default=1024, ge=1, le=1000000, strict=True)
    thinking_effort: str = Field(default="default", pattern=r"^[a-z0-9_-]{1,32}$")
    output_token_parameter: Literal["auto", "max_tokens", "max_completion_tokens"] = "auto"

    @field_validator("base_url")
    @classmethod
    def valid_base(cls, value):
        parsed = urlsplit(value)
        if (parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment
                or (parsed.scheme == "http" and parsed.hostname not in ("localhost", "127.0.0.1", "::1"))):
            raise ValueError("Use an HTTPS base URL, or HTTP on localhost, without credentials/query/fragment")
        return value.rstrip("/")

    @field_validator("api_key")
    @classmethod
    def valid_key(cls, value):
        if len(value.get_secret_value()) > 16384 or any(c in value.get_secret_value() for c in ("\r", "\n", "\0")):
            raise ValueError("Invalid API key")
        return value

    @model_validator(mode="after")
    def valid_budget(self):
        if self.max_output_tokens >= self.context_window:
            raise ValueError("Maximum output must be smaller than the context window")
        return self

    def public(self) -> dict:
        return {**self.model_dump(exclude={"api_key"}), "key_present": bool(self.api_key.get_secret_value())}


class ModelRegistry:
    """Reuse the application's atomic private .env storage; never return secret material."""
    def __init__(self, settings, env_file: Path):
        self.settings, self.env_file = settings, env_file

    def profiles(self) -> list[ModelProfile]:
        try:
            raw = json.loads(self.settings.llm_profiles_json.get_secret_value())
            if not isinstance(raw, list) or len(raw) > 50:
                raise ValueError("Invalid profile store")
            return [ModelProfile.model_validate(item) for item in raw]
        except (ValueError, ValidationError):
            raise HTTPException(503, "Model profile storage is invalid; existing configuration was retained") from None

    def get(self, profile_id: str) -> ModelProfile:
        profile = next((item for item in self.profiles() if item.id == profile_id), None)
        if profile is None:
            raise HTTPException(404, "Model profile not found")
        return profile

    def listing(self) -> dict:
        return {"items": [profile.public() for profile in self.profiles()], "primary_id": self.settings.llm_primary_profile, "fallback_id": self.settings.llm_fallback_profile, "presets": PRESETS}

    def _write(self, profiles: list[ModelProfile]):
        data = [{**profile.model_dump(exclude={"api_key"}), "api_key": profile.api_key.get_secret_value()} for profile in profiles]
        value = json.dumps(data, ensure_ascii=False)
        try:
            update_env(self.env_file, {"LLM_PROFILES_JSON": value})
        except (OSError, ValueError):
            raise HTTPException(503, "Could not save model settings; existing configuration was retained") from None
        self.settings.llm_profiles_json = SecretStr(value)

    def save(self, payload: dict, profile_id: str | None = None) -> dict:
        with ENV_LOCK:
            profiles = self.profiles()
            previous = self.get(profile_id) if profile_id else None
            # IDs are assigned by the server, and blank edit keys mean keep the stored key.
            payload = {**payload, "id": previous.id if previous else uuid4().hex}
            if previous and not payload.get("api_key"):
                if previous.api_key.get_secret_value() and payload.get("base_url", "").rstrip("/") != previous.base_url:
                    raise HTTPException(400, "Re-enter the API key when changing its base URL")
                payload["api_key"] = previous.api_key
            try:
                profile = ModelProfile.model_validate(payload)
            except ValidationError as error:
                fields = sorted({str(item["loc"][0]) if item["loc"] else "profile" for item in error.errors(include_input=False)})
                raise HTTPException(400, "Invalid model settings: " + ", ".join(fields)) from None
            if not previous and len(profiles) >= 50:
                raise HTTPException(409, "At most 50 model profiles may be saved")
            self._write([item for item in profiles if item.id != profile.id] + [profile])
            return profile.public()

    def select(self, primary_id: str, fallback_id: str = "") -> dict:
        with ENV_LOCK:
            self.get(primary_id)
            if fallback_id:
                self.get(fallback_id)
                if primary_id == fallback_id:
                    raise HTTPException(400, "Primary and fallback must be different profiles")
            try:
                update_env(self.env_file, {"LLM_PRIMARY_PROFILE": primary_id, "LLM_FALLBACK_PROFILE": fallback_id})
            except (OSError, ValueError):
                raise HTTPException(503, "Could not save model selection") from None
            self.settings.llm_primary_profile, self.settings.llm_fallback_profile = primary_id, fallback_id
            return self.listing()

    def delete(self, profile_id: str):
        with ENV_LOCK:
            self.get(profile_id)
            if profile_id in (self.settings.llm_primary_profile, self.settings.llm_fallback_profile):
                raise HTTPException(409, "Select another primary/fallback before removing this profile")
            self._write([item for item in self.profiles() if item.id != profile_id])
        return self.listing()


class ModelRequestError(RuntimeError):
    """An authored error safe to return; provider bodies and request keys are excluded."""


MODEL_LIST_TIMEOUT_SECONDS = 15

# Providers that publish models but do not expose a listing endpoint.
SUGGESTED_MODELS = {
    "api.perplexity.ai": [
        "sonar",
        "sonar-pro",
        "sonar-reasoning",
        "sonar-reasoning-pro",
        "sonar-deep-research",
    ],
}


def list_models(base_url: str, api_key: str, protocol: str = "openai_chat_completions") -> list[str]:
    """Ask the provider which models this key can use, so the dashboard can offer a real list."""
    parsed = urlsplit(base_url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ModelRequestError("Model API base URL must be an http(s) address")
    headers = {"Accept": "application/json"}
    if protocol == "anthropic_messages":
        headers.update({"anthropic-version": "2023-06-01", "x-api-key": api_key})
    elif api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    try:
        response = requests.get(
            base_url.rstrip("/") + "/models",
            headers=headers,
            timeout=(3, MODEL_LIST_TIMEOUT_SECONDS),
            allow_redirects=False,
        )
    except requests.RequestException as error:
        raise ModelRequestError(f"Could not reach the provider ({type(error).__name__})") from None
    if response.status_code != 200:
        raise ModelRequestError(
            f"Provider returned HTTP {response.status_code} while listing models; check the key and base URL"
        )
    try:
        payload = response.json()
    except ValueError:
        raise ModelRequestError("Provider did not return a JSON model list") from None
    items = payload.get("data") if isinstance(payload, dict) else payload
    if items is None and isinstance(payload, dict):
        items = payload.get("models")
    ids: list[str] = []
    for item in items or []:
        value = item.get("id") or item.get("name") if isinstance(item, dict) else item
        if not isinstance(value, str) or not value.strip():
            continue
        # Gemini lists "models/gemini-2.5-flash" but its API takes the bare id.
        ids.append(value.strip().removeprefix("models/"))
    if not ids:
        raise ModelRequestError("Provider returned no models for this key")
    return sorted(set(ids))


def complete(profile: ModelProfile, messages: list[dict], *, timeout: int = 30) -> str:
    """Run text inference using the selected wire protocol and declared output budget."""
    if not messages or len(messages) > 100 or any(not isinstance(item, dict) or set(item) != {"role", "content"} or item["role"] not in ("system", "user", "assistant") or not isinstance(item["content"], str) for item in messages):
        raise ModelRequestError("Provide text messages with system, user or assistant roles")
    # Conservative UTF-8 byte bound; this is not a claim about a provider's tokenizer.
    if sum(len(item["content"].encode()) + 32 for item in messages) + profile.max_output_tokens > profile.context_window:
        raise ModelRequestError("Input and maximum output exceed the declared context budget")
    key = profile.api_key.get_secret_value()
    if not key and profile.provider != "custom":
        raise ModelRequestError("Add an API key to this profile")
    headers = {"Content-Type": "application/json"}
    body = {"model": profile.model_id}
    effort = profile.thinking_effort
    if profile.protocol == "anthropic_messages":
        headers.update({"anthropic-version": "2023-06-01", "x-api-key": key})
        body.update(messages=[item for item in messages if item["role"] != "system"], max_tokens=profile.max_output_tokens)
        system = "\n".join(item["content"] for item in messages if item["role"] == "system")
        if system:
            body["system"] = system
        if effort != "default":
            body["thinking"] = {"type": "disabled" if effort in ("none", "off") else "adaptive"}
            if effort not in ("none", "off"):
                body["output_config"] = {"effort": effort}
        endpoint = "/messages"
    else:
        if key:
            headers["Authorization"] = f"Bearer {key}"
        if profile.protocol == "openai_responses":
            endpoint = "/responses"
            body.update(input=messages, max_output_tokens=profile.max_output_tokens, store=False)
            if effort != "default":
                body["reasoning"] = {"effort": effort}
        else:
            endpoint = "/chat/completions"
            token_parameter = profile.output_token_parameter
            if token_parameter == "auto":
                token_parameter = "max_completion_tokens" if profile.provider == "openai" else "max_tokens"
            body.update(messages=messages, **{token_parameter: profile.max_output_tokens})
            if effort != "default":
                body["reasoning_effort"] = effort
    try:
        response = requests.post(profile.base_url + endpoint, headers=headers, json=body, timeout=(3, timeout), allow_redirects=False)
        if response.status_code != 200:
            raise ModelRequestError(f"Provider returned HTTP {response.status_code}; check the key, model, protocol and thinking settings")
        data = response.json()
        if profile.protocol == "anthropic_messages":
            text = "".join(item.get("text", "") for item in data["content"] if item.get("type") == "text")
        elif profile.protocol == "openai_responses":
            text = "".join(part.get("text", "") for item in data.get("output", []) if item.get("type") == "message" for part in item.get("content", []) if part.get("type") == "output_text")
        else:
            text = data["choices"][0]["message"]["content"]
        if not isinstance(text, str) or not text.strip():
            raise ModelRequestError("Provider returned no text; check model support and output/thinking budget")
        return text.replace(key, "[REDACTED]") if key else text
    except ModelRequestError:
        raise
    except Exception as error:
        raise ModelRequestError(f"Model request failed ({type(error).__name__}); provider details were not exposed") from None


def complete_selected(registry: ModelRegistry, messages: list[dict]) -> dict:
    """Snapshot the chosen profiles, then try primary and optional fallback once each."""
    with ENV_LOCK:
        ids = [value for value in (registry.settings.llm_primary_profile, registry.settings.llm_fallback_profile) if value]
        if not ids:
            raise ModelRequestError("Select a primary model in Settings")
        profiles = [registry.get(profile_id) for profile_id in ids]
    last_error = None
    for index, profile in enumerate(profiles):
        try:
            return {"text": complete(profile, messages), "profile_id": profile.id, "fallback_used": index > 0}
        except ModelRequestError as error:
            last_error = error
    raise last_error


async def body_object(request: Request) -> dict:
    data = bytearray()
    async for chunk in request.stream():
        data.extend(chunk)
        if len(data) > 65536:
            raise HTTPException(413, "Model settings request is too large")
    try:
        value = json.loads(data)
        if not isinstance(value, dict):
            raise ValueError()
        return value
    except (ValueError, UnicodeError):
        raise HTTPException(400, "JSON object required") from None


def create_model_router(settings, env_file: Path) -> APIRouter:
    router = APIRouter(prefix="/api/llm", tags=["Model profiles"])
    registry = ModelRegistry(settings, env_file)

    @router.get("/profiles")
    def listing(request: Request):
        require_admin(request, settings)
        return registry.listing()

    @router.post("/profiles")
    async def create(request: Request):
        require_admin(request, settings)
        return registry.save(await body_object(request))

    @router.put("/profiles/{profile_id}")
    async def update(profile_id: str, request: Request):
        require_admin(request, settings)
        return registry.save(await body_object(request), profile_id)

    @router.delete("/profiles/{profile_id}")
    def remove(profile_id: str, request: Request):
        require_admin(request, settings)
        return registry.delete(profile_id)

    @router.put("/selection")
    async def select(request: Request):
        require_admin(request, settings)
        payload = await body_object(request)
        if set(payload) - {"primary_id", "fallback_id"} or not isinstance(payload.get("primary_id"), str) or not isinstance(payload.get("fallback_id", ""), str):
            raise HTTPException(400, "Provide primary_id and optional fallback_id")
        return registry.select(payload["primary_id"], payload.get("fallback_id", ""))

    @router.post("/profiles/{profile_id}/test")
    def test(profile_id: str, request: Request):
        require_admin(request, settings)
        try:
            text = complete(registry.get(profile_id), [{"role": "user", "content": "Reply briefly: connection verified."}], timeout=10)
            return {"ok": True, "profile_id": profile_id, "reply": text[:1000]}
        except ModelRequestError as error:
            raise HTTPException(502, str(error)) from None

    @router.post("/models")
    async def models(request: Request):
        """List the provider's live models so a real model can be picked before saving."""
        require_admin(request, settings)
        payload = await body_object(request)
        if set(payload) - {"provider", "base_url", "api_key", "protocol", "profile_id"}:
            raise HTTPException(400, "Provide base_url plus api_key or profile_id")
        base_url = payload.get("base_url")
        if not isinstance(base_url, str) or not base_url.strip():
            raise HTTPException(400, "Provide the model API base URL")
        api_key = payload.get("api_key") if isinstance(payload.get("api_key"), str) else ""
        if not api_key and payload.get("profile_id"):
            # Reuse the stored key so an operator never has to paste it twice.
            try:
                api_key = registry.get(str(payload["profile_id"])).api_key.get_secret_value()
            except Exception:  # noqa: BLE001 - a missing profile just means "no key"
                api_key = ""
        protocol = str(payload.get("protocol") or "openai_chat_completions")
        try:
            # Blocking HTTP must leave the event loop, or a slow provider stalls every other request.
            listed = await asyncio.to_thread(list_models, base_url.strip(), api_key, protocol)
            return {"models": listed, "source": "live"}
        except ModelRequestError as error:
            # Perplexity answers 404 for /models, so fall back to its published model names.
            suggested = SUGGESTED_MODELS.get(urlsplit(base_url.strip()).netloc.lower())
            if suggested:
                return {"models": suggested, "source": "suggested", "note": str(error)}
            raise HTTPException(502, str(error)) from None

    @router.post("/complete")
    async def inference(request: Request):
        require_admin(request, settings)
        payload = await body_object(request)
        messages = payload.get("messages")
        if set(payload) != {"messages"} or not isinstance(messages, list):
            raise HTTPException(400, "Provide messages only")
        if not settings.llm_primary_profile:
            raise HTTPException(409, "Select a primary model in Settings")
        import asyncio
        try:
            return await asyncio.to_thread(complete_selected, registry, messages)
        except ModelRequestError as error:
            raise HTTPException(502, str(error)) from None


    return router
