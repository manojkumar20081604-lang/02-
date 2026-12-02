import base64
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class UndoJournal:
    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)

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
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS undo_journal (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    action TEXT NOT NULL,
                    source TEXT NOT NULL,
                    destination TEXT,
                    before TEXT,
                    created_at TEXT NOT NULL,
                    undone INTEGER NOT NULL DEFAULT 0
                )
                """
            )

    def record(
        self,
        action: str,
        source: str,
        destination: str | None = None,
        before: bytes | None = None,
    ) -> int:
        encoded = (
            base64.b64encode(before).decode("ascii") if before is not None else None
        )
        with self._open() as connection:
            cursor = connection.execute(
                """
                INSERT INTO undo_journal
                    (action, source, destination, before, created_at, undone)
                VALUES (?, ?, ?, ?, ?, 0)
                """,
                (action, source, destination, encoded, _now()),
            )
            return int(cursor.lastrowid)

    def last_pending(self) -> dict[str, Any] | None:
        with self._open() as connection:
            row = connection.execute(
                """
                SELECT id, action, source, destination, before, created_at
                FROM undo_journal
                WHERE undone = 0
                ORDER BY id DESC
                LIMIT 1
                """
            ).fetchone()
        return dict(row) if row is not None else None

    def mark_undone(self, entry_id: int) -> None:
        with self._open() as connection:
            connection.execute(
                "UPDATE undo_journal SET undone = 1 WHERE id = ?",
                (entry_id,),
            )

    def pending_count(self) -> int:
        with self._open() as connection:
            row = connection.execute(
                "SELECT COUNT(*) AS count FROM undo_journal WHERE undone = 0"
            ).fetchone()
        return int(row["count"])
