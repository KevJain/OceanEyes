"""Tests for database repository."""

from datetime import datetime

import pytest

from oceaneyes.db.models import Impulse, Session


# Note: repo and sample_session fixtures are defined in conftest.py


class TestSessionOperations:
    """Test cases for session CRUD operations."""

    def test_create_session_returns_id(self, repo, sample_session):
        """Test that create_session returns the new session ID."""
        session_id = repo.create_session(sample_session)
        assert session_id is not None
        assert isinstance(session_id, int)
        assert session_id > 0

    def test_get_session_by_id(self, repo, sample_session):
        """Test retrieving a session by ID."""
        session_id = repo.create_session(sample_session)
        retrieved = repo.get_session(session_id)

        assert retrieved is not None
        assert retrieved.id == session_id
        assert retrieved.name == sample_session.name
        assert retrieved.device_address == sample_session.device_address
        assert retrieved.device_name == sample_session.device_name

    def test_get_session_nonexistent_returns_none(self, repo):
        """Test that get_session returns None for non-existent ID."""
        result = repo.get_session(999)
        assert result is None

    def test_get_all_sessions_empty(self, repo):
        """Test get_all_sessions returns empty list initially."""
        sessions = repo.get_all_sessions()
        assert sessions == []

    def test_get_all_sessions_ordered_by_created_at_desc(self, repo):
        """Test that sessions are ordered by created_at DESC."""
        session1 = Session(None, "First", datetime(2024, 1, 1))
        session2 = Session(None, "Second", datetime(2024, 1, 15))
        session3 = Session(None, "Third", datetime(2024, 1, 10))

        repo.create_session(session1)
        repo.create_session(session2)
        repo.create_session(session3)

        sessions = repo.get_all_sessions()
        assert len(sessions) == 3
        assert sessions[0].name == "Second"  # Most recent
        assert sessions[1].name == "Third"
        assert sessions[2].name == "First"  # Oldest

    def test_delete_session(self, repo, sample_session):
        """Test deleting a session."""
        session_id = repo.create_session(sample_session)
        assert repo.get_session(session_id) is not None

        result = repo.delete_session(session_id)
        assert result is True
        assert repo.get_session(session_id) is None

    def test_delete_session_nonexistent(self, repo):
        """Test deleting non-existent session returns False."""
        result = repo.delete_session(999)
        assert result is False

    def test_delete_session_cascades_to_impulses(self, repo, sample_session):
        """Test that deleting a session also deletes its impulses."""
        session_id = repo.create_session(sample_session)

        impulses = [
            Impulse(None, session_id, 1, 1_000_000, datetime.now()),
            Impulse(None, session_id, 2, 900_000, datetime.now()),
        ]
        repo.add_impulses(impulses)

        assert repo.get_impulse_count(session_id) == 2

        repo.delete_session(session_id)

        # Impulses should be deleted too
        assert repo.get_impulse_count(session_id) == 0


class TestImpulseOperations:
    """Test cases for impulse operations."""

    def test_add_impulses_bulk_insert(self, repo, sample_session):
        """Test bulk inserting impulses."""
        session_id = repo.create_session(sample_session)
        now = datetime.now()

        impulses = [
            Impulse(None, session_id, 1, 1_000_000, now),
            Impulse(None, session_id, 2, 900_000, now),
            Impulse(None, session_id, 3, 800_000, now),
        ]

        repo.add_impulses(impulses)
        assert repo.get_impulse_count(session_id) == 3

    def test_add_impulses_empty_list(self, repo, sample_session):
        """Test that adding empty list doesn't cause error."""
        session_id = repo.create_session(sample_session)
        repo.add_impulses([])
        assert repo.get_impulse_count(session_id) == 0

    def test_get_impulses_ordered_by_sequence_num(self, repo, sample_session):
        """Test that impulses are returned ordered by sequence_num."""
        session_id = repo.create_session(sample_session)
        now = datetime.now()

        # Insert out of order
        impulses = [
            Impulse(None, session_id, 3, 800_000, now),
            Impulse(None, session_id, 1, 1_000_000, now),
            Impulse(None, session_id, 2, 900_000, now),
        ]
        repo.add_impulses(impulses)

        retrieved = repo.get_impulses(session_id)
        assert len(retrieved) == 3
        assert retrieved[0].sequence_num == 1
        assert retrieved[1].sequence_num == 2
        assert retrieved[2].sequence_num == 3

    def test_get_impulse_count(self, repo, sample_session):
        """Test counting impulses."""
        session_id = repo.create_session(sample_session)
        assert repo.get_impulse_count(session_id) == 0

        impulses = [
            Impulse(None, session_id, i, 1_000_000, datetime.now())
            for i in range(1, 6)
        ]
        repo.add_impulses(impulses)

        assert repo.get_impulse_count(session_id) == 5

    def test_get_impulses_paginated_first_page(self, repo, sample_session):
        """Test paginated impulses - first page."""
        session_id = repo.create_session(sample_session)

        # Add 150 impulses
        impulses = [
            Impulse(None, session_id, i, 1_000_000, datetime.now())
            for i in range(1, 151)
        ]
        repo.add_impulses(impulses)

        page_impulses, total = repo.get_impulses_paginated(session_id, page=1, per_page=100)

        assert len(page_impulses) == 100
        assert total == 150
        assert page_impulses[0].sequence_num == 1
        assert page_impulses[99].sequence_num == 100

    def test_get_impulses_paginated_second_page(self, repo, sample_session):
        """Test paginated impulses - second page."""
        session_id = repo.create_session(sample_session)

        impulses = [
            Impulse(None, session_id, i, 1_000_000, datetime.now())
            for i in range(1, 151)
        ]
        repo.add_impulses(impulses)

        page_impulses, total = repo.get_impulses_paginated(session_id, page=2, per_page=100)

        assert len(page_impulses) == 50  # Remaining 50
        assert total == 150
        assert page_impulses[0].sequence_num == 101
        assert page_impulses[49].sequence_num == 150

    def test_get_impulse_values(self, repo, sample_session):
        """Test getting just impulse values (integers)."""
        session_id = repo.create_session(sample_session)

        impulses = [
            Impulse(None, session_id, 1, 1_000_000, datetime.now()),
            Impulse(None, session_id, 2, 900_000, datetime.now()),
            Impulse(None, session_id, 3, 800_000, datetime.now()),
        ]
        repo.add_impulses(impulses)

        values = repo.get_impulse_values(session_id)
        assert values == [1_000_000, 900_000, 800_000]

    def test_get_impulse_values_empty_session(self, repo, sample_session):
        """Test get_impulse_values for session with no impulses."""
        session_id = repo.create_session(sample_session)
        values = repo.get_impulse_values(session_id)
        assert values == []


class TestSessionWithOptionalFields:
    """Test sessions with optional device fields."""

    def test_session_without_device_info(self, repo):
        """Test creating session without device info."""
        session = Session(
            id=None,
            name="No Device",
            created_at=datetime.now(),
            device_address=None,
            device_name=None,
        )

        session_id = repo.create_session(session)
        retrieved = repo.get_session(session_id)

        assert retrieved.device_address is None
        assert retrieved.device_name is None
