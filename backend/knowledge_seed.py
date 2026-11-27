"""Seed the agent's knowledge base from the markdown documents in `data/knowledge`.

The dashboard manages knowledge rows, so this only ever runs for an agent that has none:
an operator's edits and deletions are never overwritten on restart.
"""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

KNOWLEDGE_DIR = Path("data/knowledge")
DOCUMENT_TITLE_PREFIX = "# "


def documents(root: Path | None = None) -> list[Path]:
    directory = root if root is not None else KNOWLEDGE_DIR
    if not directory.is_dir():
        return []
    return sorted(directory.glob("*.md"))


def split_sections(text: str) -> list[tuple[str, str]]:
    """Split a markdown document into (topic, body) pairs at `## ` headings."""
    sections: list[tuple[str, list[str]]] = []
    topic: str | None = None

    for line in text.splitlines():
        stripped = line.strip()
        if line.startswith("## "):
            topic = line[3:].strip()
            sections.append((topic, []))
        elif line.startswith(DOCUMENT_TITLE_PREFIX):
            topic = line[2:].strip()
            sections.append((topic, []))
        elif sections and topic is not None:
            sections[-1][1].append(line)
        elif stripped:
            sections.append((stripped, []))

    return [
        (name, "\n".join(body).strip())
        for name, body in sections
        if name and "\n".join(body).strip()
    ]


def entries(root: Path | None = None) -> list[tuple[str, str]]:
    """Every (topic, body) pair across all knowledge documents, in file order."""
    collected: list[tuple[str, str]] = []
    for path in documents(root):
        collected.extend(split_sections(path.read_text(encoding="utf-8")))
    return collected


def seed_knowledge(pool, agent_id: str = "default", root: Path | None = None) -> int:
    """Insert the bundled knowledge for an agent that has none. Returns rows inserted."""
    collected = entries(root)
    if not collected:
        return 0
    with pool.connection() as connection:
        existing = connection.execute(
            "SELECT COUNT(*) FROM agent_knowledge WHERE agent_id = %s", (agent_id,)
        ).fetchone()
        if existing and existing[0]:
            return 0
        for topic, body in collected:
            connection.execute(
                """
                INSERT INTO agent_knowledge (id, agent_id, topic, content)
                VALUES (%s, %s, %s, %s)
                """,
                (str(uuid4()), agent_id, topic, body),
            )
    return len(collected)
