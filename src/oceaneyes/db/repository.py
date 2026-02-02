"""Database repository for OceanEyes."""

import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Iterator

from .models import Impulse, Session

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    created_at TEXT NOT NULL,
    device_address TEXT,
    device_name TEXT
);

CREATE TABLE IF NOT EXISTS impulses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER NOT NULL,
    sequence_num INTEGER NOT NULL,
    impulse_us INTEGER NOT NULL,
    received_at TEXT NOT NULL,
    FOREIGN KEY (session_id) REFERENCES sessions(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_impulses_session ON impulses(session_id, sequence_num);
"""


class Repository:
    """Database access layer for OceanEyes."""

    def __init__(self, db_path: Path | str = "oceaneyes.db"):
        self.db_path = Path(db_path)
        self._init_schema()

    @contextmanager
    def _get_connection(self) -> Iterator[sqlite3.Connection]:
        """Context manager for database connections."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_schema(self) -> None:
        """Initialize database schema if not exists."""
        with self._get_connection() as conn:
            conn.executescript(SCHEMA)

    def create_session(self, session: Session) -> int:
        """Create a new session, return its ID."""
        with self._get_connection() as conn:
            cursor = conn.execute(
                """
                INSERT INTO sessions (name, created_at, device_address, device_name)
                VALUES (?, ?, ?, ?)
                """,
                (
                    session.name,
                    session.created_at.isoformat(),
                    session.device_address,
                    session.device_name,
                ),
            )
            return cursor.lastrowid

    def get_session(self, session_id: int) -> Session | None:
        """Get a session by ID."""
        with self._get_connection() as conn:
            row = conn.execute(
                "SELECT * FROM sessions WHERE id = ?", (session_id,)
            ).fetchone()
            if row is None:
                return None
            return Session(
                id=row["id"],
                name=row["name"],
                created_at=datetime.fromisoformat(row["created_at"]),
                device_address=row["device_address"],
                device_name=row["device_name"],
            )

    def get_all_sessions(self) -> list[Session]:
        """Get all sessions, ordered by created_at DESC."""
        with self._get_connection() as conn:
            rows = conn.execute(
                "SELECT * FROM sessions ORDER BY created_at DESC"
            ).fetchall()
            return [
                Session(
                    id=row["id"],
                    name=row["name"],
                    created_at=datetime.fromisoformat(row["created_at"]),
                    device_address=row["device_address"],
                    device_name=row["device_name"],
                )
                for row in rows
            ]

    def delete_session(self, session_id: int) -> bool:
        """Delete a session and its impulses (CASCADE)."""
        with self._get_connection() as conn:
            cursor = conn.execute(
                "DELETE FROM sessions WHERE id = ?", (session_id,)
            )
            return cursor.rowcount > 0

    def add_impulses(self, impulses: list[Impulse]) -> None:
        """Bulk insert impulses."""
        if not impulses:
            return
        with self._get_connection() as conn:
            conn.executemany(
                """
                INSERT INTO impulses (session_id, sequence_num, impulse_us, received_at)
                VALUES (?, ?, ?, ?)
                """,
                [
                    (
                        imp.session_id,
                        imp.sequence_num,
                        imp.impulse_us,
                        imp.received_at.isoformat(),
                    )
                    for imp in impulses
                ],
            )

    def get_impulses(self, session_id: int) -> list[Impulse]:
        """Get all impulses for a session, ordered by sequence_num."""
        with self._get_connection() as conn:
            rows = conn.execute(
                """
                SELECT * FROM impulses
                WHERE session_id = ?
                ORDER BY sequence_num
                """,
                (session_id,),
            ).fetchall()
            return [
                Impulse(
                    id=row["id"],
                    session_id=row["session_id"],
                    sequence_num=row["sequence_num"],
                    impulse_us=row["impulse_us"],
                    received_at=datetime.fromisoformat(row["received_at"]),
                )
                for row in rows
            ]

    def get_impulse_count(self, session_id: int) -> int:
        """Get the count of impulses for a session."""
        with self._get_connection() as conn:
            row = conn.execute(
                "SELECT COUNT(*) as cnt FROM impulses WHERE session_id = ?",
                (session_id,),
            ).fetchone()
            return row["cnt"]

    def get_impulses_paginated(
        self, session_id: int, page: int = 1, per_page: int = 100
    ) -> tuple[list[Impulse], int]:
        """Get paginated impulses. Returns (impulses, total_count)."""
        total = self.get_impulse_count(session_id)
        offset = (page - 1) * per_page

        with self._get_connection() as conn:
            rows = conn.execute(
                """
                SELECT * FROM impulses
                WHERE session_id = ?
                ORDER BY sequence_num
                LIMIT ? OFFSET ?
                """,
                (session_id, per_page, offset),
            ).fetchall()
            impulses = [
                Impulse(
                    id=row["id"],
                    session_id=row["session_id"],
                    sequence_num=row["sequence_num"],
                    impulse_us=row["impulse_us"],
                    received_at=datetime.fromisoformat(row["received_at"]),
                )
                for row in rows
            ]
            return impulses, total

    def get_impulse_values(self, session_id: int) -> list[int]:
        """Get just the impulse values (microseconds) for a session."""
        with self._get_connection() as conn:
            rows = conn.execute(
                """
                SELECT impulse_us FROM impulses
                WHERE session_id = ?
                ORDER BY sequence_num
                """,
                (session_id,),
            ).fetchall()
            return [row["impulse_us"] for row in rows]

    def create_subsession(
        self,
        source_session_id: int,
        new_name: str,
        start_impulse: int,
        end_impulse: int,
    ) -> int | None:
        """Create a new session from a range of impulses of an existing session.

        Args:
            source_session_id: ID of the source session
            new_name: Name for the new session
            start_impulse: Start impulse index (1-indexed, inclusive)
            end_impulse: End impulse index (1-indexed, inclusive)

        Returns:
            New session ID, or None if source session not found
        """
        source_session = self.get_session(source_session_id)
        if source_session is None:
            return None

        # Create new session with original timestamp
        new_session = Session(
            id=None,
            name=new_name,
            created_at=source_session.created_at,
            device_address=source_session.device_address,
            device_name=source_session.device_name,
        )
        new_session_id = self.create_session(new_session)

        # Get impulses in range and copy them with reset sequence numbers
        with self._get_connection() as conn:
            rows = conn.execute(
                """
                SELECT impulse_us, received_at FROM impulses
                WHERE session_id = ? AND sequence_num >= ? AND sequence_num <= ?
                ORDER BY sequence_num
                """,
                (source_session_id, start_impulse, end_impulse),
            ).fetchall()

            # Insert with new sequence numbers starting at 1
            new_impulses = [
                Impulse(
                    id=None,
                    session_id=new_session_id,
                    sequence_num=i + 1,
                    impulse_us=row["impulse_us"],
                    received_at=datetime.fromisoformat(row["received_at"]),
                )
                for i, row in enumerate(rows)
            ]

        self.add_impulses(new_impulses)
        return new_session_id
