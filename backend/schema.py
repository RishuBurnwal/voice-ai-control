"""Additive PostgreSQL schema for agents, calls, transcripts, and appointments."""

SCHEMA_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS schema_migrations (
        version INTEGER PRIMARY KEY,
        applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS agents (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        company_name TEXT NOT NULL DEFAULT '',
        role TEXT NOT NULL DEFAULT '',
        language TEXT NOT NULL DEFAULT 'en-US',
        personality TEXT NOT NULL DEFAULT '',
        system_prompt TEXT NOT NULL DEFAULT '',
        greeting TEXT NOT NULL DEFAULT '',
        instructions TEXT NOT NULL DEFAULT '',
        objectives TEXT NOT NULL DEFAULT '',
        fallback_message TEXT NOT NULL DEFAULT '',
        closing_message TEXT NOT NULL DEFAULT '',
        voice_provider TEXT NOT NULL DEFAULT 'deepgram',
        voice_id TEXT NOT NULL DEFAULT '',
        llm_provider TEXT NOT NULL DEFAULT 'openai',
        llm_model TEXT NOT NULL DEFAULT 'gpt-4.1-mini',
        temperature DOUBLE PRECISION NOT NULL DEFAULT 0.4,
        max_duration_seconds INTEGER NOT NULL DEFAULT 600,
        updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS calls (
        id TEXT PRIMARY KEY,
        correlation_id TEXT NOT NULL UNIQUE,
        provider TEXT NOT NULL,
        provider_call_id TEXT,
        direction TEXT NOT NULL,
        from_number TEXT NOT NULL,
        to_number TEXT NOT NULL,
        status TEXT NOT NULL,
        outcome TEXT NOT NULL DEFAULT '',
        agent_id TEXT,
        started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        answered_at TIMESTAMPTZ,
        ended_at TIMESTAMPTZ,
        duration INTEGER NOT NULL DEFAULT 0,
        termination_reason TEXT NOT NULL DEFAULT '',
        error TEXT NOT NULL DEFAULT ''
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS transcript_turns (
        id BIGSERIAL PRIMARY KEY,
        call_id TEXT NOT NULL REFERENCES calls(id) ON DELETE CASCADE,
        speaker TEXT NOT NULL,
        text TEXT NOT NULL,
        at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS appointments (
        id TEXT PRIMARY KEY,
        call_id TEXT REFERENCES calls(id) ON DELETE SET NULL,
        caller_name TEXT NOT NULL,
        phone TEXT NOT NULL,
        requested_at TIMESTAMPTZ NOT NULL,
        purpose TEXT NOT NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS agent_knowledge (
        id TEXT PRIMARY KEY,
        agent_id TEXT NOT NULL DEFAULT 'default',
        topic TEXT NOT NULL,
        content TEXT NOT NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS agent_memory (
        id TEXT PRIMARY KEY,
        agent_id TEXT NOT NULL DEFAULT 'default',
        caller_number TEXT NOT NULL DEFAULT '',
        note TEXT NOT NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS calls_started_at_idx ON calls (started_at DESC)
    """,
)

# Applied after CREATE TABLE so existing databases gain the soul columns.
SOUL_COLUMNS = (
    ("prompt_mode", "TEXT NOT NULL DEFAULT 'structured'"),
    ("identity_statement", "TEXT NOT NULL DEFAULT ''"),
    ("purpose", "TEXT NOT NULL DEFAULT ''"),
    ("tone", "TEXT NOT NULL DEFAULT ''"),
    ("rules", "TEXT NOT NULL DEFAULT ''"),
    ("limitations", "TEXT NOT NULL DEFAULT ''"),
    ("escalation_policy", "TEXT NOT NULL DEFAULT ''"),
    ("knowledge_notes", "TEXT NOT NULL DEFAULT ''"),
    ("memory_enabled", "BOOLEAN NOT NULL DEFAULT TRUE"),
)


def apply_schema(pool) -> None:
    from backend.knowledge_seed import seed_knowledge
    from backend.soul_store import DEFAULT_SOUL, LEGACY_DEFAULT_PROMPTS, SEED_COLUMNS

    sqlite = getattr(pool, "dialect", None) == "sqlite"
    if sqlite:
        pool.migrate()
    with pool.connection() as connection:
        with connection.transaction():
            if not sqlite:
                for statement in SCHEMA_STATEMENTS:
                    connection.execute(statement)
                for name, ddl in SOUL_COLUMNS:
                    connection.execute(f"ALTER TABLE agents ADD COLUMN IF NOT EXISTS {name} {ddl}")
                # Columns that only ever held a hosted assistant's id and push time. Dropping
                # them clears the last trace from a database created before the removal, not
                # just from a fresh install.
                for retired in ("vapi_assistant_id", "last_pushed_at"):
                    connection.execute(f"ALTER TABLE agents DROP COLUMN IF EXISTS {retired}")
                connection.execute(
                    "INSERT INTO schema_migrations (version) VALUES (2) ON CONFLICT DO NOTHING"
                )
            # A model object needs both a provider and a model name; a provider with no
            # name makes every request fail, so repair any row left without one.
            connection.execute(
                """
                UPDATE agents SET llm_model = 'gpt-4.1-mini'
                WHERE id = 'default' AND COALESCE(llm_model, '') = ''
                """
            )
            columns = ", ".join(SEED_COLUMNS)
            placeholders = ", ".join(["%s"] * len(SEED_COLUMNS))
            connection.execute(
                f"INSERT INTO agents ({columns}) VALUES ({placeholders}) "
                "ON CONFLICT (id) DO NOTHING",
                tuple(DEFAULT_SOUL[column] for column in SEED_COLUMNS),
            )
            # Refresh a stock row that still carries a superseded default prompt. A row an
            # operator has edited never matches, so their wording survives the upgrade.
            updatable = [column for column in SEED_COLUMNS if column != "id"]
            assignments = ", ".join(f"{column} = %s" for column in updatable)
            for legacy in LEGACY_DEFAULT_PROMPTS:
                connection.execute(
                    f"UPDATE agents SET {assignments}, updated_at = NOW() "
                    "WHERE id = 'default' AND system_prompt = %s",
                    tuple(DEFAULT_SOUL[column] for column in updatable) + (legacy,),
                )

    seed_knowledge(pool)
