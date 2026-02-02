"""Data models for OceanEyes."""

from dataclasses import dataclass
from datetime import datetime


@dataclass
class Session:
    """Represents a capture session."""

    id: int | None
    name: str
    created_at: datetime
    device_address: str | None = None
    device_name: str | None = None


@dataclass
class Impulse:
    """Represents a single impulse measurement."""

    id: int | None
    session_id: int
    sequence_num: int
    impulse_us: int
    received_at: datetime
