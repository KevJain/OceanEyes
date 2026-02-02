"""Session management for capture mode."""

import re
from datetime import datetime, timezone

from ..db.models import Impulse, Session
from ..db.repository import Repository

SESSION_NAME_PATTERN = re.compile(r"^[\w\s\-]{1,100}$")


def validate_session_name(name: str) -> bool:
    """
    Validate session name.

    Valid names are 1-100 characters, alphanumeric, spaces, hyphens, underscores.
    """
    return bool(SESSION_NAME_PATTERN.match(name))


def prompt_session_name() -> str:
    """Prompt for valid session name, re-prompting on invalid input."""
    while True:
        name = input("Enter session name: ").strip()
        if validate_session_name(name):
            return name
        print(
            "Invalid name. Use 1-100 characters: "
            "letters, numbers, spaces, hyphens, underscores."
        )


class CaptureSession:
    """Manages an active capture session."""

    def __init__(
        self,
        db: Repository,
        name: str,
        device_address: str | None = None,
        device_name: str | None = None,
    ):
        self.db = db
        self.name = name
        self.device_address = device_address
        self.device_name = device_name
        self.start_time = datetime.now(timezone.utc)
        self._sequence_num = 0
        self._impulse_buffer: list[Impulse] = []
        self._buffer_size = 100
        self._total_impulses = 0

        session = Session(
            id=None,
            name=name,
            created_at=self.start_time,
            device_address=device_address,
            device_name=device_name,
        )
        self.session_id = db.create_session(session)

    def add_impulses(self, impulse_values: list[int]) -> None:
        """Add impulses to the session with timestamps."""
        now = datetime.now(timezone.utc)
        for value in impulse_values:
            self._sequence_num += 1
            impulse = Impulse(
                id=None,
                session_id=self.session_id,
                sequence_num=self._sequence_num,
                impulse_us=value,
                received_at=now,
            )
            self._impulse_buffer.append(impulse)
            self._total_impulses += 1

        if len(self._impulse_buffer) >= self._buffer_size:
            self._flush_buffer()

    def _flush_buffer(self) -> None:
        """Flush buffered impulses to database."""
        if self._impulse_buffer:
            self.db.add_impulses(self._impulse_buffer)
            self._impulse_buffer.clear()

    def finalize(self) -> dict:
        """Flush data and return session summary."""
        self._flush_buffer()
        end_time = datetime.now(timezone.utc)
        duration = (end_time - self.start_time).total_seconds()

        return {
            "session_id": self.session_id,
            "name": self.name,
            "duration_seconds": duration,
            "total_impulses": self._total_impulses,
        }
