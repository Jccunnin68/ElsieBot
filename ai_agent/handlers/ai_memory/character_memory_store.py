"""PostgreSQL storage for Elsie's persistent character memories, memory nodes, and interaction logs."""

import re
from typing import Any, Dict, List, Optional

from psycopg2.extras import RealDictCursor


def normalize_character_key(name: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "_", (name or "").strip().lower()).strip("_")
    return cleaned


def score_to_demeanor_label(score: float) -> str:
    if score <= -55:
        return "hostile"
    if score <= -25:
        return "cold"
    if score <= -10:
        return "wary"
    if score < 15:
        return "neutral"
    if score < 40:
        return "friendly"
    if score < 70:
        return "warm"
    return "close"


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS character_memories (
    id SERIAL PRIMARY KEY,
    character_key TEXT UNIQUE NOT NULL,
    display_name TEXT NOT NULL,
    aliases TEXT[] NOT NULL DEFAULT '{}',
    demeanor_score REAL NOT NULL DEFAULT 0.0,
    demeanor_label TEXT NOT NULL DEFAULT 'neutral',
    demeanor_notes TEXT NOT NULL DEFAULT '',
    summary TEXT NOT NULL DEFAULT '',
    interaction_count INTEGER NOT NULL DEFAULT 0,
    first_seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_interaction_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS character_interaction_logs (
    id SERIAL PRIMARY KEY,
    character_id INTEGER NOT NULL REFERENCES character_memories(id) ON DELETE CASCADE,
    channel_id TEXT,
    mode TEXT NOT NULL DEFAULT 'standard',
    user_message TEXT NOT NULL,
    elsie_response TEXT NOT NULL,
    sentiment_tag TEXT NOT NULL DEFAULT 'neutral',
    demeanor_delta REAL NOT NULL DEFAULT 0.0,
    demeanor_after REAL NOT NULL DEFAULT 0.0,
    reason TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_char_logs_character_created
    ON character_interaction_logs (character_id, created_at DESC);

CREATE TABLE IF NOT EXISTS character_memory_nodes (
    id SERIAL PRIMARY KEY,
    character_id INTEGER NOT NULL REFERENCES character_memories(id) ON DELETE CASCADE,
    log_id INTEGER REFERENCES character_interaction_logs(id) ON DELETE SET NULL,
    node_type TEXT NOT NULL DEFAULT 'fact',
    content TEXT NOT NULL,
    emotional_valence REAL NOT NULL DEFAULT 0.0,
    importance REAL NOT NULL DEFAULT 0.5,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_char_nodes_character_importance
    ON character_memory_nodes (character_id, importance DESC, created_at DESC);

CREATE TABLE IF NOT EXISTS channel_conversation_log (
    id SERIAL PRIMARY KEY,
    channel_id TEXT NOT NULL,
    role TEXT NOT NULL,
    author TEXT,
    content TEXT NOT NULL,
    mode TEXT NOT NULL DEFAULT 'standard',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_channel_conv_channel_created
    ON channel_conversation_log (channel_id, id DESC);
"""


class CharacterMemoryStore:
    """Thin PostgreSQL data-access layer for Elsie's character memory tables."""

    def __init__(self, db_controller=None):
        self._db = db_controller
        self._schema_ready = False

    @property
    def db(self):
        if self._db is None:
            from handlers.service_container import get_db_controller
            self._db = get_db_controller()
        return self._db

    def ensure_schema(self) -> None:
        if self._schema_ready:
            return
        with self.db.get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(SCHEMA_SQL)
            conn.commit()
        self._schema_ready = True
        print("✓ Character memory PostgreSQL tables verified")

    def get_or_create_character(self, display_name: str) -> Dict[str, Any]:
        self.ensure_schema()
        clean_name = (display_name or "").strip()
        key = normalize_character_key(clean_name)
        if not key:
            raise ValueError("Cannot create character memory with empty name")

        with self.db.get_connection() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(
                    """
                    SELECT * FROM character_memories
                    WHERE character_key = %s
                       OR LOWER(display_name) = LOWER(%s)
                       OR LOWER(%s) = ANY(SELECT LOWER(a) FROM unnest(aliases) AS a)
                    LIMIT 1
                    """,
                    (key, clean_name, clean_name),
                )
                row = cur.fetchone()
                if row:
                    return dict(row)

                cur.execute(
                    """
                    INSERT INTO character_memories (character_key, display_name)
                    VALUES (%s, %s)
                    ON CONFLICT (character_key) DO UPDATE SET updated_at = NOW()
                    RETURNING *
                    """,
                    (key, clean_name),
                )
                created = dict(cur.fetchone())
            conn.commit()
            return created

    def get_character_profile(
        self,
        name: str,
        node_limit: int = 8,
        log_limit: int = 5,
    ) -> Optional[Dict[str, Any]]:
        self.ensure_schema()
        clean_name = (name or "").strip()
        key = normalize_character_key(clean_name)
        if not key:
            return None

        with self.db.get_connection() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(
                    """
                    SELECT * FROM character_memories
                    WHERE character_key = %s
                       OR LOWER(display_name) = LOWER(%s)
                       OR LOWER(%s) = ANY(SELECT LOWER(a) FROM unnest(aliases) AS a)
                    LIMIT 1
                    """,
                    (key, clean_name, clean_name),
                )
                char = cur.fetchone()
                if not char:
                    return None
                char_dict = dict(char)

                cur.execute(
                    """
                    SELECT id, log_id, node_type, content, emotional_valence, importance, created_at
                    FROM character_memory_nodes
                    WHERE character_id = %s
                    ORDER BY importance DESC, created_at DESC
                    LIMIT %s
                    """,
                    (char_dict["id"], node_limit),
                )
                nodes = [dict(r) for r in cur.fetchall()]

                cur.execute(
                    """
                    SELECT id, channel_id, mode, user_message, elsie_response,
                           sentiment_tag, demeanor_delta, demeanor_after, reason, created_at
                    FROM character_interaction_logs
                    WHERE character_id = %s
                    ORDER BY created_at DESC
                    LIMIT %s
                    """,
                    (char_dict["id"], log_limit),
                )
                logs = [dict(r) for r in cur.fetchall()]

        char_dict["memory_nodes"] = nodes
        char_dict["recent_logs"] = logs
        return char_dict

    def record_interaction_and_update(
        self,
        display_name: str,
        channel_id: Optional[str],
        mode: str,
        user_message: str,
        elsie_response: str,
        sentiment_tag: str,
        demeanor_delta: float,
        reason: str,
        demeanor_notes: str,
        memory_nodes: List[Dict[str, Any]],
        updated_summary: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Atomically log an interaction, insert linked memory nodes, and update character demeanor."""
        char = self.get_or_create_character(display_name)
        char_id = char["id"]

        clamped_delta = max(-25.0, min(20.0, float(demeanor_delta or 0.0)))
        new_score = max(-100.0, min(100.0, float(char.get("demeanor_score", 0.0)) + clamped_delta))
        new_label = score_to_demeanor_label(new_score)
        final_notes = (demeanor_notes or "").strip() or char.get("demeanor_notes") or ""
        final_summary = (updated_summary or "").strip() or char.get("summary") or ""

        with self.db.get_connection() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(
                    """
                    INSERT INTO character_interaction_logs (
                        character_id, channel_id, mode, user_message, elsie_response,
                        sentiment_tag, demeanor_delta, demeanor_after, reason
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    RETURNING id
                    """,
                    (
                        char_id,
                        channel_id,
                        mode,
                        user_message[:2000],
                        elsie_response[:2000],
                        (sentiment_tag or "neutral")[:40],
                        round(clamped_delta, 2),
                        round(new_score, 2),
                        (reason or "")[:400],
                    ),
                )
                log_id = cur.fetchone()["id"]

                # Load existing node texts to avoid near-duplicate memory bloat
                def _normalize_text(s: str) -> str:
                    return (
                        s.replace("\u2019", "'")
                        .replace("\u2018", "'")
                        .replace("\u201c", '"')
                        .replace("\u201d", '"')
                        .strip()
                    )

                valid_node_types = {"fact", "preference", "event", "relationship", "sentiment"}
                cur.execute(
                    "SELECT content AS c FROM character_memory_nodes WHERE character_id = %s",
                    (char_id,),
                )
                existing_lower = {_normalize_text(r["c"]).lower() for r in cur.fetchall() if r.get("c")}

                inserted_nodes = 0
                for node in (memory_nodes or [])[:3]:
                    content = _normalize_text(node.get("content") or "")
                    if not content or len(content) < 6:
                        continue
                    norm = content.lower()
                    if norm in existing_lower or any(norm in ex or ex in norm for ex in existing_lower):
                        continue
                    raw_type = (node.get("node_type") or "fact").strip().lower()
                    node_type = raw_type if raw_type in valid_node_types else "fact"
                    valence = max(-1.0, min(1.0, float(node.get("emotional_valence", 0.0))))
                    importance = max(0.1, min(1.0, float(node.get("importance", 0.5))))
                    cur.execute(
                        """
                        INSERT INTO character_memory_nodes (
                            character_id, log_id, node_type, content, emotional_valence, importance
                        )
                        VALUES (%s, %s, %s, %s, %s, %s)
                        """,
                        (char_id, log_id, node_type, content[:400], round(valence, 2), round(importance, 2)),
                    )
                    existing_lower.add(norm)
                    inserted_nodes += 1

                cur.execute(
                    """
                    UPDATE character_memories
                    SET demeanor_score = %s,
                        demeanor_label = %s,
                        demeanor_notes = %s,
                        summary = %s,
                        interaction_count = interaction_count + 1,
                        last_interaction_at = NOW(),
                        updated_at = NOW()
                    WHERE id = %s
                    RETURNING *
                    """,
                    (
                        round(new_score, 2),
                        new_label,
                        final_notes[:500],
                        final_summary[:1000],
                        char_id,
                    ),
                )
                updated_char = dict(cur.fetchone())
            conn.commit()

        updated_char["last_log_id"] = log_id
        updated_char["inserted_nodes"] = inserted_nodes
        return updated_char

    def list_characters(self, limit: int = 50) -> List[Dict[str, Any]]:
        self.ensure_schema()
        with self.db.get_connection() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(
                    """
                    SELECT cm.*,
                           (SELECT COUNT(*) FROM character_memory_nodes n WHERE n.character_id = cm.id) AS node_count,
                           (SELECT COUNT(*) FROM character_interaction_logs l WHERE l.character_id = cm.id) AS log_count
                    FROM character_memories cm
                    ORDER BY cm.last_interaction_at DESC
                    LIMIT %s
                    """,
                    (limit,),
                )
                return [dict(r) for r in cur.fetchall()]

    def delete_character(self, name: str) -> bool:
        self.ensure_schema()
        clean_name = (name or "").strip()
        key = normalize_character_key(clean_name)
        if not key:
            return False
        with self.db.get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "DELETE FROM character_memories WHERE character_key = %s OR LOWER(display_name) = LOWER(%s)",
                    (key, clean_name),
                )
                deleted = cur.rowcount > 0
            conn.commit()
        return deleted

    def append_channel_turns(
        self,
        channel_id: Optional[str],
        user_message: str,
        elsie_response: str,
        author: Optional[str] = None,
        mode: str = "standard",
    ) -> None:
        if not channel_id:
            return
        self.ensure_schema()
        with self.db.get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO channel_conversation_log (channel_id, role, author, content, mode)
                    VALUES (%s, 'user', %s, %s, %s), (%s, 'assistant', 'Elsie', %s, %s)
                    """,
                    (
                        channel_id,
                        author,
                        user_message[:2500],
                        mode,
                        channel_id,
                        elsie_response[:2500],
                        mode,
                    ),
                )
            conn.commit()

    def get_recent_channel_turns(self, channel_id: Optional[str], limit: int = 12) -> List[Dict[str, str]]:
        if not channel_id:
            return []
        self.ensure_schema()
        with self.db.get_connection() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(
                    """
                    SELECT role, author, content
                    FROM channel_conversation_log
                    WHERE channel_id = %s
                    ORDER BY id DESC
                    LIMIT %s
                    """,
                    (channel_id, limit),
                )
                rows = [dict(r) for r in cur.fetchall()]
        rows.reverse()
        return rows

    def clear_channel_turns(self, channel_id: str) -> None:
        if not channel_id:
            return
        self.ensure_schema()
        with self.db.get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM channel_conversation_log WHERE channel_id = %s", (channel_id,))
            conn.commit()
