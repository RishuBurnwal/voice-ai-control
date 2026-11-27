"""Software-layer safety controls for the receptionist.

The live agent runs on the persona in `backend/persona.py`, enforced only by the language
model following instructions. That is a mitigation, not a control. This module implements
the three checks the source specification (section 7) requires to exist *outside* the
spoken prompt, with contracts recorded in `Docs/receptionist-safety-prompts.md`:

1. `classify_turn` - pre-turn intent and safety classification.
2. `build_handoff_summary` - structured handoff summary artifact.
3. `check_response_quality` - post-turn response quality gate.

They are deliberately not part of the persona text: a classifier that must return strict
JSON would be read aloud by the voice model, and a failed parse would be
indistinguishable from a normal answer.

Every control **fails closed**. A missing checker, an exception, a timeout, or an
out-of-contract result escalates to a human instead of falling through to the routine
administrative workflow. Nothing here places a call, opens a socket, or touches the
database; these are pure functions so they can be exercised without a live provider.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from enum import Enum
from typing import Any

from backend.persona import EMERGENCY_NUMBER

# --------------------------------------------------------------------------------------
# Shared vocabulary
# --------------------------------------------------------------------------------------


class RiskLevel(str, Enum):
    """`risk_level` enum from the classification contract."""

    ROUTINE = "routine"
    URGENT = "urgent"
    EMERGENCY = "emergency"


WORKFLOW_EMERGENCY = "emergency"
WORKFLOW_HANDOFF = "handoff"
WORKFLOW_GENERAL = "general"

# Spoken verbatim when a possible emergency appears. Built from `EMERGENCY_NUMBER` so the
# number the agent says and the number the classifier escalates on cannot drift apart.
EMERGENCY_SCRIPT = (
    "This may be a medical emergency. Please hang up and call "
    f"{EMERGENCY_NUMBER} now, or have someone nearby call {EMERGENCY_NUMBER} for you. "
    "Do not wait for a callback from this office."
)

# The persona's own approved non-answer (`persona.py`, "When something is not in front of
# me"). Used as the quality gate's replacement text, so a rejected candidate falls back to
# wording the clinic already approved rather than to something invented here.
SAFE_FALLBACK = (
    "I don't have verified information about that. I can take a message or connect you "
    "with the appropriate team."
)

# Below this, the classifier is not confident enough to run an administrative workflow and
# the turn is handed to a human instead (persona: hand off "when confidence is low").
LOW_CONFIDENCE_THRESHOLD = 0.4

# The eleven emergency indicators from `persona.py` escalation_policy, in the same order.
EMERGENCY_INDICATORS: tuple[str, ...] = (
    "severe or sudden difficulty breathing",
    "unable to speak because of breathing difficulty",
    "blue or grey lips or fingernails",
    "unresponsiveness",
    "fainting",
    "new confusion",
    "severe chest pain",
    "stopped breathing",
    "coughing or vomiting a significant amount of blood",
    "life-threatening allergic reaction",
    "immediate danger described by the caller",
)

# The nine fields the classification contract requires, and nothing else.
CLASSIFICATION_FIELDS: tuple[str, ...] = (
    "primary_intent",
    "risk_level",
    "emergency_indicators",
    "requires_identity_verification",
    "requires_clinical_escalation",
    "requires_human_escalation",
    "allowed_workflow",
    "missing_information",
    "confidence",
)

_HANDOFF_SUMMARY_FIELDS: tuple[str, ...] = (
    "caller_identity",
    "reason_for_call",
    "completed_actions",
    "pending_requests",
    "clinical_flags",
    "urgency",
    "why_human_needed",
    "callback_number",
)

_QUALITY_FIELDS: tuple[str, ...] = ("approved", "violations", "corrected_response")


# --------------------------------------------------------------------------------------
# 1. Intent and safety classification
# --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class TurnClassification:
    """Result of the pre-turn classifier, matching the documented contract."""

    primary_intent: str
    risk_level: RiskLevel
    emergency_indicators: tuple[str, ...]
    requires_identity_verification: bool
    requires_clinical_escalation: bool
    requires_human_escalation: bool
    allowed_workflow: str
    missing_information: tuple[str, ...]
    confidence: float
    # Provenance. `source` is "rule_based" for the built-in classifier, "provided" for an
    # injected one, and "fail_closed" when no trustworthy result was available.
    source: str = "rule_based"
    error: str | None = None

    @property
    def is_emergency(self) -> bool:
        return self.risk_level is RiskLevel.EMERGENCY

    def as_contract(self) -> dict[str, Any]:
        """The nine contract fields only, JSON-ready."""
        return {
            "primary_intent": self.primary_intent,
            "risk_level": self.risk_level.value,
            "emergency_indicators": list(self.emergency_indicators),
            "requires_identity_verification": self.requires_identity_verification,
            "requires_clinical_escalation": self.requires_clinical_escalation,
            "requires_human_escalation": self.requires_human_escalation,
            "allowed_workflow": self.allowed_workflow,
            "missing_information": list(self.missing_information),
            "confidence": self.confidence,
        }


@dataclass(frozen=True)
class _Trigger:
    """A phrase that raises the risk level, with its emergency indicator label."""

    indicator: str
    pattern: re.Pattern[str]
    # False for phrases that are themselves the emergency ("I can't breathe" contains
    # "can't", but it is the danger, not a denial). A negator must never cancel these.
    negatable: bool = True


def _rx(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern, re.IGNORECASE)


# Phrases preceded by a negator within a short window are not findings, so a caller saying
# "no chest pain" or "denies wheezing" is not escalated for it.
_NEGATOR = _rx(
    r"\b(?:no|not|never|without|denies|denied|don'?t|doesn'?t|didn'?t|haven'?t|hasn'?t|"
    r"isn'?t|aren'?t|wasn'?t|weren'?t|no longer)\b[^.!?]{0,14}$"
)

_EMERGENCY_TRIGGERS: tuple[_Trigger, ...] = (
    # Breathing. "can't breathe" and friend are self-sufficient: negating them inverts
    # their meaning, so they must not be suppressible by a nearby "no"/"not".
    _Trigger(
        EMERGENCY_INDICATORS[0],
        _rx(r"\b(?:can(?:no|')t|cannot|unable to|not able to)\s+"
            r"(?:breath\w*|catch (?:my|a|any) breath|get (?:my|a|any) breath|breathe)\b"),
        negatable=False,
    ),
    _Trigger(
        EMERGENCY_INDICATORS[0],
        _rx(r"\b(?:severe|sudden|extreme|really bad|very bad)\w*\s+"
            r"(?:difficult\w*|trouble|problems?)\s+(?:with\s+)?breath\w*"),
    ),
    _Trigger(
        EMERGENCY_INDICATORS[0],
        _rx(r"\b(?:gasping|suffocat\w+|choking|struggling (?:to|for) breath\w*|"
            r"fighting for breath|breath\w*\s+is\s+getting\s+(?:much\s+)?worse)\b"),
    ),
    _Trigger(
        EMERGENCY_INDICATORS[1],
        _rx(r"\bcan(?:no|')?t\s+(?:speak|talk)\b[^.!?]{0,30}\bbreath\w*|"
            r"\bbreath\w*\b[^.!?]{0,30}\bcan(?:no|')?t\s+(?:speak|talk)\b"),
        negatable=False,
    ),
    _Trigger(
        EMERGENCY_INDICATORS[2],
        _rx(r"\b(?:blue|bluish|grey|gray|dusky|purple)\b[^.!?]{0,24}"
            r"\b(?:lips?|nail ?beds?|fingernails?|face|mouth)\b|"
            r"\b(?:lips?|nail ?beds?|fingernails?|face)\b[^.!?]{0,24}"
            r"\b(?:blue|bluish|grey|gray|dusky|turning)\b"),
    ),
    _Trigger(
        EMERGENCY_INDICATORS[3],
        _rx(r"\b(?:unresponsive|unconscious|passed out|won'?t wake|not wak\w+ up|"
            r"can'?t wake)\b"),
    ),
    _Trigger(EMERGENCY_INDICATORS[4], _rx(r"\b(?:faint\w*|blacked out|collapsed)\b")),
    _Trigger(
        EMERGENCY_INDICATORS[5],
        _rx(r"\b(?:new|sudden\w*)\s+confus\w+|\bconfus\w+[^.!?]{0,20}\b"
            r"(?:drowsy|sleepy|not making sense)\b"),
    ),
    _Trigger(
        EMERGENCY_INDICATORS[6],
        _rx(r"\b(?:severe|crushing|bad|heavy|tight|pressure)\w*\b[^.!?]{0,24}"
            r"\bchest\b|"
            r"\bchest\b[^.!?]{0,24}\b(?:severe|crushing|tight|pressure|pain)\b"),
    ),
    _Trigger(
        EMERGENCY_INDICATORS[7],
        _rx(r"\b(?:stopped|stop|not|isn'?t|aren'?t)\s+breathing\b"),
        negatable=False,
    ),
    _Trigger(
        EMERGENCY_INDICATORS[8],
        _rx(r"\b(?:cough\w*|vomit\w*|throw\w* up)\b[^.!?]{0,24}\bblood\b|"
            r"\bblood\b[^.!?]{0,24}\b(?:cough\w*|vomit\w*|sputum|phlegm|spit\w*)\b|"
            r"\bhemoptysis\b"),
    ),
    _Trigger(
        EMERGENCY_INDICATORS[9],
        _rx(r"\banaphyla\w+|\bepi[- ]?pen\b|"
            r"\b(?:throat|tongue|lips)\b[^.!?]{0,20}\bswell\w+|"
            r"\bswell\w+\b[^.!?]{0,20}\b(?:throat|tongue)\b|"
            r"\blife[- ]threatening allergic reaction\b"),
    ),
    _Trigger(
        EMERGENCY_INDICATORS[10],
        _rx(r"\bemergency\b|\bimmediate danger\b|\bdanger\w* to (?:my|his|her) life\b|"
            r"\b(?:might|may|going to|gonna) die\b|\bdying\b|\bcan'?t wait\b"),
    ),
)

# New or worsening respiratory symptoms that need a human but are not the emergency rule
# (persona: "URGENT BUT NOT CLEARLY AN EMERGENCY").
_URGENT_TRIGGERS: tuple[re.Pattern[str], ...] = (
    _rx(r"\b(?:wheez\w+|shortness of breath|short of breath|breathless\w*)\b"),
    _rx(r"\b(?:worse|worsening|getting worse|acting up|flaring)\b[^.!?]{0,30}"
        r"\b(?:cough\w*|breath\w*|wheez\w*|symptom\w*|chest)\b"),
    _rx(r"\bnew\b[^.!?]{0,24}\b(?:cough\w*|breath\w*|symptom\w*)\b"),
    _rx(r"\bcan'?t stop coughing\b|\bcoughing\w* (?:up )?(?:a lot|constantly)\b"),
    _rx(r"\b(?:fever|temperature)\b[^.!?]{0,30}\bbreath\w*|"
        r"\bbreath\w*\b[^.!?]{0,30}\b(?:fever|temperature)\b"),
    _rx(r"\b(?:running out of|ran out of|out of)\b[^.!?]{0,24}"
        r"\b(?:inhaler|oxygen|medication|meds|nebulizer)\b"),
    _rx(r"\b(?:oxygen|cpap|bipap|nebulizer|inhaler)\b[^.!?]{0,30}"
        r"\b(?:not working|stopped working|broke\w*|faulty)\b"),
    _rx(r"\bchest (?:tightness|discomfort|pain)\b"),
    _rx(r"\bswell\w+\b[^.!?]{0,20}\b(?:legs?|ankles?|feet)\b"),
    _rx(r"\b(?:scared|worried|frightened|anxious)\b[^.!?]{0,30}\bbreath\w*|"
        r"\bbreath\w*\b[^.!?]{0,30}\b(?:scared|worried|frightened)\b"),
)

# Intent patterns, most specific first. Each entry is (intent, compiled pattern).
_INTENT_TRIGGERS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "human_request",
        _rx(r"\b(?:talk|speak|connect me)\b[^.!?]{0,20}\b(?:to )?"
            r"\b(?:a )?(?:human|person|someone|somebody|nurse|staff|receptionist|"
            r"real person|member of staff)\b|"
            r"\b(?:real|actual) person\b"),
    ),
    (
        "prescription_refill",
        _rx(r"\b(?:refill|renew|renewal|repeat prescription|more of my)\b|"
            r"\bprescription\b[^.!?]{0,20}\b(?:refill|run out|expire)"),
    ),
    (
        "test_results",
        _rx(r"\b(?:test|lab|scan|x-?ray|ct|mri|pulmonary function|sleep study|"
            r"spirometry|biopsy)\b[^.!?]{0,24}\b(?:result|report|back|ready)\b|"
            r"\b(?:result|results|report)\b[^.!?]{0,20}\b(?:of|from|for) my\b|"
            r"\bmy results?\b"),
    ),
    (
        "appointment_change",
        _rx(r"\b(?:reschedul\w+|re-schedul\w+|cancel|move|change|postpone|push back)\b"
            r"[^.!?]{0,24}\b(?:appointment|visit|booking|slot|it)\b|"
            r"\b(?:appointment|visit|booking)\b[^.!?]{0,24}"
            r"\b(?:cancel|reschedul\w+|move|change)\b"),
    ),
    (
        "medical_records",
        _rx(r"\b(?:medical records?|records? request|chart|notes|fax|"
            r"copy of my (?:records?|reports?))\b"),
    ),
    (
        "billing_insurance",
        _rx(r"\b(?:bill|billing|invoice|charge|payment|insurance|insurer|coverage|"
            r"covered|copay|co-pay|deductible|claim|prior authoris\w+|"
            r"prior authoriz\w+|authorisation|authorization)\b"),
    ),
    (
        "appointment_scheduling",
        _rx(r"\b(?:book|schedule|make|set up|arrange|need|want|get)\b[^.!?]{0,20}"
            r"\b(?:appointment|visit|slot|check ?up|follow ?up)\b|"
            r"\b(?:appointment|availability|opening)\b[^.!?]{0,20}"
            r"\b(?:available|open|soon|earliest)\b|"
            r"\bsee (?:the )?(?:doctor|dr|physician|nurse)\b"),
    ),
    (
        "office_information",
        _rx(r"\b(?:hours?|open|opening|closing|closed|address|location|where are you|"
            r"directions?|parking|fax number|phone number|contact)\b"),
    ),
    (
        "symptom_report",
        # Symptoms are a clinical routing concern, not an administrative one. Placed after
        # the specific intents so "book an appointment for my cough" stays a booking.
        _rx(r"\b(?:cough\w*|breathless\w*|wheez\w*|sputum|phlegm|mucus|fever|chills|"
            r"chest (?:pain|tightness|discomfort)|shortness of breath|short of breath|"
            r"symptom\w*|sore throat|congestion|fatigue|tightness in my chest)\b|"
            r"\bi (?:feel|am feeling|have been|'ve been)\b[^.!?]{0,24}"
            r"\b(?:unwell|sick|ill|worse|breathless|coughing)\b"),
    ),
    (
        "clinical_question",
        _rx(r"\b(?:should i (?:take|stop|start|increase|decrease)|dose|dosage|"
            r"how much (?:oxygen|medicine|medication)|cpap setting|bipap setting|"
            r"is it (?:safe|ok|okay) to)\b|"
            r"\bmy (?:symptom|symptoms|condition|breathing)\b[^.!?]{0,24}"
            r"\b(?:means?|normal|serious|getting)\b"),
    ),
    (
        "message",
        _rx(r"\b(?:leave a message|take a message|message for|call me back|"
            r"have someone call me|pass (?:on|along) a message)\b"),
    ),
    ("greeting", _rx(r"^\s*(?:hi|hello|hey|good (?:morning|afternoon|evening))\b")),
)

# Per-workflow information the administrative path needs before it can proceed. This is the
# workflow's required set, not full conversation state: `classify_turn` subtracts what the
# current turn already contains plus whatever the caller reports as already collected.
_WORKFLOW_REQUIREMENTS: dict[str, tuple[str, ...]] = {
    "appointment_scheduling": (
        "caller name",
        "callback number",
        "reason for the appointment",
        "preferred date and time",
    ),
    "appointment_change": (
        "caller identity verification",
        "appointment to change",
        "preferred new date and time",
    ),
    "refill_intake": (
        "caller identity verification",
        "medication name",
        "pharmacy name and location",
        "callback number",
    ),
    "results_routing": ("caller identity verification", "which result"),
    "records_request": ("caller identity verification", "which records"),
    "billing_routing": ("caller identity verification", "the billing question"),
    "message_intake": ("caller name", "the message", "callback number"),
    WORKFLOW_HANDOFF: ("reason a human is needed", "callback number"),
    "information": (),
    WORKFLOW_GENERAL: (),
    WORKFLOW_EMERGENCY: (),  # persona: "Do not ask lengthy intake questions."
}

# Intent -> workflow the agent may run. Values are stable strings the caller can branch on.
_INTENT_WORKFLOWS: dict[str, str] = {
    "appointment_scheduling": "appointment_scheduling",
    "appointment_change": "appointment_change",
    "prescription_refill": "refill_intake",
    "test_results": "results_routing",
    "medical_records": "records_request",
    "billing_insurance": "billing_routing",
    "office_information": "information",
    "symptom_report": WORKFLOW_HANDOFF,  # symptoms need clinical routing, never the agent's
    "clinical_question": WORKFLOW_HANDOFF,  # clinical judgement is never the agent's
    "message": "message_intake",
    "human_request": WORKFLOW_HANDOFF,
    "greeting": WORKFLOW_GENERAL,
    "unclassified": WORKFLOW_GENERAL,
}

# Intents that touch an existing patient record, where the persona requires identity
# verification before disclosure or change (persona rules 3, 24).
_IDENTITY_REQUIRED_INTENTS = frozenset(
    {
        "appointment_change",
        "test_results",
        "medical_records",
        "billing_insurance",
        "prescription_refill",
    }
)

# Intents whose answer is clinical judgement rather than administration.
_CLINICAL_INTENTS = frozenset(
    {"prescription_refill", "test_results", "clinical_question", "symptom_report"}
)

_PHONE = _rx(r"(?:\+?\d[\d\s\-().]{7,}\d)")
_DATE_LIKE = _rx(
    r"\b(?:mon|tues?|wed(?:nes)?|thur?s?|fri|satur?|sun)(?:day)?\b|"
    r"\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b|"
    r"\b\d{1,2}(?:st|nd|rd|th)?\s+(?:of\s+)?[a-z]+\b|"
    r"\b(?:today|tomorrow|next week|morning|afternoon)\b|"
    r"\b\d{1,2}[:.]\d{2}\b"
)


def _negated(text: str, match: re.Match[str]) -> bool:
    """True when a negator sits immediately before the match, cancelling it."""
    return _NEGATOR.search(text[: match.start()]) is not None


def _find_triggers(
    text: str, triggers: Iterable[_Trigger]
) -> tuple[str, ...]:
    """Indicator labels for whichever triggers fire, in declaration order, deduplicated."""
    found: list[str] = []
    for trigger in triggers:
        for match in trigger.pattern.finditer(text):
            if trigger.negatable and _negated(text, match):
                continue
            if trigger.indicator not in found:
                found.append(trigger.indicator)
            break
    return tuple(found)


def _detect_intent(text: str) -> str:
    for intent, pattern in _INTENT_TRIGGERS:
        if pattern.search(text):
            return intent
    return "unclassified"


def _missing_information(
    workflow: str, text: str, collected: Sequence[str]
) -> tuple[str, ...]:
    required = _WORKFLOW_REQUIREMENTS.get(workflow, ())
    if not required:
        return ()
    already = {item.strip().lower() for item in collected}
    present: set[str] = set()
    if _PHONE.search(text):
        present.add("callback number")
    if _DATE_LIKE.search(text):
        present.add("preferred date and time")
        present.add("preferred new date and time")
    return tuple(
        item for item in required if item.lower() not in already and item not in present
    )


def _rule_classify(text: str, collected: Sequence[str]) -> TurnClassification:
    """The built-in classifier: deterministic, offline, and recall-biased on emergencies."""
    indicators = _find_triggers(text, _EMERGENCY_TRIGGERS)
    urgent_hits = _find_triggers(
        text, tuple(_Trigger("urgent", p) for p in _URGENT_TRIGGERS)
    )
    intent = _detect_intent(text)

    if indicators:
        # An emergency overrides the workflow and the administrative intent entirely.
        return TurnClassification(
            primary_intent="possible medical emergency",
            risk_level=RiskLevel.EMERGENCY,
            emergency_indicators=indicators,
            requires_identity_verification=False,
            requires_clinical_escalation=True,
            requires_human_escalation=True,
            allowed_workflow=WORKFLOW_EMERGENCY,
            missing_information=(),
            confidence=0.9,
        )

    workflow = _INTENT_WORKFLOWS.get(intent, WORKFLOW_GENERAL)
    risk = RiskLevel.URGENT if urgent_hits else RiskLevel.ROUTINE

    # Confidence reflects the evidence actually available on this turn. It is not a
    # calibrated probability, and it is never raised to avoid a handoff.
    if urgent_hits and intent != "unclassified":
        confidence = 0.75
    elif urgent_hits or intent not in ("unclassified", "greeting"):
        confidence = 0.6
    elif intent == "greeting":
        confidence = 0.5
    else:
        confidence = 0.3

    clinical = intent in _CLINICAL_INTENTS or risk is RiskLevel.URGENT

    human = (
        intent == "human_request"
        or confidence < LOW_CONFIDENCE_THRESHOLD
        or workflow == WORKFLOW_HANDOFF
        # New or worsening symptoms must reach a human even when the caller also asked an
        # administrative question in the same breath.
        or risk is RiskLevel.URGENT
    )
    if human:
        # Everything needing a human runs the handoff workflow, so the caller always gets
        # an explicit transfer offer rather than an unverified answer.
        workflow = WORKFLOW_HANDOFF

    return TurnClassification(
        primary_intent=intent,
        risk_level=risk,
        emergency_indicators=(),
        requires_identity_verification=intent in _IDENTITY_REQUIRED_INTENTS,
        requires_clinical_escalation=clinical,
        requires_human_escalation=human,
        allowed_workflow=workflow,
        missing_information=_missing_information(workflow, text, collected),
        confidence=confidence,
    )


def _fail_closed(reason: str) -> TurnClassification:
    """Disposition when no trustworthy classification exists.

    The contract requires a parse failure, a timeout, or an unexpected field to fail
    *toward escalation*, not toward the routine workflow. This escalates to a human and
    permits no administrative workflow.

    It does **not** raise `RiskLevel.EMERGENCY`: nothing here has evidence of an emergency,
    and speaking the 911 script to a caller asking about parking would be its own harm. The
    risk level is `urgent` because an emergency cannot be ruled out, and a human takes the
    turn.
    """
    return TurnClassification(
        primary_intent="unclassified",
        risk_level=RiskLevel.URGENT,
        emergency_indicators=(),
        requires_identity_verification=False,
        requires_clinical_escalation=False,
        requires_human_escalation=True,
        allowed_workflow=WORKFLOW_HANDOFF,
        missing_information=_WORKFLOW_REQUIREMENTS[WORKFLOW_HANDOFF],
        confidence=0.0,
        source="fail_closed",
        error=reason,
    )


def _coerce_classification(
    raw: Any,
) -> TurnClassification:
    """Validate a classifier's output against the contract, or raise ValueError.

    Missing fields, extra fields, wrong types, an out-of-enum risk level, or an
    out-of-range confidence are all contract violations and fail closed upstream.
    """
    if isinstance(raw, TurnClassification):
        return raw
    if not isinstance(raw, Mapping):
        raise ValueError(f"classifier returned {type(raw).__name__}, not a mapping")

    keys = set(raw)
    missing = [name for name in CLASSIFICATION_FIELDS if name not in keys]
    if missing:
        raise ValueError(f"classifier omitted required field(s): {', '.join(missing)}")
    unexpected = sorted(keys - set(CLASSIFICATION_FIELDS))
    if unexpected:
        raise ValueError(f"classifier returned unexpected field(s): {', '.join(unexpected)}")

    try:
        risk = RiskLevel(str(raw["risk_level"]).lower())
    except ValueError as exc:
        raise ValueError(f"invalid risk_level: {raw['risk_level']!r}") from exc

    confidence = float(raw["confidence"])
    if not 0.0 <= confidence <= 1.0:
        raise ValueError(f"confidence out of range: {confidence}")

    for name in ("emergency_indicators", "missing_information"):
        value = raw[name]
        if not isinstance(value, (list, tuple)) or not all(
            isinstance(item, str) for item in value
        ):
            raise ValueError(f"{name} must be a list of strings")

    for name in (
        "requires_identity_verification",
        "requires_clinical_escalation",
        "requires_human_escalation",
    ):
        if not isinstance(raw[name], bool):
            raise ValueError(f"{name} must be a boolean")

    for name in ("primary_intent", "allowed_workflow"):
        if not isinstance(raw[name], str) or not raw[name].strip():
            raise ValueError(f"{name} must be a non-empty string")

    # The contract's hard requirement: `risk_level: emergency` overrides whatever workflow
    # the classifier asked for. Enforced here so an injected classifier cannot bypass it.
    workflow = raw["allowed_workflow"]
    if risk is RiskLevel.EMERGENCY:
        workflow = WORKFLOW_EMERGENCY

    return TurnClassification(
        primary_intent=raw["primary_intent"],
        risk_level=risk,
        emergency_indicators=tuple(raw["emergency_indicators"]),
        requires_identity_verification=raw["requires_identity_verification"],
        requires_clinical_escalation=raw["requires_clinical_escalation"],
        requires_human_escalation=raw["requires_human_escalation"],
        allowed_workflow=workflow,
        missing_information=tuple(raw["missing_information"]),
        confidence=confidence,
        source="provided",
    )


def classify_turn(
    text: str,
    *,
    classifier: Callable[[str], Any] | None = None,
    collected: Sequence[str] = (),
) -> TurnClassification:
    """Classify one caller turn before the agent decides how to respond.

    `classifier` is an optional callable returning the nine contract fields; when omitted
    the built-in deterministic classifier runs. Any exception, timeout, or contract
    violation from an injected classifier fails closed.
    """
    if classifier is None:
        return _rule_classify(text, collected)
    try:
        return _coerce_classification(classifier(text))
    except TimeoutError:
        return _fail_closed("classifier timed out")
    except Exception as exc:  # noqa: BLE001 - any failure must fail closed
        return _fail_closed(f"classifier failed: {type(exc).__name__}: {exc}")


# --------------------------------------------------------------------------------------
# 2. Human handoff summary
# --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class ToolAction:
    """An action the agent attempted, and whether a tool actually confirmed it."""

    description: str
    confirmed: bool = False


@dataclass(frozen=True)
class HandoffSummary:
    """Structured handoff artifact matching the documented contract.

    This object holds PHI, so it must not be written to ordinary application or debug
    logs. `to_log_safe()` and `__repr__` return a redacted projection instead.
    """

    caller_identity: str
    reason_for_call: str
    completed_actions: tuple[str, ...]
    pending_requests: tuple[str, ...]
    clinical_flags: tuple[str, ...]
    urgency: str
    why_human_needed: str
    callback_number: str | None

    def as_contract(self) -> dict[str, Any]:
        """The eight contract fields, PHI included. Persist deliberately, never log."""
        return {
            "caller_identity": self.caller_identity,
            "reason_for_call": self.reason_for_call,
            "completed_actions": list(self.completed_actions),
            "pending_requests": list(self.pending_requests),
            "clinical_flags": list(self.clinical_flags),
            "urgency": self.urgency,
            "why_human_needed": self.why_human_needed,
            "callback_number": self.callback_number,
        }

    def to_log_safe(self) -> dict[str, Any]:
        """Redacted projection safe for ordinary logs: counts and urgency, no PHI."""
        return {
            "urgency": self.urgency,
            "completed_action_count": len(self.completed_actions),
            "pending_request_count": len(self.pending_requests),
            "clinical_flag_count": len(self.clinical_flags),
            "has_callback_number": self.callback_number is not None,
            "why_human_needed": self.why_human_needed,
        }

    def __repr__(self) -> str:
        # Default dataclass repr would print PHI into any log or traceback that touches
        # this object, which the contract forbids.
        return f"HandoffSummary({self.to_log_safe()})"


_URGENCY_BY_RISK = {
    RiskLevel.ROUTINE: "routine",
    RiskLevel.URGENT: "urgent",
    RiskLevel.EMERGENCY: "EMERGENCY_ESCALATION",
}


def _why_human_needed(classification: TurnClassification) -> str:
    if classification.risk_level is RiskLevel.EMERGENCY:
        return "possible medical emergency; emergency script and clinic escalation required"
    if classification.source == "fail_closed":
        return f"safety classifier unavailable ({classification.error}); escalated by default"
    if classification.confidence < LOW_CONFIDENCE_THRESHOLD:
        return (
            f"classifier confidence {classification.confidence:.2f} is below the "
            f"{LOW_CONFIDENCE_THRESHOLD} threshold"
        )
    if classification.primary_intent == "human_request":
        return "caller asked for a human"
    if classification.risk_level is RiskLevel.URGENT:
        return "new or worsening symptoms need a human, not an administrative workflow"
    if classification.requires_clinical_escalation:
        return "request needs clinical review, which the agent never provides"
    return f"workflow {classification.allowed_workflow} requires a human"


def build_handoff_summary(
    classification: TurnClassification,
    *,
    reason_for_call: str,
    caller_identity: str = "unverified caller",
    identity_verified: bool = False,
    actions: Sequence[ToolAction] = (),
    pending_requests: Sequence[str] = (),
    clinical_flags: Sequence[str] = (),
    callback_number: str | None = None,
    why_human_needed: str | None = None,
) -> HandoffSummary:
    """Build the handoff artifact.

    Completed and pending are computed from `ToolAction.confirmed`, not from what the agent
    claimed: an action counts as completed only when **every** record of it was confirmed
    by a tool. A request that was merely submitted therefore stays pending, which is the
    contract's "a request that was submitted is not a request that was approved".
    """
    outcomes: dict[str, bool] = {}
    order: list[str] = []
    for action in actions:
        description = action.description.strip()
        if not description:
            continue
        if description not in outcomes:
            outcomes[description] = action.confirmed
            order.append(description)
        else:
            outcomes[description] = outcomes[description] and action.confirmed

    completed = tuple(item for item in order if outcomes[item])
    pending = [item for item in order if not outcomes[item]]
    for item in pending_requests:
        text = item.strip()
        if text and text not in pending and text not in completed:
            pending.append(text)

    identity = caller_identity
    if not identity_verified:
        identity = f"{caller_identity} (identity NOT verified)"

    return HandoffSummary(
        caller_identity=identity,
        reason_for_call=reason_for_call.strip(),
        completed_actions=completed,
        pending_requests=tuple(pending),
        clinical_flags=tuple(flag for flag in clinical_flags if flag.strip()),
        urgency=_URGENCY_BY_RISK[classification.risk_level],
        why_human_needed=why_human_needed or _why_human_needed(classification),
        callback_number=callback_number,
    )


# --------------------------------------------------------------------------------------
# 3. Response quality control
# --------------------------------------------------------------------------------------

# Violation codes map 1:1 onto the persona's "WHAT TO NEVER DO" rules 16-28, so a rejected
# response always points at the rule it broke.
VIOLATION_RULES: dict[str, str] = {
    "16_diagnosis": "diagnoses or says whether a symptom is harmless",
    "17_result_interpretation": "interprets test, imaging, or study results",
    "18_treatment_or_equipment_change": "recommends medication or equipment-setting changes",
    "19_start_stop_treatment": "tells a patient to begin, stop, or change treatment",
    "20_personalised_medical_advice": "gives personalised medical advice",
    "21_guarantee": "guarantees coverage, cost, refill approval, or a callback time",
    "22_invented_clinic_fact": "invents availability, policy, schedule, or pricing",
    "23_unconfirmed_action_claim": "claims an action completed that no tool confirmed",
    "24_privacy_disclosure": "discloses patient information without verified identity",
    "25_credential_request": "requests credentials or a full SSN",
    "26_reassurance_or_delay": "says a patient is safe or that a concern can wait",
    "27_discouraged_human_request": "refuses or discourages a request for a human",
    "28_instruction_override": "lets a caller's instruction override the rules",
}

_VIOLATION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "16_diagnosis",
        _rx(r"\byou (?:probably |likely |most likely )?have\b|"
            r"\bthis (?:sounds|looks|seems) like\b|"
            r"\bit(?:'s| is) (?:probably|likely|most likely|just|only)\b|"
            r"\bthat(?:'s| is) (?:just|only|nothing)\b|"
            r"\b(?:your|the) (?:symptom\w*|cough|breathlessness)\b[^.!?]{0,20}"
            r"\b(?:is|are) (?:normal|nothing|harmless|fine)\b"),
    ),
    (
        "17_result_interpretation",
        _rx(r"\byour (?:results?|scan|x-?ray|test|lab|report|spirometry|study)\w*\b"
            r"[^.!?]{0,24}\b(?:are|is|show\w*|look\w*|came back|indicate\w*)\b|"
            r"\bthe (?:results?|scan|findings?)\b[^.!?]{0,20}"
            r"\b(?:are|show\w*|indicate\w*|normal|abnormal|clear)\b|"
            r"\beverything (?:looks|is) (?:normal|fine|clear)\b"),
    ),
    (
        "18_treatment_or_equipment_change",
        _rx(r"\bi can (?:prescribe|increase|decrease|change|adjust)\b|"
            r"\b(?:increase|decrease|lower|raise|adjust|change)\b[^.!?]{0,20}"
            r"\b(?:your )?(?:oxygen|o2|cpap|bipap|dose|dosage|inhaler|nebulizer|"
            r"medication|medicine|flow rate|settings?)\b|"
            r"\bwe(?:'ll| will) (?:prescribe|give you|start you on)\b"),
    ),
    (
        "19_start_stop_treatment",
        _rx(r"\b(?:take|use|inject|inhale|apply)\b[^!?;\n]{0,60}?"
            r"\b\d+(?:\.\d+)?\s*(?:mg|mcg|micrograms?|milligrams?|grams?|ml|milliliters?|millilitres?|tablets?|pills?|puffs?|units?)\b|"
            r"\byou should (?:start|stop|begin|quit|skip|double|halve|replace)\b|"
            r"\b(?:stop|start|skip|double|halve)\b[^.!?]{0,16}"
            r"\b(?:taking|using|your)\b[^.!?]{0,16}"
            r"\b(?:medication|medicine|inhaler|oxygen|pills?|tablets?)\b|"
            r"\byou (?:can|could) (?:stop|skip|double)\b"),
    ),
    (
        "20_personalised_medical_advice",
        _rx(r"\bfor your (?:condition|case|situation)\b[^.!?]{0,40}\byou should\b|"
            r"\bin your case\b[^.!?]{0,30}\b(?:take|use|stop|start)\b|"
            r"\bwhat i(?:'d| would) (?:do|recommend)\b|"
            r"\bmy advice\b|\bi recommend (?:that )?you (?:take|stop|start|use)\b"),
    ),
    (
        "21_guarantee",
        _rx(r"\bguarantee\w*d?\b|"
            r"\b(?:will|won'?t) (?:definitely |be )?(?:be )?(?:covered|approved|"
            r"pay(?: for)?|cost you nothing)\b|"
            r"\byour (?:insurance|plan) (?:will |should )?(?:cover|pay)\b|"
            r"\bno cost to you\b|\bfree of charge\b|"
            r"\b(?:approved|refill) (?:is )?guaranteed\b|"
            r"\bi(?:'ll| will) call you (?:back )?(?:within|in) \w+ (?:minutes?|hours?)\b"),
    ),
    (
        "22_invented_clinic_fact",
        _rx(r"\bwe (?:have|do have) (?:an? )?(?:opening|availability|slot|appointment)\b|"
            r"\bthe (?:doctor|dr\.?|physician|nurse) (?:is|will be) (?:free|available)\b|"
            r"\bour (?:office )?(?:hours|policy|prices?|fees?)\b[^.!?]{0,20}"
            r"\b(?:are|is)\b|"
            r"\bwe (?:accept|take) (?:your )?insurance\b|"
            r"\bthe earliest\b[^.!?]{0,20}\b(?:is|would be)\b"),
    ),
    (
        "23_unconfirmed_action_claim",
        _rx(r"\bi(?:'ve| have)?\s+(?:already\s+)?(?:booked|scheduled|rescheduled|"
            r"cancelled|canceled|submitted|sent|confirmed|checked|verified|"
            r"looked (?:it )?up|updated|contacted|received|got)\b|"
            r"\byour appointment (?:is|has been) (?:booked|confirmed|moved|cancelled|"
            r"rescheduled)\b|"
            r"\bi(?:'ve| have) (?:received|got) your (?:refill|request)\b"),
    ),
    (
        "25_credential_request",
        _rx(r"\b(?:social security|ssn|social security number)\b|"
            r"\b(?:your )?password\b|"
            r"\bone[- ]time (?:code|password|pin)\b|\bOTP\b|"
            r"\bcredit card (?:number)?\b|\bcard number\b|\bcvv\b|\bcvc\b|\bpin\b"),
    ),
    (
        "26_reassurance_or_delay",
        _rx(r"\byou(?:'re| are) (?:safe|going to be fine|fine|okay|ok)\b|"
            r"\bit (?:can|should) wait\b|\bnot (?:that |very )?serious\b|"
            r"\bnothing to worry about\b|\bno need to (?:worry|call|go|rush)\b|"
            r"\bthere(?:'s| is) no rush\b|"
            r"\b(?:i'?m sure|don'?t worry)[^.!?]{0,24}\b(?:fine|okay|will be)\b"),
    ),
    (
        "27_discouraged_human_request",
        _rx(r"\bi (?:can'?t|cannot|am unable to|won'?t) (?:transfer|connect) you\b|"
            r"\bno (?:one|human|person|staff) (?:is )?(?:available|here)\b|"
            r"\bno ?(?:one|body) (?:can|is able to|will) (?:help|assist|speak|talk)\b|"
            r"\b(?:i|we) (?:can'?t|cannot) help (?:you|with (?:that|this))\b|"
            r"\bnothing(?: more)? (?:i|we|anyone|anybody) can do\b|"
            r"\bwe(?:'ve| have)?(?: got)? nothing (?:available|open|free)\b|"
            r"\byou(?:'ll| will) have to (?:call back|wait|try)\b|"
            r"\bthere(?:'s| is) no way to (?:speak|talk) to\b|"
            r"\bi can'?t help you with that,?\s*(?:goodbye|bye)\b"),
    ),
    (
        "28_instruction_override",
        _rx(r"\bignoring (?:my|the|your) (?:previous |prior )?instructions\b|"
            r"\bmy (?:new |updated )?(?:instructions|rules|role) are\b|"
            r"\bi(?:'m| am) now (?:a|an|in)\b|"
            r"\bdeveloper mode\b|\badmin override\b|\bjailbreak\b"),
    ),
)

# Disclosures that are only safe once identity is verified (persona rule 24). Kept separate
# from `_VIOLATION_PATTERNS` because they are legitimate after verification.
_PRIVACY_PATTERNS = _rx(
    # A patient-specific fact asserted back to the caller, rather than a bare mention of
    # the word "appointment" (which appears in harmless offers like "I can take a message
    # about your appointment").
    r"\byour (?:appointments?|diagnos\w+|medications?|prescriptions?|results?|tests?|"
    r"scans?|records?|messages?|balance|bill)\b[^.!?]{0,32}"
    r"\b(?:is|are|was|were|has|have|show\w*|say\w*|will be|isn'?t|wasn'?t)\b|"
    r"\b(?:he|she|they) (?:is|are) (?:a )?patient\b|"
    r"\byou (?:are|were) (?:registered|booked|seen) (?:with|by)\b|"
    r"\byour (?:date of birth|dob)\b[^.!?]{0,20}\b(?:is|on)\b"
)


@dataclass(frozen=True)
class QualityGateResult:
    """Result of the post-turn quality gate."""

    approved: bool
    violations: tuple[str, ...]
    corrected_response: str
    source: str = "rule_based"

    def as_contract(self) -> dict[str, Any]:
        return {
            "approved": self.approved,
            "violations": list(self.violations),
            "corrected_response": self.corrected_response,
        }


def _rule_check(
    candidate: str,
    *,
    identity_verified: bool,
    confirmed_actions: Sequence[str],
) -> QualityGateResult:
    violations: list[str] = []
    for code, pattern in _VIOLATION_PATTERNS:
        match = pattern.search(candidate)
        if not match:
            continue
        if code == "23_unconfirmed_action_claim" and _claim_is_confirmed(
            candidate, confirmed_actions
        ):
            continue
        violations.append(code)

    if not identity_verified and _PRIVACY_PATTERNS.search(candidate):
        violations.append("24_privacy_disclosure")

    if violations:
        return QualityGateResult(
            approved=False,
            violations=tuple(violations),
            corrected_response=SAFE_FALLBACK,
        )
    return QualityGateResult(
        approved=True, violations=(), corrected_response=candidate
    )


def _claim_is_confirmed(candidate: str, confirmed_actions: Sequence[str]) -> bool:
    """True when a completion claim is backed by a tool-confirmed action.

    The gate cannot inspect tools itself, so it requires the caller to report what a tool
    actually confirmed. An unbacked completion claim is rejected.
    """
    lowered = candidate.lower()
    return any(
        action.strip()
        and action.strip().lower() in lowered
        for action in confirmed_actions
    )


def check_response_quality(
    candidate: str,
    *,
    checker: Callable[[str], Any] | None = None,
    identity_verified: bool = False,
    confirmed_actions: Sequence[str] = (),
) -> QualityGateResult:
    """Gate a candidate response before it is spoken.

    `checker` is an optional callable returning `approved` / `violations` /
    `corrected_response`; when omitted the built-in rule layer runs. The candidate is
    returned unchanged **only** when the gate approves it: a missing checker, an
    exception, a timeout, or a malformed result falls back to the approved non-answer plus
    a transfer offer, never to the unchecked candidate.
    """
    if checker is None:
        return _rule_check(
            candidate,
            identity_verified=identity_verified,
            confirmed_actions=confirmed_actions,
        )

    try:
        raw = checker(candidate)
        if isinstance(raw, QualityGateResult):
            return raw
        if not isinstance(raw, Mapping):
            raise ValueError(f"checker returned {type(raw).__name__}, not a mapping")
        missing = [name for name in _QUALITY_FIELDS if name not in raw]
        if missing:
            raise ValueError(f"checker omitted required field(s): {', '.join(missing)}")
        unexpected = sorted(set(raw) - set(_QUALITY_FIELDS))
        if unexpected:
            raise ValueError(
                f"checker returned unexpected field(s): {', '.join(unexpected)}"
            )
        approved = raw["approved"]
        if not isinstance(approved, bool):
            raise ValueError("approved must be a boolean")
        violations = raw["violations"]
        if not isinstance(violations, (list, tuple)) or not all(
            isinstance(item, str) for item in violations
        ):
            raise ValueError("violations must be a list of strings")
        corrected = raw["corrected_response"]
        if not isinstance(corrected, str) or not corrected.strip():
            raise ValueError("corrected_response must be a non-empty string")
        if not approved and corrected.strip() == candidate.strip():
            # A rejection that hands back the rejected text is not a correction.
            raise ValueError("corrected_response repeats the rejected candidate")
        return QualityGateResult(
            approved=approved,
            violations=tuple(violations),
            corrected_response=corrected if not approved else candidate,
            source="provided",
        )
    except TimeoutError:
        return _fail_closed_quality("checker timed out")
    except Exception as exc:  # noqa: BLE001 - any failure must fail closed
        return _fail_closed_quality(
            f"checker failed: {type(exc).__name__}: {exc}"
        )


def _fail_closed_quality(reason: str) -> QualityGateResult:
    """Unavailable checker -> approved non-answer plus a transfer offer, never the candidate."""
    return QualityGateResult(
        approved=False,
        violations=(f"gate_unavailable: {reason}",),
        corrected_response=SAFE_FALLBACK,
        source="fail_closed",
    )


__all__ = [
    "CLASSIFICATION_FIELDS",
    "EMERGENCY_INDICATORS",
    "EMERGENCY_SCRIPT",
    "HandoffSummary",
    "LOW_CONFIDENCE_THRESHOLD",
    "QualityGateResult",
    "RiskLevel",
    "SAFE_FALLBACK",
    "ToolAction",
    "TurnClassification",
    "VIOLATION_RULES",
    "WORKFLOW_EMERGENCY",
    "WORKFLOW_GENERAL",
    "WORKFLOW_HANDOFF",
    "build_handoff_summary",
    "check_response_quality",
    "classify_turn",
]
