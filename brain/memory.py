import json
import logging
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from brain.semantic_memory import SemanticMemoryResult
from brain.org_db import init_org_db


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class Memory:
    db_path: Path
    semantic_memory: Any = None

    def _connect(self) -> sqlite3.Connection:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        return connection

    @contextmanager
    def _open(self) -> Iterator[sqlite3.Connection]:
        connection = self._connect()
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def init(self) -> None:
        with self._open() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_messages_session ON messages(session, id);

                CREATE TABLE IF NOT EXISTS notes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS conversations (
                    name TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS user_memory (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_user_memory_updated ON user_memory(updated_at);

                CREATE TABLE IF NOT EXISTS actions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session TEXT NOT NULL,
                    tool TEXT NOT NULL,
                    arguments TEXT NOT NULL,
                    result TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_actions_session ON actions(session, id);

                CREATE TABLE IF NOT EXISTS tasks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    status TEXT NOT NULL,
                    checkpoint TEXT,
                    interruptions INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS errors (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source TEXT NOT NULL,
                    message TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS routines (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    action TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    schedule TEXT NOT NULL,
                    when_value TEXT NOT NULL DEFAULT '',
                    next_run TEXT,
                    enabled INTEGER NOT NULL DEFAULT 1,
                    last_run TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_routines_due ON routines(enabled, next_run);
                """
            )
            task_columns = {
                row["name"]
                for row in connection.execute("PRAGMA table_info(tasks)").fetchall()
            }
            if "interruptions" not in task_columns:
                connection.execute(
                    "ALTER TABLE tasks ADD COLUMN interruptions INTEGER NOT NULL DEFAULT 0"
                )

        applied = init_org_db(self)
        if applied:
            logger = logging.getLogger(__name__)
            logger.info("org/research migrations applied: %s", ", ".join(applied))

    def add_message(self, session: str, role: str, content: str) -> None:
        with self._open() as connection:
            connection.execute(
                "INSERT OR IGNORE INTO conversations (name, created_at) VALUES (?, ?)",
                (session, _now()),
            )
            connection.execute(
                "INSERT INTO messages (session, role, content, created_at) VALUES (?, ?, ?, ?)",
                (session, role, content, _now()),
            )

    def get_history(self, session: str, limit: int = 24) -> list[dict[str, str]]:
        with self._open() as connection:
            rows = connection.execute(
                "SELECT role, content FROM messages WHERE session = ? ORDER BY id DESC LIMIT ?",
                (session, limit),
            ).fetchall()
        return [{"role": row["role"], "content": row["content"]} for row in reversed(rows)]

    def clear_session(self, session: str) -> None:
        with self._open() as connection:
            connection.execute("DELETE FROM messages WHERE session = ?", (session,))

    def save_note(self, content: str) -> int:
        with self._open() as connection:
            cursor = connection.execute(
                "INSERT INTO notes (content, created_at) VALUES (?, ?)",
                (content, _now()),
            )
            return int(cursor.lastrowid)

    def list_notes(self, limit: int = 10) -> list[dict[str, str]]:
        with self._open() as connection:
            rows = connection.execute(
                "SELECT id, content, created_at FROM notes ORDER BY id DESC LIMIT ?",
                (max(1, min(limit, 50)),),
            ).fetchall()
        return [
            {"id": str(row["id"]), "content": row["content"], "created_at": row["created_at"]}
            for row in rows
        ]

    def search_notes(self, query: str, limit: int = 10) -> list[dict[str, str]]:
        query = query.strip()
        if not query:
            return []
        with self._open() as connection:
            rows = connection.execute(
                "SELECT id, content, created_at FROM notes WHERE content LIKE ? ORDER BY id DESC LIMIT ?",
                (f"%{query}%", max(1, min(limit, 50))),
            ).fetchall()
        return [
            {"id": str(row["id"]), "content": row["content"], "created_at": row["created_at"]}
            for row in rows
        ]

    def search_messages(self, query: str, limit: int = 10) -> list[dict[str, str]]:
        query = query.strip()
        if not query:
            return []
        with self._open() as connection:
            rows = connection.execute(
                """
                SELECT session, role, content, created_at
                FROM messages
                WHERE content LIKE ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (f"%{query}%", max(1, min(limit, 50))),
            ).fetchall()
        return [dict(row) for row in rows]

    def remember_fact(self, key: str, value: str) -> str:
        cleaned_key = key.strip().lower().replace(" ", "_")
        cleaned_value = value.strip()
        if not cleaned_key:
            raise ValueError("key cannot be empty")
        if not cleaned_value:
            raise ValueError("value cannot be empty")

        now = _now()
        with self._open() as connection:
            connection.execute(
                """
                INSERT INTO user_memory (key, value, created_at, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET
                    value = excluded.value,
                    updated_at = excluded.updated_at
                """,
                (cleaned_key, cleaned_value, now, now),
            )
        if self.semantic_memory is not None:
            try:
                self.semantic_memory.add(
                    cleaned_key, cleaned_value, {"source": "fact"}
                )
            except Exception:
                pass
        return cleaned_key

    def forget_fact(self, key: str) -> bool:
        cleaned_key = key.strip().lower().replace(" ", "_")
        if not cleaned_key:
            return False
        with self._open() as connection:
            cursor = connection.execute(
                "DELETE FROM user_memory WHERE key = ?", (cleaned_key,)
            )
            deleted = cursor.rowcount > 0
        if self.semantic_memory is not None:
            try:
                self.semantic_memory.delete(cleaned_key)
            except Exception:
                pass
        return deleted

    def list_facts(self, limit: int = 50) -> list[dict[str, str]]:
        with self._open() as connection:
            rows = connection.execute(
                """
                SELECT key, value, created_at, updated_at
                FROM user_memory
                ORDER BY updated_at DESC, rowid DESC
                LIMIT ?
                """,
                (max(1, min(limit, 200)),),
            ).fetchall()
        return [dict(row) for row in rows]

    def search_facts(self, query: str, limit: int = 10) -> list[dict[str, str]]:
        cleaned = query.strip()
        if not cleaned:
            return []
        pattern = f"%{cleaned}%"
        with self._open() as connection:
            rows = connection.execute(
                """
                SELECT key, value, created_at, updated_at
                FROM user_memory
                WHERE key LIKE ? OR value LIKE ?
                ORDER BY updated_at DESC
                LIMIT ?
                """,
                (pattern, pattern, max(1, min(limit, 50))),
            ).fetchall()
        return [dict(row) for row in rows]

    def semantic_search(self, query: str, top_k: int = 5) -> list[SemanticMemoryResult]:
        if self.semantic_memory is None:
            return []
        return self.semantic_memory.search(query, top_k=top_k)

    def core_facts_text(self, limit: int = 10, max_chars: int = 1200) -> str:
        lines: list[str] = []
        used = 0
        for fact in self.list_facts(limit):
            line = f"- {fact['key']}: {fact['value']}"
            if used + len(line) > max_chars:
                break
            lines.append(line)
            used += len(line)
        return "\n".join(lines)

    def memory_index_text(self, core_limit: int = 10, limit: int = 50) -> str:
        keys = [fact["key"] for fact in self.list_facts(limit)[core_limit:]]
        return ", ".join(keys)

    def conversations(self, limit: int = 20) -> list[dict[str, str]]:
        with self._open() as connection:
            rows = connection.execute(
                "SELECT name, created_at FROM conversations ORDER BY created_at DESC LIMIT ?",
                (max(1, min(limit, 100)),),
            ).fetchall()
        return [dict(row) for row in rows]

    def log_action(
        self,
        session: str,
        tool: str,
        arguments: dict,
        result: str,
        status: str,
    ) -> None:
        with self._open() as connection:
            connection.execute(
                "INSERT INTO actions (session, tool, arguments, result, status, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (
                    session,
                    tool,
                    json.dumps(arguments, ensure_ascii=False, default=str),
                    result[:8000],
                    status,
                    _now(),
                ),
            )

    def recent_actions(self, limit: int = 20) -> list[dict[str, str]]:
        with self._open() as connection:
            rows = connection.execute(
                "SELECT session, tool, arguments, result, status, created_at FROM actions ORDER BY id DESC LIMIT ?",
                (max(1, min(limit, 100)),),
            ).fetchall()
        return [dict(row) for row in rows]

    def create_task(
        self,
        name: str,
        status: str = "running",
        checkpoint: str = "{}",
    ) -> int:
        now = _now()
        with self._open() as connection:
            cursor = connection.execute(
                """
                INSERT INTO tasks (name, status, checkpoint, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (name[:200], status, checkpoint, now, now),
            )
            return int(cursor.lastrowid)

    def update_task(
        self,
        task_id: int,
        status: str | None = None,
        checkpoint: str | None = None,
    ) -> None:
        with self._open() as connection:
            connection.execute(
                """
                UPDATE tasks
                SET status = COALESCE(?, status),
                    checkpoint = COALESCE(?, checkpoint),
                    updated_at = ?
                WHERE id = ?
                """,
                (status, checkpoint, _now(), task_id),
            )

    def get_task(self, task_id: int) -> dict[str, str] | None:
        with self._open() as connection:
            row = connection.execute(
                """
                SELECT id, name, status, checkpoint, interruptions, created_at, updated_at
                FROM tasks WHERE id = ?
                """,
                (task_id,),
            ).fetchone()
        return dict(row) if row is not None else None

    def list_tasks(self, limit: int = 20) -> list[dict[str, str]]:
        with self._open() as connection:
            rows = connection.execute(
                """
                SELECT id, name, status, checkpoint, interruptions, created_at, updated_at
                FROM tasks
                ORDER BY id DESC
                LIMIT ?
                """,
                (max(1, min(limit, 100)),),
            ).fetchall()
        return [dict(row) for row in rows]

    def mark_interrupted_tasks(self) -> int:
        with self._open() as connection:
            rows = connection.execute(
                "SELECT id, interruptions FROM tasks WHERE status = 'running'"
            ).fetchall()
            for row in rows:
                count = int(row["interruptions"]) + 1
                status = "failed" if count >= 3 else "interrupted"
                connection.execute(
                    """
                    UPDATE tasks
                    SET status = ?, interruptions = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (status, count, _now(), row["id"]),
                )
            return len(rows)

    def create_routine(
        self,
        name: str,
        action: str,
        payload: str,
        schedule: str,
        when_value: str,
        next_run: str | None,
    ) -> int:
        now = _now()
        with self._open() as connection:
            cursor = connection.execute(
                """
                INSERT INTO routines
                    (name, action, payload, schedule, when_value, next_run,
                     enabled, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?)
                """,
                (
                    name[:200],
                    action,
                    payload,
                    schedule,
                    when_value,
                    next_run,
                    now,
                    now,
                ),
            )
            return int(cursor.lastrowid)

    def get_routine(self, routine_id: int) -> dict[str, str] | None:
        with self._open() as connection:
            row = connection.execute(
                "SELECT * FROM routines WHERE id = ?",
                (routine_id,),
            ).fetchone()
        return dict(row) if row is not None else None

    def list_routines(
        self,
        include_disabled: bool = True,
        limit: int = 100,
    ) -> list[dict[str, str]]:
        query = "SELECT * FROM routines"
        if not include_disabled:
            query += " WHERE enabled = 1"
        query += " ORDER BY id DESC LIMIT ?"
        with self._open() as connection:
            rows = connection.execute(
                query,
                (max(1, min(limit, 200)),),
            ).fetchall()
        return [dict(row) for row in rows]

    def due_routines(self, now_iso: str) -> list[dict[str, str]]:
        with self._open() as connection:
            rows = connection.execute(
                """
                SELECT * FROM routines
                WHERE enabled = 1
                  AND next_run IS NOT NULL
                  AND next_run <= ?
                ORDER BY next_run
                """,
                (now_iso,),
            ).fetchall()
        return [dict(row) for row in rows]

    def update_routine(
        self,
        routine_id: int,
        next_run: str | None = None,
        enabled: bool | None = None,
        last_run: str | None = None,
        clear_next_run: bool = False,
    ) -> None:
        with self._open() as connection:
            connection.execute(
                """
                UPDATE routines
                SET next_run = CASE WHEN ? THEN NULL ELSE COALESCE(?, next_run) END,
                    enabled = COALESCE(?, enabled),
                    last_run = COALESCE(?, last_run),
                    updated_at = ?
                WHERE id = ?
                """,
                (
                    1 if clear_next_run else 0,
                    next_run,
                    None if enabled is None else int(enabled),
                    last_run,
                    _now(),
                    routine_id,
                ),
            )

    def delete_routine(self, routine_id: int) -> bool:
        with self._open() as connection:
            cursor = connection.execute(
                "DELETE FROM routines WHERE id = ?",
                (routine_id,),
            )
            return cursor.rowcount > 0

    # ---------- research sources ----------

    def save_research_source(
        self,
        source_id: str,
        url: str,
        title: str = "",
        publication_date: str | None = None,
        retrieval_time: str | None = None,
        quote: str = "",
        confidence: float = 0.0,
        verification_status: str = "unverified",
    ) -> str:
        now = retrieval_time or _now()
        with self._open() as connection:
            connection.execute(
                """
                INSERT INTO research_sources
                    (id, url, title, publication_date, retrieval_time,
                     quote, confidence, verification_status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    url=excluded.url,
                    title=excluded.title,
                    publication_date=excluded.publication_date,
                    retrieval_time=excluded.retrieval_time,
                    quote=excluded.quote,
                    confidence=excluded.confidence,
                    verification_status=excluded.verification_status,
                    created_at=excluded.created_at
                """,
                (
                    source_id,
                    url,
                    title,
                    publication_date,
                    now,
                    quote,
                    confidence,
                    verification_status,
                    now,
                ),
            )
        return source_id

    def list_research_sources(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._open() as connection:
            rows = connection.execute(
                """
                SELECT * FROM research_sources
                ORDER BY retrieval_time DESC
                LIMIT ?
                """,
                (max(1, min(limit, 200)),),
            ).fetchall()
        return [dict(row) for row in rows]

    def get_research_source(self, source_id: str) -> dict[str, Any] | None:
        with self._open() as connection:
            row = connection.execute(
                "SELECT * FROM research_sources WHERE id = ?", (source_id,)
            ).fetchone()
        return dict(row) if row is not None else None

    # ---------- research reports ----------

    def save_research_report(
        self,
        report_id: str,
        title: str,
        content: str,
        citations: list[dict[str, Any]] | None = None,
        verification_pass: bool = False,
    ) -> str:
        now = _now()
        with self._open() as connection:
            connection.execute(
                """
                INSERT INTO research_reports
                    (id, title, content, citations, verification_pass, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    title=excluded.title,
                    content=excluded.content,
                    citations=excluded.citations,
                    verification_pass=excluded.verification_pass,
                    created_at=excluded.created_at
                """,
                (
                    report_id,
                    title,
                    content,
                    json.dumps(citations or [], ensure_ascii=False),
                    int(bool(verification_pass)),
                    now,
                ),
            )
        return report_id

    def list_research_reports(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._open() as connection:
            rows = connection.execute(
                """
                SELECT * FROM research_reports
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (max(1, min(limit, 200)),),
            ).fetchall()
        out = []
        for row in rows:
            row = dict(row)
            row["citations"] = json.loads(row["citations"] or "[]")
            out.append(row)
        return out

    def get_research_report(self, report_id: str) -> dict[str, Any] | None:
        with self._open() as connection:
            row = connection.execute(
                "SELECT * FROM research_reports WHERE id = ?", (report_id,)
            ).fetchone()
        if row is None:
            return None
        row = dict(row)
        row["citations"] = json.loads(row["citations"] or "[]")
        return row
