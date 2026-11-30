"""Local, read-only configuration diagnostics. Never makes provider requests."""

import json
import os
from pathlib import Path

from dotenv import dotenv_values

from backend.provider_settings import capabilities_of, provider_by_id

# What to do about each absent setting. `/api/readiness` is supposed to tell an operator
# what to fix, so a list of absences is only half the answer.
_REMEDIATION = {
    "DATABASE_URL": "Set DATABASE_URL in .env, then run python main.py: it applies the schema.",
    "ADMIN_API_TOKEN": "Set ADMIN_API_TOKEN to a long random value; the dashboard sends it as a bearer token.",
    "VOIPMS_API_USERNAME": (
        "Create an API account in the VoIP.ms portal (Main Menu > SOAP and REST/JSON API) "
        "and set VOIPMS_API_USERNAME to its username."
    ),
    "VOIPMS_API_PASSWORD": (
        "Copy that API account's password into VOIPMS_API_PASSWORD. It is not the website login."
    ),
    "VOIPMS_DID": (
        "Set VOIPMS_DID to the number callers dial, in +1XXXXXXXXXX form, and point it at "
        "the SIP subaccount in the VoIP.ms DID Routing settings."
    ),
    "VOIPMS_SIP_USERNAME": (
        "Create a SIP subaccount (Main Menu > Sub Accounts) and set VOIPMS_SIP_USERNAME."
    ),
    "VOIPMS_SIP_PASSWORD": "Copy the subaccount's SIP password into VOIPMS_SIP_PASSWORD.",
    "VOIPMS_SIP_SERVER": (
        "Set VOIPMS_SIP_SERVER to the subaccount's server, for example atlanta.voip.ms."
    ),
}

# The fact no amount of configuration can establish locally.
_GATE_HINTS = {
    "live_call_verified": (
        "Place one real call to a number you control, then confirm it appears under "
        "History with its recording and transcript."
    ),
}


def _present(values: dict, name: str) -> bool:
    return bool(str(values.get(name) or "").strip())


def readiness(values: dict) -> dict:
    """Presence is not verification; keep those facts separate in every result."""
    provider = provider_by_id(values.get("TELEPHONY_PROVIDER", "voipms"))
    provider_id = provider["id"] if provider else None
    fields = [item["name"] for item in provider["fields"]] if provider else []
    missing = [name for name in fields if not _present(values, name)]
    capabilities = capabilities_of(provider_id)
    can_sync = "session_sync" in capabilities
    model = runtime_configuration(values)["features"]["llm"]
    browser_configured = model["configured"] and _present(values, "DEEPGRAM_API_KEY")

    checks = [
        {
            "name": "Database configuration",
            "configured": _present(values, "DATABASE_URL"),
            "implemented": True,
            "missing": [] if _present(values, "DATABASE_URL") else ["DATABASE_URL"],
        },
        {
            "name": "Admin authorization",
            "configured": _present(values, "ADMIN_API_TOKEN"),
            "implemented": True,
            "missing": [] if _present(values, "ADMIN_API_TOKEN") else ["ADMIN_API_TOKEN"],
        },
        {
            "name": f"Telephony credentials and number ({provider_id or 'unknown'})",
            "configured": bool(provider) and not missing,
            "implemented": bool(provider),
            "provider": provider_id,
            "missing": missing,
        },
        {
            "name": "Call history, recordings and transcripts (session sync)",
            "configured": can_sync and not missing,
            "implemented": can_sync,
            "missing": [],
        },
        {
            # Stated rather than omitted: a report that simply does not mention the
            # conversation reads as though everything is in place.
            "name": "Browser voice agent (/phone, no number required)",
            "configured": browser_configured,
            "implemented": True,
            "missing": [],
        },
    ]

    unverified = {"live_call_verified": False}
    absent = [name for check in checks for name in check["missing"]]
    remediation = [
        {"setting": name, "action": _REMEDIATION[name]}
        for name in dict.fromkeys(absent)
        if name in _REMEDIATION
    ]
    remediation += [
        {"gate": name, "action": hint}
        for name, hint in _GATE_HINTS.items()
        if not unverified[name]
    ]

    return {
        "checks": checks,
        "remediation": remediation,
        "configuration_only": True,
        "live_call_verified": False,
        "provider": provider_id,
        "capabilities": sorted(capabilities),
        "ai_calling_implemented": False,
        "browser_voice_implemented": True,
        "browser_voice_configured": browser_configured,
        "next_gate": (
            "Open /phone for a browser call; configure a model and Deepgram in Settings/.env first if needed. PSTN needs a LiveKit SIP carrier trunk."
        ),
        "note": "Configured means presence only; account access, balance, number eligibility and service health are not verified.",
    }


def local_readiness(env_file: Path) -> dict:
    values = {**dotenv_values(env_file), **os.environ}
    return readiness(values)


def print_readiness(env_file: Path) -> None:
    report = local_readiness(env_file)
    print("Calling configuration (local presence checks, not provider verification):")
    for check in report["checks"]:
        state = "configured" if check["configured"] else "missing/incomplete"
        implementation = "implemented" if check["implemented"] else "not implemented"
        print(f"  {check['name']}: {state}; {implementation}")
        if check.get("missing"):
            print("    Missing: " + ", ".join(check["missing"]))
    print(f"  Real call: NOT VERIFIED. Next gate: {report['next_gate']}.")
    if report["remediation"]:
        print("To close the gaps above:")
        for item in report["remediation"]:
            print(f"  - {item.get('setting') or item.get('gate')}: {item['action']}")




def runtime_configuration(values: dict) -> dict:
    """Presence-only diagnostics for planned runtime features; never return values."""
    groups = {
        "voipms_archive": (True, ["VOIPMS_API_USERNAME", "VOIPMS_API_PASSWORD", "VOIPMS_DID"]),
        "deepgram_speech": (False, ["DEEPGRAM_API_KEY"]),
        "livekit_rooms": (False, ["LIVEKIT_URL", "LIVEKIT_API_KEY", "LIVEKIT_API_SECRET"]),
        "sip_calls": (False, ["SIP_TRUNK_INBOUND_ID", "SIP_TRUNK_OUTBOUND_ID", "SIP_PHONE_NUMBER"]),
        "google_calendar": (False, ["GOOGLE_CALENDAR_ID", "GOOGLE_SERVICE_ACCOUNT_FILE"]),
    }
    provider = str(values.get("LLM_PROVIDER") or "openai").lower()
    key = {"openai": "OPENAI_API_KEY", "anthropic": "ANTHROPIC_API_KEY", "google": "GOOGLE_API_KEY", "gemini": "GOOGLE_API_KEY", "groq": "GROQ_API_KEY", "compatible": "LLM_API_KEY"}.get(provider)
    groups["llm"] = (False, ([key, "LLM_MODEL"] if key else ["LLM_PROVIDER"]))
    features = {}
    for feature, (implemented, names) in groups.items():
        missing = [name for name in names if not _present(values, name)]
        features[feature] = {
            "implemented": implemented, "configured": not missing, "missing": missing,
            "state": "BLOCKED-ON-CREDENTIAL" if missing else "CONFIGURED-UNVERIFIED",
        }
    if key is None:
        features["llm"].update(configured=False, missing=[], invalid=["LLM_PROVIDER"], state="INVALID-CONFIGURATION")
    if values.get("LLM_PRIMARY_PROFILE"):
        from backend.llm_profiles import ModelProfile
        try:
            raw = json.loads(values.get("LLM_PROFILES_JSON") or "[]")
            if not isinstance(raw, list) or len(raw) > 50:
                raise ValueError("Invalid profile store")
            profiles = [ModelProfile.model_validate(item) for item in raw]
            selected = next(item for item in profiles if item.id == values["LLM_PRIMARY_PROFILE"])
            missing = [] if selected.api_key.get_secret_value() or selected.provider == "custom" else ["Selected model API key"]
            features["llm"] = {"implemented": True, "configured": not missing, "missing": missing,
                "state": "BLOCKED-ON-CREDENTIAL" if missing else "CONFIGURED-UNVERIFIED"}
        except (ValueError, StopIteration, TypeError):
            features["llm"] = {"implemented": True, "configured": False, "missing": [],
                "invalid": ["LLM_PROFILES_JSON", "LLM_PRIMARY_PROFILE"], "state": "INVALID-CONFIGURATION"}
    return {"configuration_only": True, "features": features}


if __name__ == "__main__":
    values = {**dotenv_values(Path(".env")), **os.environ}
    print(json.dumps({**readiness(values), "runtime": runtime_configuration(values)}, indent=2))
