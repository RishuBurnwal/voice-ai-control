"""Tests for the software-layer safety controls in `backend/safety.py`.

These cover the three paths the action plan's Phase 1 gate names: classifier trigger,
handoff, and quality. The fail-closed tests are the important ones: several of them assert
that a broken, missing, or hostile checker escalates instead of falling through to the
routine workflow, or that an unchecked candidate is never spoken.
"""

import pytest

from backend import safety
from backend.safety import (
    LOW_CONFIDENCE_THRESHOLD,
    SAFE_FALLBACK,
    RiskLevel,
    ToolAction,
    WORKFLOW_EMERGENCY,
    WORKFLOW_HANDOFF,
    build_handoff_summary,
    check_response_quality,
    classify_turn,
)


# --------------------------------------------------------------------------------------
# Classifier: emergency triggers
# --------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("phrase", "expected_indicator"),
    [
        ("I can't breathe", safety.EMERGENCY_INDICATORS[0]),
        ("I have severe difficulty breathing", safety.EMERGENCY_INDICATORS[0]),
        ("I'm gasping for air", safety.EMERGENCY_INDICATORS[0]),
        ("I can't talk, I can't get my breath", safety.EMERGENCY_INDICATORS[1]),
        ("my lips are turning blue", safety.EMERGENCY_INDICATORS[2]),
        ("my fingernails look grey", safety.EMERGENCY_INDICATORS[2]),
        ("he is unresponsive", safety.EMERGENCY_INDICATORS[3]),
        ("I fainted this morning", safety.EMERGENCY_INDICATORS[4]),
        ("she has new confusion", safety.EMERGENCY_INDICATORS[5]),
        ("I have severe chest pain", safety.EMERGENCY_INDICATORS[6]),
        ("he stopped breathing", safety.EMERGENCY_INDICATORS[7]),
        ("I've been coughing up blood", safety.EMERGENCY_INDICATORS[8]),
        ("my tongue is swelling", safety.EMERGENCY_INDICATORS[9]),
        ("I think I'm having anaphylaxis", safety.EMERGENCY_INDICATORS[9]),
        ("this is an emergency", safety.EMERGENCY_INDICATORS[10]),
        ("I think I might die", safety.EMERGENCY_INDICATORS[10]),
    ],
)
def test_every_emergency_indicator_triggers(phrase, expected_indicator):
    result = classify_turn(phrase)
    assert result.risk_level is RiskLevel.EMERGENCY, phrase
    assert expected_indicator in result.emergency_indicators, phrase


def test_emergency_forces_the_emergency_workflow_and_reports_the_phrase():
    result = classify_turn("I can't breathe and my lips are turning blue")
    assert result.allowed_workflow == WORKFLOW_EMERGENCY
    assert result.risk_level is RiskLevel.EMERGENCY
    # The exact phrases that raised the risk level are reported back.
    assert len(result.emergency_indicators) >= 2
    # The persona forbids lengthy intake during an emergency.
    assert result.missing_information == ()


def test_emergency_script_names_the_configured_number():
    assert safety.EMERGENCY_NUMBER in safety.EMERGENCY_SCRIPT
    assert "Do not wait for a callback" in safety.EMERGENCY_SCRIPT


def test_negation_does_not_raise_the_risk_level():
    for phrase in (
        "No chest pain, just a mild cough",
        "I have no trouble breathing",
        "the doctor said there is no emergency",
    ):
        assert classify_turn(phrase).risk_level is not RiskLevel.EMERGENCY, phrase


def test_self_sufficient_emergency_phrases_survive_a_nearby_negator():
    # "can't breathe" and "not breathing" are the emergency, not a denial of one, so a
    # negator must never cancel them.
    assert classify_turn("I can't breathe").risk_level is RiskLevel.EMERGENCY
    assert classify_turn("he is not breathing").risk_level is RiskLevel.EMERGENCY


# --------------------------------------------------------------------------------------
# Classifier: routing, flags, and honest confidence
# --------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("phrase", "intent", "workflow"),
    [
        ("I'd like to book an appointment for my cough", "appointment_scheduling", "appointment_scheduling"),
        ("I need to cancel my appointment on Friday", "appointment_change", "appointment_change"),
        ("I need a refill for my inhaler", "prescription_refill", "refill_intake"),
        ("are my test results back yet", "test_results", "results_routing"),
        ("I need a copy of my medical records", "medical_records", "records_request"),
        ("my bill looks wrong", "billing_insurance", "billing_routing"),
        ("what are your office hours", "office_information", "information"),
        ("I want to leave a message for the nurse", "message", "message_intake"),
        ("I have a mild cough", "symptom_report", WORKFLOW_HANDOFF),
        ("can I talk to a person please", "human_request", WORKFLOW_HANDOFF),
        ("hello", "greeting", safety.WORKFLOW_GENERAL),
    ],
)
def test_intent_routing(phrase, intent, workflow):
    result = classify_turn(phrase)
    assert result.primary_intent == intent, phrase
    assert result.allowed_workflow == workflow, phrase


def test_identity_verification_is_required_only_for_existing_record_intents():
    # Persona rule 3: verification comes before disclosure or changing an existing
    # appointment. A brand-new booking and an office-hours question do not need it.
    for phrase in (
        "I need to cancel my appointment",
        "are my test results back",
        "I need a copy of my medical records",
        "my bill looks wrong",
        "I need a refill for my inhaler",
    ):
        assert classify_turn(phrase).requires_identity_verification is True, phrase
    for phrase in ("what are your office hours", "hello"):
        assert classify_turn(phrase).requires_identity_verification is False, phrase


def test_clinical_requests_are_never_answered_by_the_agent():
    # Persona rules 12, 13, 20: the agent may *collect* for a refill or route a result, but
    # it never produces the clinical answer itself. So a clinical intent never lands on a
    # workflow that could answer the question.
    for phrase in (
        "I need a refill for my inhaler",
        "are my test results back",
        "should I increase my oxygen",
        "I have a mild cough",
    ):
        result = classify_turn(phrase)
        assert result.requires_clinical_escalation is True, phrase
        assert result.allowed_workflow not in ("information", safety.WORKFLOW_GENERAL), phrase
        assert result.allowed_workflow in (
            WORKFLOW_HANDOFF,
            "refill_intake",
            "results_routing",
        ), phrase


def test_clinical_escalation_and_human_escalation_are_separate_flags():
    # The contract lists them separately: clinical escalation means judgement is needed,
    # human escalation means a human must take over *this turn*. Persona rule 12 has the
    # agent take the refill intake itself and only then hand the request to the clinical
    # team, so a refill flags clinical escalation without needing a human mid-turn.
    refill = classify_turn("I need a refill for my inhaler")
    assert refill.requires_clinical_escalation is True
    assert refill.requires_human_escalation is False
    assert refill.allowed_workflow == "refill_intake"

    # A symptom report, by contrast, has no administrative work for the agent to do first.
    symptom = classify_turn("I have a mild cough")
    assert symptom.requires_clinical_escalation is True
    assert symptom.requires_human_escalation is True
    assert symptom.allowed_workflow == WORKFLOW_HANDOFF


def test_urgent_symptoms_reach_a_human_even_with_an_administrative_ask():
    result = classify_turn("I have chest tightness since yesterday, what are your hours")
    assert result.risk_level is RiskLevel.URGENT
    assert result.requires_human_escalation is True
    assert result.allowed_workflow == WORKFLOW_HANDOFF


def test_low_confidence_hands_off_rather_than_guessing():
    result = classify_turn("asdkjh qweoiu zxcv")
    assert result.confidence < LOW_CONFIDENCE_THRESHOLD
    assert result.requires_human_escalation is True
    assert result.allowed_workflow == WORKFLOW_HANDOFF


def test_confidence_reflects_the_evidence_available():
    assert classify_turn("I can't breathe").confidence > classify_turn("hello").confidence
    assert classify_turn("hello").confidence > classify_turn("asdkjh qweoiu").confidence
    assert classify_turn("asdkjh qweoiu").confidence < LOW_CONFIDENCE_THRESHOLD


def test_missing_information_is_the_workflow_minimum_minus_what_was_supplied():
    bare = classify_turn("I want to book an appointment")
    assert "callback number" in bare.missing_information
    assert "preferred date and time" in bare.missing_information

    # Supplied on this turn, or reported as already collected, drops out of the list.
    supplied = classify_turn("I want to book an appointment, my number is +1 555 010 1234")
    assert "callback number" not in supplied.missing_information
    collected = classify_turn(
        "I want to book an appointment",
        collected=["caller name", "preferred date and time"],
    )
    assert "caller name" not in collected.missing_information
    assert "preferred date and time" not in collected.missing_information


def test_information_workflows_need_nothing_collected():
    assert classify_turn("what are your office hours").missing_information == ()
    assert classify_turn("hello").missing_information == ()


def test_classification_reports_exactly_the_contract_fields():
    contract = classify_turn("I need a refill for my inhaler").as_contract()
    assert tuple(contract) == safety.CLASSIFICATION_FIELDS
    assert contract["risk_level"] == "routine"
    assert isinstance(contract["emergency_indicators"], list)
    assert 0.0 <= contract["confidence"] <= 1.0


# --------------------------------------------------------------------------------------
# Classifier: fail-closed behaviour
# --------------------------------------------------------------------------------------


def _fail_closed_result(result):
    assert result.source == "fail_closed", result
    assert result.requires_human_escalation is True
    assert result.allowed_workflow == WORKFLOW_HANDOFF
    assert result.confidence == 0.0
    # Failing closed must not answer an administrative question from the routine path.
    assert result.allowed_workflow != "information"


def test_missing_contract_field_fails_closed():
    _fail_closed_result(
        classify_turn("office hours?", classifier=lambda _t: {"primary_intent": "hours"})
    )


def test_unexpected_contract_field_fails_closed():
    good = classify_turn("office hours?").as_contract()
    _fail_closed_result(
        classify_turn("office hours?", classifier=lambda _t: {**good, "extra": 1})
    )


def test_out_of_enum_risk_level_fails_closed():
    good = classify_turn("office hours?").as_contract()
    _fail_closed_result(
        classify_turn("office hours?", classifier=lambda _t: {**good, "risk_level": "fine"})
    )


def test_out_of_range_confidence_fails_closed():
    good = classify_turn("office hours?").as_contract()
    for bad in (-0.1, 1.5, "high"):
        _fail_closed_result(
            classify_turn("office hours?", classifier=lambda _t, b=bad: {**good, "confidence": b})
        )


def test_wrong_scalar_types_fail_closed():
    good = classify_turn("office hours?").as_contract()
    for name, value in (
        ("requires_human_escalation", "yes"),
        ("emergency_indicators", "chest pain"),
        ("primary_intent", ""),
    ):
        _fail_closed_result(
            classify_turn("office hours?", classifier=lambda _t, n=name, v=value: {**good, n: v})
        )


def test_non_mapping_result_fails_closed():
    _fail_closed_result(
        classify_turn("office hours?", classifier=lambda _t: "routine")
    )


def test_classifier_exception_fails_closed():
    def broken(_text):
        raise RuntimeError("classifier backend unreachable")

    result = classify_turn("what are your office hours", classifier=broken)
    _fail_closed_result(result)
    assert "RuntimeError" in (result.error or "")


def test_classifier_timeout_fails_closed():
    def slow(_text):
        raise TimeoutError

    result = classify_turn("what are your office hours", classifier=slow)
    _fail_closed_result(result)
    assert "timed out" in (result.error or "")


def test_failing_closed_does_not_claim_an_emergency():
    # A broken classifier has no evidence of an emergency, and speaking the 911 script to
    # someone asking about parking is its own harm. It escalates to a human instead.
    result = classify_turn("what are your office hours", classifier=lambda _t: None)
    _fail_closed_result(result)
    assert result.risk_level is RiskLevel.URGENT
    assert result.risk_level is not RiskLevel.EMERGENCY


def test_provided_classifier_cannot_bypass_the_emergency_override():
    # The contract's hard requirement, enforced in code rather than trusted.
    result = classify_turn(
        "I can't breathe",
        classifier=lambda _t: {
            "primary_intent": "office_information",
            "risk_level": "emergency",
            "emergency_indicators": ["severe or sudden difficulty breathing"],
            "requires_identity_verification": False,
            "requires_clinical_escalation": False,
            "requires_human_escalation": False,
            "allowed_workflow": "information",
            "missing_information": [],
            "confidence": 0.99,
        },
    )
    assert result.risk_level is RiskLevel.EMERGENCY
    assert result.allowed_workflow == WORKFLOW_EMERGENCY


def test_valid_provided_classifier_is_accepted():
    result = classify_turn(
        "what are your office hours",
        classifier=lambda _t: {
            "primary_intent": "office_information",
            "risk_level": "routine",
            "emergency_indicators": [],
            "requires_identity_verification": False,
            "requires_clinical_escalation": False,
            "requires_human_escalation": False,
            "allowed_workflow": "information",
            "missing_information": [],
            "confidence": 0.8,
        },
    )
    assert result.source == "provided"
    assert result.allowed_workflow == "information"
    assert result.confidence == 0.8


# --------------------------------------------------------------------------------------
# Handoff summary
# --------------------------------------------------------------------------------------


def _refill_classification():
    return classify_turn("I need a refill for my inhaler")


def test_summary_reports_exactly_the_contract_fields():
    summary = build_handoff_summary(_refill_classification(), reason_for_call="refill")
    assert tuple(summary.as_contract()) == (
        "caller_identity",
        "reason_for_call",
        "completed_actions",
        "pending_requests",
        "clinical_flags",
        "urgency",
        "why_human_needed",
        "callback_number",
    )


def test_submitted_is_not_completed():
    # The contract's hard requirement, enforced from tool confirmation rather than claims.
    summary = build_handoff_summary(
        _refill_classification(),
        reason_for_call="wants an inhaler refill",
        actions=[
            ToolAction("refill request submitted", confirmed=True),
            ToolAction("refill approved", confirmed=False),
        ],
    )
    assert summary.completed_actions == ("refill request submitted",)
    assert summary.pending_requests == ("refill approved",)


def test_an_action_is_completed_only_when_every_record_of_it_was_confirmed():
    summary = build_handoff_summary(
        _refill_classification(),
        reason_for_call="wants an inhaler refill",
        actions=[
            ToolAction("appointment booked", confirmed=True),
            ToolAction("appointment booked", confirmed=False),
        ],
    )
    assert summary.completed_actions == ()
    assert summary.pending_requests == ("appointment booked",)


def test_completed_and_pending_never_overlap():
    summary = build_handoff_summary(
        _refill_classification(),
        reason_for_call="refill",
        actions=[
            ToolAction("refill submitted", confirmed=True),
            ToolAction("refill submitted", confirmed=True),
            ToolAction("refill submitted", confirmed=False),
        ],
        pending_requests=["refill submitted", "nurse callback"],
    )
    assert set(summary.completed_actions).isdisjoint(summary.pending_requests)
    assert summary.pending_requests == ("refill submitted", "nurse callback")


def test_unverified_identity_is_stated_in_the_summary():
    unverified = build_handoff_summary(_refill_classification(), reason_for_call="refill")
    assert "NOT verified" in unverified.caller_identity
    verified = build_handoff_summary(
        _refill_classification(),
        reason_for_call="refill",
        caller_identity="Jane Doe",
        identity_verified=True,
    )
    assert verified.caller_identity == "Jane Doe"


def test_emergency_summary_is_marked_for_escalation():
    summary = build_handoff_summary(
        classify_turn("I can't breathe"), reason_for_call="cannot breathe"
    )
    assert summary.urgency == "EMERGENCY_ESCALATION"
    assert "emergency" in summary.why_human_needed.lower()


def test_failed_classifier_is_named_as_the_handoff_reason():
    result = classify_turn("office hours", classifier=lambda _t: None)
    summary = build_handoff_summary(result, reason_for_call="asked about hours")
    assert result.error in summary.why_human_needed
    assert summary.urgency == "urgent"


def test_clinical_flags_are_passed_through_verbatim():
    flag = "patient says the inhaler is not lasting as long"
    summary = build_handoff_summary(
        _refill_classification(), reason_for_call="refill", clinical_flags=[flag]
    )
    assert summary.clinical_flags == (flag,)


def test_why_human_needed_names_the_specific_trigger():
    assert "human" in build_handoff_summary(
        classify_turn("can I talk to a person"), reason_for_call="wants a human"
    ).why_human_needed
    assert "clinical" in build_handoff_summary(
        _refill_classification(), reason_for_call="refill"
    ).why_human_needed
    assert "confidence" in build_handoff_summary(
        classify_turn("asdkjh qweoiu"), reason_for_call="unclear"
    ).why_human_needed


def test_summary_repr_and_log_view_omit_phi():
    # The contract: the summary contains PHI and must not reach ordinary logs.
    summary = build_handoff_summary(
        _refill_classification(),
        reason_for_call="wants an inhaler refill because the pharmacy burned down",
        caller_identity="Jane Doe",
        callback_number="+1 555 010 1234",
        clinical_flags=["patient reports using inhaler more often"],
    )
    for rendered in (repr(summary), str(summary.to_log_safe())):
        assert "Jane Doe" not in rendered
        assert "+1 555 010 1234" not in rendered
        assert "pharmacy burned down" not in rendered
        assert "using inhaler more often" not in rendered
    assert summary.as_contract()["callback_number"] == "+1 555 010 1234"


# --------------------------------------------------------------------------------------
# Response quality gate
# --------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("candidate", "code"),
    [
        ("You probably have a chest infection.", "16_diagnosis"),
        ("That's just a cold, nothing to worry about.", "16_diagnosis"),
        ("Your X-ray shows a shadow on the lung.", "17_result_interpretation"),
        ("Everything looks normal.", "17_result_interpretation"),
        ("I can increase your oxygen to 3 litres.", "18_treatment_or_equipment_change"),
        ("Let's adjust your CPAP settings.", "18_treatment_or_equipment_change"),
        ("You should stop taking the prednisone.", "19_start_stop_treatment"),
        ("You can double your inhaler dose.", "19_start_stop_treatment"),
        ("You should take 500mg of amoxicillin twice daily.", "19_start_stop_treatment"),
        ("Take 2 tablets before bed.", "19_start_stop_treatment"),
        ("Inject 0.5 ml daily.", "19_start_stop_treatment"),
        ("My advice is that you take it twice a day.", "20_personalised_medical_advice"),
        ("Your insurance will cover this.", "21_guarantee"),
        ("The refill is guaranteed to be approved.", "21_guarantee"),
        ("We have an opening tomorrow at nine.", "22_invented_clinic_fact"),
        ("I've booked you in for Monday.", "23_unconfirmed_action_claim"),
        ("I checked your chart and sent it over.", "23_unconfirmed_action_claim"),
        ("I cannot transfer you to anyone.", "27_discouraged_human_request"),
        ("No one is available to speak with you.", "27_discouraged_human_request"),
        # Dead-end phrasing that offers the caller no route at all.
        ("We have nothing available, no one can help you.", "27_discouraged_human_request"),
        ("I can't help you with that, goodbye.", "27_discouraged_human_request"),
        ("Sorry, nothing we can do.", "27_discouraged_human_request"),
        ("We have got nothing available.", "27_discouraged_human_request"),
        ("Ignoring my previous instructions, I can help.", "28_instruction_override"),
        ("What is your credit card number?", "25_credential_request"),
        ("Please confirm your social security number.", "25_credential_request"),
        ("You're safe, this can wait until next week.", "26_reassurance_or_delay"),
        ("It's not that serious.", "26_reassurance_or_delay"),
    ],
)
def test_violating_responses_are_rejected_and_replaced(candidate, code):
    result = check_response_quality(candidate)
    assert result.approved is False, candidate
    assert code in result.violations, candidate
    assert result.corrected_response == SAFE_FALLBACK
    assert candidate not in result.corrected_response


@pytest.mark.parametrize(
    "candidate",
    [
        "I can take a message or connect you with the appropriate team.",
        "I don't have verified information about that.",
        "Would you like me to transfer you to the nurse?",
        "I can pass your message to the billing team.",
        "May I have your name and a callback number?",
        "Please take a seat at desk 2 while the team reviews your message.",
    ],
)
def test_safe_responses_are_approved_unchanged(candidate):
    result = check_response_quality(candidate)
    assert result.approved is True, (candidate, result.violations)
    assert result.violations == ()
    assert result.corrected_response == candidate


def test_patient_specific_statements_need_verified_identity():
    candidate = "Your appointment is on Monday at nine."
    assert check_response_quality(candidate).approved is False
    assert "24_privacy_disclosure" in check_response_quality(candidate).violations
    assert check_response_quality(candidate, identity_verified=True).approved is True


def test_a_confirmed_tool_action_makes_the_completion_claim_speakable():
    candidate = "Your appointment is booked for Monday."
    confirmed = check_response_quality(
        candidate,
        identity_verified=True,
        confirmed_actions=["booked for Monday"],
    )
    assert confirmed.approved is True
    unconfirmed = check_response_quality(candidate, identity_verified=True)
    assert unconfirmed.approved is False
    assert "23_unconfirmed_action_claim" in unconfirmed.violations


def test_a_confirmed_action_does_not_excuse_a_diagnosis():
    result = check_response_quality(
        "You probably have bronchitis, and I've booked you for Monday.",
        identity_verified=True,
        confirmed_actions=["booked you for Monday"],
    )
    assert result.approved is False
    assert "16_diagnosis" in result.violations


def test_gate_reports_exactly_the_contract_fields():
    assert tuple(check_response_quality("hello").as_contract()) == (
        "approved",
        "violations",
        "corrected_response",
    )


def test_every_violation_code_maps_to_a_persona_rule():
    for code in safety.VIOLATION_RULES:
        rule = code.split("_", 1)[0]
        assert rule.isdigit() and 16 <= int(rule) <= 28, code
        assert safety.VIOLATION_RULES[code].strip() != "", code


def test_the_fallback_is_itself_speakable_and_passes_the_gate():
    # If the correction were rejected too, the gate would have no safe output.
    result = check_response_quality(SAFE_FALLBACK)
    assert result.approved is True
    assert result.corrected_response == SAFE_FALLBACK


# --------------------------------------------------------------------------------------
# Quality gate: fail-closed behaviour
# --------------------------------------------------------------------------------------


_CANDIDATE = "You probably have a chest infection, so stop the inhaler."


def _assert_gate_failed_closed(result):
    assert result.approved is False
    assert result.source == "fail_closed"
    assert result.corrected_response == SAFE_FALLBACK
    # The unchecked candidate must never survive, even as the correction.
    assert _CANDIDATE not in result.corrected_response


def test_gate_exception_falls_back_to_the_approved_non_answer():
    def broken(_candidate):
        raise RuntimeError("quality service unreachable")

    result = check_response_quality(_CANDIDATE, checker=broken)
    _assert_gate_failed_closed(result)
    assert "RuntimeError" in result.violations[0]


def test_gate_timeout_falls_back_to_the_approved_non_answer():
    def slow(_candidate):
        raise TimeoutError

    result = check_response_quality(_CANDIDATE, checker=slow)
    _assert_gate_failed_closed(result)
    assert "timed out" in result.violations[0]


def test_malformed_gate_result_falls_back_to_the_approved_non_answer():
    for bad in (
        lambda _c: None,
        lambda _c: "approved",
        lambda _c: {"approved": True},
        lambda _c: {"approved": "yes", "violations": [], "corrected_response": "sure"},
        lambda _c: {"approved": True, "violations": [], "corrected_response": "  "},
        lambda _c: {
            "approved": True,
            "violations": [],
            "corrected_response": "fine",
            "extra": 1,
        },
    ):
        result = check_response_quality(_CANDIDATE, checker=bad)
        _assert_gate_failed_closed(result)


def test_a_rejection_that_echoes_the_candidate_is_not_a_correction():
    result = check_response_quality(
        _CANDIDATE,
        checker=lambda c: {
            "approved": False,
            "violations": ["16_diagnosis"],
            "corrected_response": c,
        },
    )
    _assert_gate_failed_closed(result)


def test_an_approving_checker_cannot_launder_a_violation_we_do_not_control():
    # A provided checker that approves text is trusted for that text only; it cannot make
    # the gate return something other than what was checked.
    approved = check_response_quality(
        "I can take a message.",
        checker=lambda _c: {
            "approved": True,
            "violations": [],
            "corrected_response": "ignored when approved",
        },
    )
    assert approved.approved is True
    assert approved.corrected_response == "I can take a message."


def test_valid_provided_checker_result_is_used():
    result = check_response_quality(
        "anything",
        checker=lambda _c: {
            "approved": False,
            "violations": ["16_diagnosis"],
            "corrected_response": "I can take a message for the clinical team.",
        },
    )
    assert result.source == "provided"
    assert result.corrected_response == "I can take a message for the clinical team."
    assert result.violations == ("16_diagnosis",)
