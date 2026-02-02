"""Pytest fixtures for OceanEyes tests."""

import tempfile
from datetime import datetime
from pathlib import Path

import pytest

from oceaneyes.db.models import Impulse, Session
from oceaneyes.db.repository import Repository
from oceaneyes.web.app import create_app


@pytest.fixture
def temp_db_path():
    """Create a temporary database file path."""
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        yield f.name
    # Cleanup happens automatically when test ends
    Path(f.name).unlink(missing_ok=True)


@pytest.fixture
def repo(temp_db_path):
    """Create a repository with a temporary database file."""
    return Repository(temp_db_path)


@pytest.fixture
def sample_session():
    """Create a sample session for testing."""
    return Session(
        id=None,
        name="Test Session",
        created_at=datetime(2024, 1, 15, 10, 30, 0),
        device_address="AA:BB:CC:DD:EE:FF",
        device_name="Test Device",
    )


@pytest.fixture
def app(temp_db_path):
    """Create test Flask application with temporary database."""
    app = create_app(db_path=temp_db_path)
    app.config["TESTING"] = True
    return app


@pytest.fixture
def client(app):
    """Create test client."""
    return app.test_client()


@pytest.fixture
def sample_session_in_db(app):
    """Create a sample session in the database and return its ID."""
    repo = app.repository
    session = Session(
        id=None,
        name="Test Session",
        created_at=datetime(2024, 1, 15, 10, 30, 0),
        device_address="AA:BB:CC:DD:EE:FF",
        device_name="Test Device",
    )
    session_id = repo.create_session(session)

    # Add some impulses
    impulses = [
        Impulse(None, session_id, 1, 1_000_000, datetime.now()),
        Impulse(None, session_id, 2, 900_000, datetime.now()),
        Impulse(None, session_id, 3, 800_000, datetime.now()),
    ]
    repo.add_impulses(impulses)

    return session_id
