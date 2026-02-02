"""Tests for Flask routes."""

import json

import pytest


# Note: app, client, and sample_session_in_db_in_db fixtures are defined in conftest.py


class TestSessionListPage:
    """Test cases for session list page."""

    def test_get_session_list_empty(self, client):
        """Test session list page with no sessions."""
        response = client.get("/")
        assert response.status_code == 200
        assert b"OceanEyes" in response.data

    def test_get_session_list_with_sessions(self, client, sample_session_in_db):
        """Test session list page shows sessions."""
        response = client.get("/")
        assert response.status_code == 200
        assert b"Test Session" in response.data


class TestSessionDetailPage:
    """Test cases for session detail page."""

    def test_get_session_detail(self, client, sample_session_in_db):
        """Test session detail page returns 200."""
        response = client.get(f"/session/{sample_session_in_db}")
        assert response.status_code == 200
        assert b"Test Session" in response.data

    def test_get_session_detail_not_found(self, client):
        """Test session detail returns 404 for invalid ID."""
        response = client.get("/session/999")
        assert response.status_code == 404

    def test_session_detail_shows_stats(self, client, sample_session_in_db):
        """Test session detail page shows statistics."""
        response = client.get(f"/session/{sample_session_in_db}")
        assert response.status_code == 200
        # Should show RPM stats
        assert b"Average RPM" in response.data or b"avg_rpm" in response.data.lower()


class TestDeleteSession:
    """Test cases for session deletion."""

    def test_delete_session(self, client, app, sample_session_in_db):
        """Test deleting a session."""
        response = client.post(f"/session/{sample_session_in_db}/delete")
        # Should redirect to session list
        assert response.status_code == 302

        # Session should be gone
        repo = app.repository
        assert repo.get_session(sample_session_in_db) is None

    def test_delete_session_not_found(self, client):
        """Test deleting non-existent session returns 404."""
        response = client.post("/session/999/delete")
        assert response.status_code == 404


class TestApiImpulses:
    """Test cases for impulses API endpoint."""

    def test_get_impulses_paginated(self, client, sample_session_in_db):
        """Test paginated impulses API."""
        response = client.get(f"/api/session/{sample_session_in_db}/impulses")
        assert response.status_code == 200

        data = json.loads(response.data)
        assert "impulses" in data
        assert "page" in data
        assert "total" in data
        assert "total_pages" in data
        assert len(data["impulses"]) == 3

    def test_get_impulses_page_param(self, client, sample_session_in_db):
        """Test impulses API respects page parameter."""
        response = client.get(f"/api/session/{sample_session_in_db}/impulses?page=1")
        assert response.status_code == 200

        data = json.loads(response.data)
        assert data["page"] == 1

    def test_get_impulses_not_found(self, client):
        """Test impulses API returns 404 for invalid session."""
        response = client.get("/api/session/999/impulses")
        assert response.status_code == 404

    def test_impulses_contain_expected_fields(self, client, sample_session_in_db):
        """Test that impulse data contains expected fields."""
        response = client.get(f"/api/session/{sample_session_in_db}/impulses")
        data = json.loads(response.data)

        impulse = data["impulses"][0]
        assert "index" in impulse
        assert "impulse_us" in impulse
        assert "cumulative_time_us" in impulse


class TestApiChartData:
    """Test cases for chart data API endpoint."""

    def test_get_chart_data(self, client, sample_session_in_db):
        """Test chart data API returns data."""
        response = client.get(f"/api/session/{sample_session_in_db}/chart-data")
        assert response.status_code == 200

        data = json.loads(response.data)
        assert "rpm" in data
        assert "impulse_time" in data

    def test_chart_data_rpm_structure(self, client, sample_session_in_db):
        """Test RPM chart data structure."""
        response = client.get(f"/api/session/{sample_session_in_db}/chart-data")
        data = json.loads(response.data)

        assert "impulse_numbers" in data["rpm"]
        assert "values" in data["rpm"]
        assert len(data["rpm"]["impulse_numbers"]) == len(data["rpm"]["values"])

    def test_chart_data_impulse_time_structure(self, client, sample_session_in_db):
        """Test impulse time chart data structure."""
        response = client.get(f"/api/session/{sample_session_in_db}/chart-data")
        data = json.loads(response.data)

        assert "impulse_numbers" in data["impulse_time"]
        assert "values" in data["impulse_time"]
        assert len(data["impulse_time"]["values"]) == 3

    def test_chart_data_not_found(self, client):
        """Test chart data API returns 404 for invalid session."""
        response = client.get("/api/session/999/chart-data")
        assert response.status_code == 404


class TestExportEndpoints:
    """Test cases for export endpoints."""

    def test_export_csv(self, client, sample_session_in_db):
        """Test CSV export endpoint."""
        response = client.get(f"/session/{sample_session_in_db}/export/csv")
        assert response.status_code == 200
        assert response.content_type == "text/csv; charset=utf-8"

    def test_export_json(self, client, sample_session_in_db):
        """Test JSON export endpoint."""
        response = client.get(f"/session/{sample_session_in_db}/export/json")
        assert response.status_code == 200
        assert response.content_type == "application/json"

    def test_export_invalid_format(self, client, sample_session_in_db):
        """Test export with invalid format returns 400."""
        response = client.get(f"/session/{sample_session_in_db}/export/xml")
        assert response.status_code == 400

    def test_export_session_not_found(self, client):
        """Test export for non-existent session returns 404."""
        response = client.get("/session/999/export/csv")
        assert response.status_code == 404


class TestErrorHandling:
    """Test cases for error handling."""

    def test_404_page(self, client):
        """Test 404 error page."""
        response = client.get("/nonexistent-page")
        assert response.status_code == 404
