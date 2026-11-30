from backend.preflight import readiness

VOIPMS = {
    "TELEPHONY_PROVIDER": "voipms",
    "VOIPMS_API_USERNAME": "api-user@example.invalid",
    "VOIPMS_API_PASSWORD": "private-test-value",
    "VOIPMS_DID": "+15550100123",
    "VOIPMS_SIP_USERNAME": "100001_agent",
    "VOIPMS_SIP_PASSWORD": "private-test-value",
    "VOIPMS_SIP_SERVER": "atlanta.voip.ms",
}


def test_missing_configuration_reports_incomplete_without_false_readiness():
    report = readiness({})
    assert not any(item["configured"] for item in report["checks"])
    assert not report["ai_calling_implemented"]
    assert not report["live_call_verified"]


def test_presence_never_leaks_values_or_claims_service_verification():
    values = {**VOIPMS, "DATABASE_URL": "private-test-value", "ADMIN_API_TOKEN": "private-test-value"}
    report = readiness(values)
    # Everything this app can configure is configured...
    assert all(item["configured"] for item in report["checks"][:4])
    assert "private-test-value" not in str(report)
    # ...and the line it cannot satisfy still says so, rather than being dropped.
    assert report["checks"][4]["configured"] is False
    assert report["checks"][4]["implemented"] is True
    assert not report["ai_calling_implemented"]
    assert not report["live_call_verified"]


def test_voipms_credentials_make_the_number_and_sync_ready():
    report = readiness(VOIPMS)
    telephony, sync = report["checks"][2], report["checks"][3]
    assert telephony["provider"] == "voipms"
    assert telephony["configured"]
    assert telephony["implemented"]
    assert sync["configured"]
    assert sync["implemented"]
    assert report["capabilities"] == ["number_inventory", "session_sync"]
    assert not report["ai_calling_implemented"]


def test_sync_is_not_claimed_before_the_credentials_exist():
    """The number alone is not enough: a half-filled provider must not be reported ready."""
    report = readiness({"TELEPHONY_PROVIDER": "voipms", "VOIPMS_DID": "+15550100123"})
    assert not report["checks"][2]["configured"]
    assert not report["checks"][3]["configured"]
    assert report["checks"][3]["implemented"] is True


def test_unsupported_provider_is_not_treated_as_configured():
    report = readiness({"TELEPHONY_PROVIDER": "unsupported"})
    assert not report["checks"][2]["configured"]
    assert not report["checks"][2]["implemented"]
    # An unknown provider has no capabilities, so nothing is claimed for it either.
    assert report["checks"][3]["implemented"] is False
    assert not report["ai_calling_implemented"]


def test_the_ai_line_is_always_stated_and_never_borrowed():
    """A report that omits the conversation reads as though everything is in place."""
    for values in ({}, VOIPMS, {"TELEPHONY_PROVIDER": "unsupported"}):
        report = readiness(values)
        ai_line = report["checks"][4]
        assert ai_line["implemented"] is True
        assert ai_line["configured"] is False
        assert not report["ai_calling_implemented"]
        assert "no number required" in ai_line["name"]


def test_every_absent_setting_gets_an_action_and_no_value_is_echoed():
    report = readiness({"DATABASE_URL": "postgresql://user:secret@host/db"})
    hints = {item["setting"] for item in report["remediation"] if "setting" in item}
    absent = {name for check in report["checks"] for name in check["missing"]}
    assert absent <= hints, "every absent setting must say how to fix it"
    # Gates that configuration alone cannot establish always carry a hint.
    gates = {item["gate"] for item in report["remediation"] if "gate" in item}
    assert gates == {"live_call_verified"}
    assert "secret" not in str(report)


def test_a_configured_setting_is_not_echoed_back_in_the_remediation_list():
    report = readiness({**VOIPMS, "DATABASE_URL": "private-test-value", "ADMIN_API_TOKEN": "private-test-value"})
    assert [item for item in report["remediation"] if "setting" in item] == []
    assert "private-test-value" not in str(report)


def test_runtime_configuration_never_returns_key_values():
    from backend.preflight import runtime_configuration
    report = runtime_configuration({"DEEPGRAM_API_KEY": "private-secret", "LLM_PROVIDER": "unsupported"})
    assert "private-secret" not in str(report)
    assert report["features"]["deepgram_speech"]["configured"] is True
    assert report["features"]["deepgram_speech"]["implemented"] is False
    assert report["features"]["llm"]["invalid"] == ["LLM_PROVIDER"]
    assert report["features"]["llm"]["configured"] is False


def test_runtime_presence_validates_selected_profile_without_legacy_key_or_model():
    import json
    from backend.preflight import runtime_configuration
    profile = {"id": "a"*32, "name": "Synthetic", "provider": "custom", "protocol": "openai_responses",
        "base_url": "http://127.0.0.1:9/v1", "model_id": "test", "api_key": "synthetic-private"}
    values = {"LLM_PRIMARY_PROFILE": profile["id"], "LLM_PROFILES_JSON": json.dumps([profile])}
    result = runtime_configuration(values)
    assert result["features"]["llm"]["configured"] is True
    assert result["features"]["llm"]["state"] == "CONFIGURED-UNVERIFIED"
    assert "synthetic-private" not in str(result)
    for invalid in ("not-json", "{}", "[]"):
        result = runtime_configuration({**values, "LLM_PROFILES_JSON": invalid})
        assert result["features"]["llm"]["state"] == "INVALID-CONFIGURATION"
