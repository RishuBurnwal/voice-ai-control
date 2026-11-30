"""Check the VoIP.ms account against the live API, read-only.

    python -m backend.verify_voipms
    python -m backend.verify_voipms --days 7

Nothing is purchased, registered or reconfigured by this script: it reads the balance, the
DIDs, the subaccounts, one registration status and recent call detail records so a
deployment can be checked before a real call is placed. Values are fingerprinted, never
printed in full.
"""

from __future__ import annotations

import argparse
from datetime import date, timedelta

from backend.config import Settings
from backend.telephony.voipms_client import VoipMsClient, VoipMsError


def fingerprint(value: str) -> str:
    value = (value or "").strip()
    if not value:
        return "(empty)"
    if len(value) <= 6:
        return "*" * len(value)
    return f"{value[:3]}…{value[-2:]} ({len(value)} chars)"


def note(line: str) -> None:
    print(f"  {line}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify VoIP.ms credentials read-only.")
    parser.add_argument("--days", type=int, default=2, help="How many days of CDR to read.")
    args = parser.parse_args()

    settings = Settings()
    print("VoIP.ms credential probe (read-only)")
    note(f"PROVIDER       {settings.telephony_provider}")
    note(f"API_USERNAME   {fingerprint(settings.voipms_api_username)}")
    note(f"API_PASSWORD   {fingerprint(settings.voipms_api_password.get_secret_value())}")
    note(f"DID            {fingerprint(settings.voipms_did)}")
    note(f"SIP_USERNAME   {fingerprint(settings.voipms_sip_username)}")
    note(f"SIP_SERVER     {settings.voipms_sip_server}")

    missing = [
        name
        for name, present in (
            ("VOIPMS_API_USERNAME", bool(settings.voipms_api_username.strip())),
            ("VOIPMS_API_PASSWORD", bool(settings.voipms_api_password.get_secret_value())),
            ("VOIPMS_DID", bool(settings.voipms_did.strip())),
            ("VOIPMS_SIP_USERNAME", bool(settings.voipms_sip_username.strip())),
            ("VOIPMS_SIP_PASSWORD", bool(settings.voipms_sip_password.get_secret_value())),
        )
        if not present
    ]
    if missing:
        print("Missing settings: " + ", ".join(missing))
        return 2

    client = VoipMsClient(settings)
    failures = 0

    try:
        balance = client.balance()
        note(f"BALANCE        {balance.get('current_balance', '?')} {balance.get('currency', '')}".strip())
    except VoipMsError as error:
        failures += 1
        note(f"BALANCE        FAILED: {error}")

    try:
        dids = client.dids()
        note(f"DIDs           {len(dids)}")

        def digits(value: str) -> str:
            return "".join(ch for ch in str(value or "") if ch.isdigit())[-10:]

        wanted = digits(settings.voipms_did)
        ours = [item for item in dids if digits(item.get("did")) == wanted] if wanted else []
        note(f"DID MATCH      {'yes' if ours else 'not found in this account'}")
        if ours:
            routing = str(ours[0].get("routing") or "")
            note(f"DID ROUTING    {routing or '(none)'}")
    except VoipMsError as error:
        failures += 1
        note(f"DIDs           FAILED: {error}")

    try:
        accounts = client.subaccounts()
        names = {str(item.get("account") or "").strip() for item in accounts}
        note(f"SUBACCOUNTS    {len(accounts)}")
        note(f"SIP IN ACCOUNT {'yes' if settings.voipms_sip_username.strip() in names else 'not found'}")
    except VoipMsError as error:
        failures += 1
        note(f"SUBACCOUNTS    FAILED: {error}")

    try:
        state = client.registration_status(settings.voipms_sip_username)
        note(f"REGISTRATION   {state or '(no status returned)'}")
    except VoipMsError as error:
        failures += 1
        note(f"REGISTRATION   FAILED: {error}")

    try:
        today = date.today()
        records = client.cdr(
            date_from=(today - timedelta(days=max(1, args.days))).isoformat(),
            date_to=today.isoformat(),
            did=settings.voipms_did,
            timezone=settings.voipms_timezone,
        )
        note(f"CDR ROWS       {len(records)} in the last {args.days} day(s)")
    except VoipMsError as error:
        failures += 1
        note(f"CDR            FAILED: {error}")

    print("Result: " + ("OK" if failures == 0 else f"{failures} check(s) failed"))
    print("No call was placed and no setting was changed.")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
