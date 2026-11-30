"""VoIP.ms REST API client.

VoIP.ms exposes a single REST endpoint and selects the operation with a `method`
parameter. Every response carries a `status` field; anything other than `success` is a
rejection, and the value itself is the reason (`invalid_credentials`, `no_balance`, ...).

Reference: https://voip.ms/m/api.php
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

import requests

from backend.config import Settings

logger = logging.getLogger(__name__)

API_URL = "https://voip.ms/api/v1/rest.php"
DEFAULT_TIMEOUT_SECONDS = 40


class VoipMsError(RuntimeError):
    """A VoIP.ms API call failed. The message never carries a credential."""


@dataclass
class VoipMsClient:
    settings: Settings
    session: Any = None

    def __post_init__(self) -> None:
        if self.session is None:
            self.session = requests.Session()

    @property
    def configured(self) -> bool:
        return bool(
            self.settings.voipms_api_username.strip()
            and self.settings.voipms_api_password.get_secret_value()
        )

    def _call(self, method: str, *, timeout: float = DEFAULT_TIMEOUT_SECONDS, **params: Any) -> dict:
        if not self.configured:
            raise VoipMsError("VoIP.ms API credentials are not configured")
        query = {
            "api_username": self.settings.voipms_api_username,
            "api_password": self.settings.voipms_api_password.get_secret_value(),
            "method": method,
        }
        query.update({key: value for key, value in params.items() if value not in (None, "")})
        try:
            response = self.session.get(API_URL, params=query, timeout=timeout)
        except requests.RequestException as error:
            raise VoipMsError(f"VoIP.ms request failed ({type(error).__name__})") from None
        if response.status_code != 200:
            raise VoipMsError(f"VoIP.ms returned HTTP {response.status_code} for {method}")
        try:
            body = response.json()
        except ValueError:
            raise VoipMsError(f"VoIP.ms returned an unreadable response for {method}") from None
        if not isinstance(body, dict):
            raise VoipMsError(f"VoIP.ms returned an unexpected payload for {method}")
        status = str(body.get("status") or "")
        if status == "no_cdr":
            # getCDR answers this when the window simply holds no calls.
            return {"cdr": []}
        if status != "success":
            raise VoipMsError(f"VoIP.ms rejected {method} ({status or 'unknown status'})")
        return body

    def balance(self) -> dict:
        body = self._call("getBalance")
        value = body.get("balance")
        return value if isinstance(value, dict) else {}

    def dids(self) -> list[dict]:
        body = self._call("getDIDsInfo")
        value = body.get("dids")
        return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []

    def subaccounts(self) -> list[dict]:
        # The live API returns this collection under "accounts".
        body = self._call("getSubAccounts")
        value = body.get("accounts") or body.get("subaccounts")
        return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []

    def registration_status(self, account: str, timeout: float = DEFAULT_TIMEOUT_SECONDS) -> str:
        """`registered` / `not registered` / a provider-specific note. Empty when unknown."""
        body = self._call("getRegistrationStatus", timeout=timeout, account=account)
        return str(body.get("registered") or body.get("registration_status") or "")

    def cdr(self, date_from: str, date_to: str, did: str = "", timezone: str = "") -> list[dict]:
        # getCDR rejects the call unless at least one call status is requested.
        body = self._call(
            "getCDR",
            date_from=date_from,
            date_to=date_to,
            did=did,
            timezone=timezone,
            answered=1,
            noanswer=1,
            busy=1,
            failed=1,
        )
        value = body.get("cdr")
        return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []
