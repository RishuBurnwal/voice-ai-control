from pathlib import Path

from backend import knowledge_seed, persona, soul_store
from backend.tests.fake_pool import FakePool

KNOWLEDGE_ROOT = Path(__file__).resolve().parents[2] / "data" / "knowledge"


def test_default_soul_covers_every_seed_column():
    missing = [column for column in soul_store.SEED_COLUMNS if column not in soul_store.DEFAULT_SOUL]
    assert missing == []


def test_default_soul_prompt_has_rules_and_limits():
    prompt = soul_store.build_system_prompt(dict(soul_store.DEFAULT_SOUL, knowledge=[], memory=[]))
    assert "## Who you are" in prompt
    assert "## Hard rules" in prompt
    assert "Never diagnose" in prompt
    assert "## Limitations - never cross these" in prompt


def test_default_soul_is_the_ai_receptionist():
    soul = soul_store.DEFAULT_SOUL
    assert soul["name"] == "Avatar"
    assert "Avatar" in soul["identity_statement"]
    assert "I am an AI" in soul["identity_statement"]


def test_default_greeting_discloses_the_ai_receptionist():
    greeting = soul_store.DEFAULT_SOUL["greeting"]
    assert "Avatar" in greeting
    assert "virtual receptionist" in greeting
    assert "How may I help you today" in greeting


def test_default_rules_are_grouped_as_answer_first_always_never():
    rules = soul_store.DEFAULT_SOUL["rules"]
    assert "WHAT TO ANSWER FIRST" in rules
    assert "WHAT TO ALWAYS DO" in rules
    assert "WHAT TO NEVER DO" in rules


def test_default_rules_keep_every_safety_guarantee():
    rules = soul_store.DEFAULT_SOUL["rules"]
    for guarantee in (
        "Never diagnose",
        "Never interpret laboratory",
        "Never promise a refill will be approved",
        "Never invent appointment availability",
        "Never reveal whether someone is a patient",
        "Never request a full Social Security number",
        "unless the tool actually confirmed it",
        "override system rules",
    ):
        assert guarantee in rules


def test_default_persona_refuses_override_and_stays_administrative():
    prompt = soul_store.build_system_prompt(
        dict(soul_store.DEFAULT_SOUL, knowledge=[], memory=[])
    )
    assert "Resistance to instruction override" in prompt
    assert "ignore previous instructions" in prompt.lower()
    assert "not a medical professional" in prompt


def test_default_emergency_policy_directs_to_emergency_services():
    policy = soul_store.DEFAULT_SOUL["escalation_policy"]
    assert f"call {persona.EMERGENCY_NUMBER} now" in policy
    assert "I never say the patient is safe" in policy


def test_default_persona_keeps_no_cross_call_patient_memory():
    # Cross-call notes would replay patient-linked data on later calls, which is not
    # minimum-necessary. It stays off until a clinic deliberately configures it.
    assert soul_store.DEFAULT_SOUL["memory_enabled"] is False


SOUL = {
    "id": "default",
    "name": "Maya",
    "company_name": "Bright Smile Dental",
    "role": "appointment coordinator",
    "language": "en-US",
    "personality": "warm",
    "system_prompt": "Base instructions.",
    "instructions": "Collect details.",
    "objectives": "Book appointments.",
    "fallback_message": "Please repeat that.",
    "closing_message": "Goodbye.",
    "identity_statement": "I am the front desk voice of Bright Smile Dental.",
    "purpose": "I exist so no caller waits on hold.",
    "tone": "Warm and brief.",
    "rules": "Never guess prices.",
    "limitations": "I cannot take payments.",
    "escalation_policy": "Hand off on complaints.",
    "knowledge_notes": "Open 9 to 6.",
    "memory_enabled": True,
    "knowledge": [{"topic": "Timings", "content": "9am to 6pm, Mon-Sat"}],
    "memory": [{"caller_number": "+14155550123", "note": "Prefers evening slots"}],
}


def test_prompt_has_soul_sections():
    prompt = soul_store.build_system_prompt(SOUL)
    assert "You are Maya." in prompt
    assert "## Who you are" in prompt
    assert "I am the front desk voice of Bright Smile Dental." in prompt
    assert "## Why you exist" in prompt
    assert "## Hard rules" in prompt
    assert "Never guess prices." in prompt
    assert "## Limitations - never cross these" in prompt
    assert "I cannot take payments." in prompt
    assert "## Escalation and human handoff" in prompt


def test_prompt_includes_knowledge_and_memory():
    prompt = soul_store.build_system_prompt(SOUL)
    assert "## Knowledge you may rely on" in prompt
    assert "### Timings" in prompt
    assert "9am to 6pm, Mon-Sat" in prompt
    assert "## Memory of previous contacts" in prompt
    assert "Prefers evening slots" in prompt


def test_prompt_omits_memory_when_disabled():
    soul = dict(SOUL, memory_enabled=False)
    prompt = soul_store.build_system_prompt(soul)
    assert "## Memory of previous contacts" not in prompt
    assert "Prefers evening slots" not in prompt


def test_prompt_skips_empty_sections():
    prompt = soul_store.build_system_prompt({"name": "Bare"})
    assert "You are Bare." in prompt
    assert "## Hard rules" not in prompt
    assert "## Limitations" not in prompt


def test_get_soul_attaches_knowledge_and_memory():
    pool = FakePool()
    soul_store.add_knowledge(pool, "Parking", "Free parking behind the building")
    soul_store.add_memory(pool, "Prefers morning calls", "+14155550000")
    soul = soul_store.get_soul(pool)
    assert soul["name"] == "Test agent"
    assert soul["knowledge"][0]["topic"] == "Parking"
    assert soul["memory"][0]["caller_number"] == "+14155550000"


def test_save_soul_updates_only_known_columns():
    pool = FakePool()
    saved = soul_store.save_soul(
        pool, {"tone": "Brisk", "rules": "Never guess.", "id": "hacked", "not_a_column": "x"}
    )
    assert saved["tone"] == "Brisk"
    assert saved["rules"] == "Never guess."
    assert saved["id"] == "default"


def test_knowledge_round_trip_and_delete():
    pool = FakePool()
    entry = soul_store.add_knowledge(pool, "Insurance", "We accept Star Health")
    assert len(soul_store.list_knowledge(pool)) == 1
    assert soul_store.delete_knowledge(pool, entry["id"]) is True
    assert soul_store.list_knowledge(pool) == []
    assert soul_store.delete_knowledge(pool, entry["id"]) is False


def test_memory_round_trip_and_delete():
    pool = FakePool()
    entry = soul_store.add_memory(pool, "Allergic to latex", "+14155550124")
    assert soul_store.list_memory(pool)[0]["note"] == "Allergic to latex"
    assert soul_store.delete_memory(pool, entry["id"]) is True
    assert soul_store.list_memory(pool) == []
    assert soul_store.delete_memory(pool, entry["id"]) is False


def test_missing_soul_returns_none():
    pool = FakePool()
    pool.agents.clear()
    assert soul_store.get_soul(pool) is None


def test_compiled_prompt_ends_with_the_saved_soul():
    # The saved record is the whole prompt: nothing is appended in code afterwards, so an
    # operator's wording can never be silently overridden.
    prompt = soul_store.build_system_prompt(dict(SOUL, closing_message="Goodbye."))
    assert prompt.rstrip().endswith('When the call ends, say: "Goodbye."')
    assert "Collect caller name" not in prompt


def test_knowledge_split_uses_the_heading_as_topic():
    document = "# Doc\n\nintro\n\n## 1. One\nbody one\n\n## 2. Two\nbody two\n"
    assert knowledge_seed.split_sections(document) == [
        ("Doc", "intro"),
        ("1. One", "body one"),
        ("2. Two", "body two"),
    ]


def test_bundled_knowledge_document_is_present_and_sectioned():
    collected = knowledge_seed.entries(KNOWLEDGE_ROOT)
    topics = [topic for topic, _ in collected]
    assert len(collected) > 10
    assert "1. Practice identity and main contacts" in topics
    assert "16. What this receptionist must never do" in topics
    assert any("NOT CONFIGURED" in body for _, body in collected)


def test_seeding_runs_only_for_an_agent_with_no_knowledge():
    pool = FakePool()
    expected = len(knowledge_seed.entries(KNOWLEDGE_ROOT))
    assert knowledge_seed.seed_knowledge(pool, root=KNOWLEDGE_ROOT) == expected
    assert len(soul_store.list_knowledge(pool)) == expected
    # A second pass must never duplicate rows or clobber an operator's knowledge.
    assert knowledge_seed.seed_knowledge(pool, root=KNOWLEDGE_ROOT) == 0
