"""Export functionality for session data."""

import csv
import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from ..db.models import Impulse, Session
from .calculations import calculate_rpm_series

EASTERN = ZoneInfo("America/New_York")
EXPORTS_DIR = Path("exports")


def get_export_path(session_name: str, timestamp: datetime, fmt: str) -> Path:
    """
    Generate export file path, creating exports/ directory if needed.

    Args:
        session_name: Name of the session
        timestamp: Session timestamp
        fmt: Export format ('csv' or 'json')

    Returns:
        Absolute path to the export file
    """
    exports_dir = EXPORTS_DIR.resolve()
    exports_dir.mkdir(exist_ok=True)

    safe_name = "".join(c if c.isalnum() or c in "-_ " else "_" for c in session_name)
    safe_name = safe_name.replace(" ", "_")
    timestamp_str = timestamp.strftime("%Y%m%d_%H%M%S")
    filename = f"{safe_name}_{timestamp_str}.{fmt}"

    return exports_dir / filename


def export_csv(
    session: Session, impulses: list[Impulse], output_path: Path | None = None
) -> Path:
    """
    Export session to CSV file.

    Columns: index, impulse_us, cumulative_time_us, calculated_rpm

    Args:
        session: Session metadata
        impulses: List of impulses
        output_path: Optional custom output path

    Returns:
        Path to the created CSV file
    """
    if output_path is None:
        output_path = get_export_path(session.name, session.created_at, "csv")

    impulse_values = [imp.impulse_us for imp in impulses]
    rpm_series = calculate_rpm_series(impulse_values)

    with open(output_path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["index", "impulse_us", "cumulative_time_us", "calculated_rpm"])

        cumulative_us = 0
        for i, impulse in enumerate(impulses):
            cumulative_us += impulse.impulse_us
            rpm = rpm_series[i][1] if i < len(rpm_series) else ""
            writer.writerow([i + 1, impulse.impulse_us, cumulative_us, rpm])

    return output_path


def export_json(
    session: Session, impulses: list[Impulse], output_path: Path | None = None
) -> Path:
    """
    Export session to JSON file.

    Includes full session metadata and impulse array.

    Args:
        session: Session metadata
        impulses: List of impulses
        output_path: Optional custom output path

    Returns:
        Path to the created JSON file
    """
    if output_path is None:
        output_path = get_export_path(session.name, session.created_at, "json")

    data = {
        "session": {
            "id": session.id,
            "name": session.name,
            "created_at": session.created_at.isoformat(),
            "device_address": session.device_address,
            "device_name": session.device_name,
        },
        "impulses": [
            {
                "sequence_num": imp.sequence_num,
                "impulse_us": imp.impulse_us,
                "received_at": imp.received_at.isoformat(),
            }
            for imp in impulses
        ],
    }

    with open(output_path, "w") as f:
        json.dump(data, f, indent=2)

    return output_path
