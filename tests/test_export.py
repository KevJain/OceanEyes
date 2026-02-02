"""Tests for export functionality."""

import csv
import json
import tempfile
from datetime import datetime
from pathlib import Path

import pytest

from oceaneyes.analysis.export import export_csv, export_json, get_export_path
from oceaneyes.db.models import Impulse, Session


@pytest.fixture
def sample_session():
    """Create a sample session for testing."""
    return Session(
        id=1,
        name="Test Session",
        created_at=datetime(2024, 1, 15, 10, 30, 0),
        device_address="AA:BB:CC:DD:EE:FF",
        device_name="Test Device",
    )


@pytest.fixture
def sample_impulses():
    """Create sample impulses for testing."""
    return [
        Impulse(1, 1, 1, 1_000_000, datetime(2024, 1, 15, 10, 30, 1)),
        Impulse(2, 1, 2, 900_000, datetime(2024, 1, 15, 10, 30, 2)),
        Impulse(3, 1, 3, 800_000, datetime(2024, 1, 15, 10, 30, 3)),
    ]


class TestGetExportPath:
    """Test cases for get_export_path function."""

    def test_csv_format(self):
        """Test path generation for CSV format."""
        path = get_export_path("My Session", datetime(2024, 1, 15, 10, 30, 0), "csv")
        assert path.suffix == ".csv"
        assert "My_Session" in path.name
        assert "20240115_103000" in path.name

    def test_json_format(self):
        """Test path generation for JSON format."""
        path = get_export_path("My Session", datetime(2024, 1, 15, 10, 30, 0), "json")
        assert path.suffix == ".json"

    def test_special_characters_sanitized(self):
        """Test that special characters in name are sanitized."""
        path = get_export_path("Test/Session:Name!", datetime(2024, 1, 15), "csv")
        name = path.stem  # filename without extension
        assert "/" not in name
        assert ":" not in name
        assert "!" not in name

    def test_spaces_replaced_with_underscores(self):
        """Test that spaces are replaced with underscores."""
        path = get_export_path("My Test Session", datetime(2024, 1, 15), "csv")
        assert " " not in path.name
        assert "My_Test_Session" in path.name

    def test_exports_directory(self):
        """Test that path is in exports directory."""
        path = get_export_path("Test", datetime(2024, 1, 15), "csv")
        assert path.parent.name == "exports"


class TestExportCsv:
    """Test cases for export_csv function."""

    def test_csv_headers(self, sample_session, sample_impulses):
        """Test that CSV has correct headers."""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = Path(tmpdir) / "test.csv"
            result_path = export_csv(sample_session, sample_impulses, output_path)

            with open(result_path) as f:
                reader = csv.reader(f)
                headers = next(reader)
                assert headers == ["index", "impulse_us", "cumulative_time_us", "calculated_rpm"]

    def test_csv_data_rows(self, sample_session, sample_impulses):
        """Test that CSV contains correct data."""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = Path(tmpdir) / "test.csv"
            export_csv(sample_session, sample_impulses, output_path)

            with open(output_path) as f:
                reader = csv.DictReader(f)
                rows = list(reader)

                assert len(rows) == 3

                # First row
                assert rows[0]["index"] == "1"
                assert rows[0]["impulse_us"] == "1000000"
                assert rows[0]["cumulative_time_us"] == "1000000"
                assert float(rows[0]["calculated_rpm"]) == 60.0

                # Second row
                assert rows[1]["index"] == "2"
                assert rows[1]["impulse_us"] == "900000"
                assert rows[1]["cumulative_time_us"] == "1900000"

    def test_csv_calculated_rpm(self, sample_session, sample_impulses):
        """Test that calculated RPM is correct."""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = Path(tmpdir) / "test.csv"
            export_csv(sample_session, sample_impulses, output_path)

            with open(output_path) as f:
                reader = csv.DictReader(f)
                rows = list(reader)

                # RPM = 60,000,000 / impulse_us
                assert float(rows[0]["calculated_rpm"]) == pytest.approx(60.0)  # 60M / 1M
                assert float(rows[1]["calculated_rpm"]) == pytest.approx(66.67, rel=0.01)  # 60M / 900K
                assert float(rows[2]["calculated_rpm"]) == pytest.approx(75.0)  # 60M / 800K

    def test_csv_returns_path(self, sample_session, sample_impulses):
        """Test that export_csv returns the output path."""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = Path(tmpdir) / "test.csv"
            result = export_csv(sample_session, sample_impulses, output_path)
            assert result == output_path
            assert result.exists()

    def test_csv_empty_impulses(self, sample_session):
        """Test exporting with no impulses."""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = Path(tmpdir) / "test.csv"
            export_csv(sample_session, [], output_path)

            with open(output_path) as f:
                reader = csv.reader(f)
                rows = list(reader)
                assert len(rows) == 1  # Just headers


class TestExportJson:
    """Test cases for export_json function."""

    def test_json_session_metadata(self, sample_session, sample_impulses):
        """Test that JSON includes session metadata."""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = Path(tmpdir) / "test.json"
            export_json(sample_session, sample_impulses, output_path)

            with open(output_path) as f:
                data = json.load(f)

                assert "session" in data
                assert data["session"]["id"] == 1
                assert data["session"]["name"] == "Test Session"
                assert data["session"]["device_address"] == "AA:BB:CC:DD:EE:FF"
                assert data["session"]["device_name"] == "Test Device"

    def test_json_impulse_array(self, sample_session, sample_impulses):
        """Test that JSON includes impulse array."""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = Path(tmpdir) / "test.json"
            export_json(sample_session, sample_impulses, output_path)

            with open(output_path) as f:
                data = json.load(f)

                assert "impulses" in data
                assert len(data["impulses"]) == 3

                assert data["impulses"][0]["sequence_num"] == 1
                assert data["impulses"][0]["impulse_us"] == 1_000_000
                assert "received_at" in data["impulses"][0]

    def test_json_returns_path(self, sample_session, sample_impulses):
        """Test that export_json returns the output path."""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = Path(tmpdir) / "test.json"
            result = export_json(sample_session, sample_impulses, output_path)
            assert result == output_path
            assert result.exists()

    def test_json_is_valid(self, sample_session, sample_impulses):
        """Test that output is valid JSON."""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = Path(tmpdir) / "test.json"
            export_json(sample_session, sample_impulses, output_path)

            with open(output_path) as f:
                # Should not raise
                data = json.load(f)
                assert isinstance(data, dict)

    def test_json_empty_impulses(self, sample_session):
        """Test exporting with no impulses."""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = Path(tmpdir) / "test.json"
            export_json(sample_session, [], output_path)

            with open(output_path) as f:
                data = json.load(f)
                assert data["impulses"] == []

    def test_json_timestamps_iso_format(self, sample_session, sample_impulses):
        """Test that timestamps are in ISO format."""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = Path(tmpdir) / "test.json"
            export_json(sample_session, sample_impulses, output_path)

            with open(output_path) as f:
                data = json.load(f)

                # Should be parseable as ISO format
                created_at = data["session"]["created_at"]
                datetime.fromisoformat(created_at)  # Should not raise

                received_at = data["impulses"][0]["received_at"]
                datetime.fromisoformat(received_at)  # Should not raise
