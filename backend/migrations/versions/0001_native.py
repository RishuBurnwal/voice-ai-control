"""Native SQLite baseline; frozen legacy table definitions."""
from alembic import op
from sqlalchemy import inspect
revision = "0001_native"
down_revision = None
branch_labels = None
depends_on = None

STATEMENTS = ('\n'
 '    CREATE TABLE IF NOT EXISTS schema_migrations (\n'
 '        version INTEGER PRIMARY KEY,\n'
 "        applied_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))\n"
 '    )\n'
 '    ',
 '\n'
 '    CREATE TABLE IF NOT EXISTS agents (\n'
 '        id TEXT PRIMARY KEY,\n'
 '        name TEXT NOT NULL,\n'
 "        company_name TEXT NOT NULL DEFAULT '',\n"
 "        role TEXT NOT NULL DEFAULT '',\n"
 "        language TEXT NOT NULL DEFAULT 'en-US',\n"
 "        personality TEXT NOT NULL DEFAULT '',\n"
 "        system_prompt TEXT NOT NULL DEFAULT '',\n"
 "        greeting TEXT NOT NULL DEFAULT '',\n"
 "        instructions TEXT NOT NULL DEFAULT '',\n"
 "        objectives TEXT NOT NULL DEFAULT '',\n"
 "        fallback_message TEXT NOT NULL DEFAULT '',\n"
 "        closing_message TEXT NOT NULL DEFAULT '',\n"
 "        voice_provider TEXT NOT NULL DEFAULT 'deepgram',\n"
 "        voice_id TEXT NOT NULL DEFAULT '',\n"
 "        llm_provider TEXT NOT NULL DEFAULT 'openai',\n"
 "        llm_model TEXT NOT NULL DEFAULT 'gpt-4.1-mini',\n"
 '        temperature DOUBLE PRECISION NOT NULL DEFAULT 0.4,\n'
 '        max_duration_seconds INTEGER NOT NULL DEFAULT 600,\n'
 "        updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))\n"
 '    )\n'
 '    ',
 '\n'
 '    CREATE TABLE IF NOT EXISTS calls (\n'
 '        id TEXT PRIMARY KEY,\n'
 '        correlation_id TEXT NOT NULL UNIQUE,\n'
 '        provider TEXT NOT NULL,\n'
 '        provider_call_id TEXT,\n'
 '        direction TEXT NOT NULL,\n'
 '        from_number TEXT NOT NULL,\n'
 '        to_number TEXT NOT NULL,\n'
 '        status TEXT NOT NULL,\n'
 "        outcome TEXT NOT NULL DEFAULT '',\n"
 '        agent_id TEXT,\n'
 "        started_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),\n"
 '        answered_at TEXT,\n'
 '        ended_at TEXT,\n'
 '        duration INTEGER NOT NULL DEFAULT 0,\n'
 "        termination_reason TEXT NOT NULL DEFAULT '',\n"
 "        error TEXT NOT NULL DEFAULT ''\n"
 '    )\n'
 '    ',
 '\n'
 '    CREATE TABLE IF NOT EXISTS transcript_turns (\n'
 '        id INTEGER PRIMARY KEY,\n'
 '        call_id TEXT NOT NULL REFERENCES calls(id) ON DELETE CASCADE,\n'
 '        speaker TEXT NOT NULL,\n'
 '        text TEXT NOT NULL,\n'
 "        at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))\n"
 '    )\n'
 '    ',
 '\n'
 '    CREATE TABLE IF NOT EXISTS appointments (\n'
 '        id TEXT PRIMARY KEY,\n'
 '        call_id TEXT REFERENCES calls(id) ON DELETE SET NULL,\n'
 '        caller_name TEXT NOT NULL,\n'
 '        phone TEXT NOT NULL,\n'
 '        requested_at TEXT NOT NULL,\n'
 '        purpose TEXT NOT NULL,\n'
 "        created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))\n"
 '    )\n'
 '    ',
 '\n'
 '    CREATE TABLE IF NOT EXISTS agent_knowledge (\n'
 '        id TEXT PRIMARY KEY,\n'
 "        agent_id TEXT NOT NULL DEFAULT 'default',\n"
 '        topic TEXT NOT NULL,\n'
 '        content TEXT NOT NULL,\n'
 "        created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))\n"
 '    )\n'
 '    ',
 '\n'
 '    CREATE TABLE IF NOT EXISTS agent_memory (\n'
 '        id TEXT PRIMARY KEY,\n'
 "        agent_id TEXT NOT NULL DEFAULT 'default',\n"
 "        caller_number TEXT NOT NULL DEFAULT '',\n"
 '        note TEXT NOT NULL,\n'
 "        created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))\n"
 '    )\n'
 '    ',
 '\n    CREATE INDEX IF NOT EXISTS calls_started_at_idx ON calls (started_at DESC)\n    ')
SOUL_COLUMNS = (('identity_statement', "TEXT NOT NULL DEFAULT ''"),
 ('purpose', "TEXT NOT NULL DEFAULT ''"),
 ('tone', "TEXT NOT NULL DEFAULT ''"),
 ('rules', "TEXT NOT NULL DEFAULT ''"),
 ('limitations', "TEXT NOT NULL DEFAULT ''"),
 ('escalation_policy', "TEXT NOT NULL DEFAULT ''"),
 ('knowledge_notes', "TEXT NOT NULL DEFAULT ''"),
 ('memory_enabled', 'BOOLEAN NOT NULL DEFAULT TRUE'))

def upgrade():
    connection = op.get_bind()
    for statement in STATEMENTS:
        connection.exec_driver_sql(statement)
    existing = {column["name"] for column in inspect(connection).get_columns("agents")}
    for name, ddl in SOUL_COLUMNS:
        if name not in existing:
            connection.exec_driver_sql(f"ALTER TABLE agents ADD COLUMN {name} {ddl}")
    connection.exec_driver_sql("INSERT INTO schema_migrations (version) VALUES (2) ON CONFLICT DO NOTHING")


def downgrade():
    raise RuntimeError("Restore a verified backup to downgrade; automatic data deletion is disabled")
