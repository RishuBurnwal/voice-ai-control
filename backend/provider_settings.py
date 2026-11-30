"""Provider catalogue and authenticated, atomic .env configuration writes."""

import hmac
import json
import os
from pathlib import Path
import tempfile
import threading

from dotenv import dotenv_values, set_key
from fastapi import APIRouter, HTTPException, Request
from pydantic import SecretStr

from backend.config import Settings

ENV_LOCK = threading.Lock()


def field(name, label, secret=False):
    return {"name": name, "label": label, "secret": secret}


# VoIP.ms is the only provider. It is independent of everything else: it alone owns the
# number and the call handling, and it declares what it can actually do. Everything not
# listed is off, not quietly provided by something else.
#
# Capabilities in use:
#   session_sync      call detail records can be pulled back
#   number_inventory  the account's DIDs can be listed through its API
#
# The capability list is kept even with one provider, because it is what the routes and the
# scheduler ask before doing provider-specific work. Adding a provider means declaring its
# capabilities here, not editing call sites.
PROVIDERS = [
    {"id": "voipms", "name": "VoIP.ms", "description": "VoIP.ms owns the number. The browser registers a SIP subaccount over WebSocket, so this app answers and places the calls itself, and the AI agent joins the audio live. Call detail records are pulled back afterwards for history.", "capabilities": ["number_inventory", "session_sync"], "fields": [
        field("VOIPMS_API_USERNAME", "API Username (email)"),
        field("VOIPMS_API_PASSWORD", "API Password", True),
        field("VOIPMS_DID", "Phone Number (DID)"),
        field("VOIPMS_SIP_USERNAME", "SIP Subaccount Username"),
        field("VOIPMS_SIP_PASSWORD", "SIP Subaccount Password", True),
        field("VOIPMS_SIP_SERVER", "SIP Server"),
    ]},
]


def provider_by_id(provider_id: str | None) -> dict | None:
    return next((item for item in PROVIDERS if item["id"] == provider_id), None)


def capabilities_of(provider_id: str | None) -> frozenset[str]:
    provider = provider_by_id(provider_id)
    return frozenset(provider.get("capabilities", ())) if provider else frozenset()


def update_env(path: Path, updates: dict[str, str]) -> None:
    """Caller serializes writes; replace within the same directory after validation."""
    original = path.read_text(encoding="utf-8")
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, prefix=".env-", suffix=".tmp",
                                     encoding="utf-8", delete=False) as handle:
        handle.write(original)
        temporary = Path(handle.name)
    try:
        for key, value in updates.items():
            set_key(str(temporary), key, value, quote_mode="always")
        parsed = dotenv_values(temporary)
        if any(parsed.get(key) != value for key, value in updates.items()):
            raise ValueError("Configuration could not be serialized")
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _setting_value(settings: Settings, name: str) -> str:
    """Read one setting by its environment-variable name, unwrapping secrets."""
    attribute = getattr(settings, name.lower(), "")
    if isinstance(attribute, SecretStr):
        return attribute.get_secret_value()
    return str(attribute or "")


def create_provider_router(settings: Settings, env_file: Path) -> APIRouter:
    router = APIRouter(prefix="/api", tags=["Provider configuration"])

    @router.get("/providers")
    def providers():
        return PROVIDERS

    @router.get("/settings/provider")
    def active_provider():
        """Report the one active provider and its own number. Never returns credentials.

        The running settings are the single source of truth. Reading the .env file instead
        would let a stale file name a provider other than the one this process is using,
        and the dashboard would then show a different provider's number.
        """
        provider = provider_by_id(settings.telephony_provider)
        if provider is None:
            return {"provider": None, "phone_number": None}
        credentials = {
            item["name"]: _setting_value(settings, item["name"]) for item in provider["fields"]
        }
        if not all(credentials.values()):
            return {"provider": None, "phone_number": None}
        number_field = next(
            (name for name in credentials if name.endswith("PHONE_NUMBER") or name.endswith("_DID")),
            None,
        )
        return {
            "provider": provider["id"],
            "phone_number": credentials.get(number_field, "") if number_field else "",
        }

    @router.post("/settings/provider")
    async def save_provider(request: Request):
        expected = settings.admin_api_token.get_secret_value()
        if not expected:
            raise HTTPException(503, "Set ADMIN_API_TOKEN in .env before saving provider settings")
        authorization = request.headers.get("authorization", "")
        if not hmac.compare_digest(authorization.encode(), f"Bearer {expected}".encode()):
            raise HTTPException(401, "Add your admin API token in Settings before saving credentials")
        body = bytearray()
        async for chunk in request.stream():
            body.extend(chunk)
            if len(body) > 65_536:
                raise HTTPException(413, "Provider settings request is too large")
        try:
            payload = json.loads(body)
            provider = next((item for item in PROVIDERS if item["id"] == payload.get("provider")), None)
            credentials = payload.get("credentials")
            allowed = {item["name"] for item in provider["fields"]} if provider else set()
            if (not provider or not isinstance(credentials, dict) or set(credentials) != allowed
                    or any(not isinstance(value, str) or not value.strip() or len(value) > 16_384 or "\x00" in value
                           for value in credentials.values())):
                raise ValueError("Invalid fields")
        except (ValueError, TypeError, AttributeError):
            raise HTTPException(400, "Provide exactly the required credential fields for a supported provider") from None
        with ENV_LOCK:
            if not env_file.is_file():
                raise HTTPException(503, "A writable .env configuration file is required")
            updates = {**credentials, "TELEPHONY_PROVIDER": provider["id"]}
            try:
                update_env(env_file, updates)
            except (OSError, ValueError):
                raise HTTPException(503, "Could not save provider settings; existing configuration was retained") from None
            settings.telephony_provider = provider["id"]
            secret_fields = {item["name"] for item in provider["fields"] if item["secret"]}
            for name, value in credentials.items():
                attribute = name.lower()
                if not hasattr(settings, attribute):
                    continue
                setattr(settings, attribute, SecretStr(value) if name in secret_fields else value)
        return {"ok": True, "provider": provider["id"]}

    return router
