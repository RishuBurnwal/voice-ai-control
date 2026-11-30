"""Route a session sync to the provider that can serve it.

VoIP.ms exposes finished calls through its call detail records, so a sync is one fetch and
a map into the shared session shape. This is the one place that decides which provider
module runs.

Keeping the decision here has two effects worth stating. The API route and the background
scheduler cannot drift apart, because both call this function. And no provider module ever
imports another, which is what the isolation rule asks for.
"""

from __future__ import annotations

import logging
from pathlib import Path

from backend.config import Settings
from backend.provider_settings import capabilities_of

logger = logging.getLogger(__name__)


class SyncUnavailable(RuntimeError):
    """The active provider cannot sync sessions, or is not configured to."""


def sync_available(settings: Settings) -> bool:
    """Whether the active provider could sync right now, credentials included.

    The declared capability is checked first so a provider is never asked to do something
    it does not claim, then the credential that provider needs for the work.
    """
    provider = settings.telephony_provider
    if "session_sync" not in capabilities_of(provider):
        return False
    if provider == "voipms":
        from backend.telephony.voipms_client import VoipMsClient

        return VoipMsClient(settings).configured
    return False


def sync_sessions(settings: Settings, root: Path, limit: int, pool=None) -> dict[str, int]:
    """Pull the active provider's recent sessions into `root`. Raises `SyncUnavailable`."""
    provider = settings.telephony_provider

    if provider == "voipms":
        from backend.telephony.voipms_client import VoipMsClient
        from backend.voipms_sessions import sync_voipms_calls

        client = VoipMsClient(settings)
        if not client.configured:
            raise SyncUnavailable(
                "VoIP.ms API credentials are not configured. No sessions were synced."
            )
        # A provider-side failure is left to propagate: it is a different condition from
        # "this deployment cannot sync", and the caller reports the two differently.
        return sync_voipms_calls(
            client,
            root,
            limit=limit,
            default_did=settings.voipms_did,
            pool=pool,
        )

    raise SyncUnavailable(f"The active provider ({provider or 'none'}) does not sync sessions.")
