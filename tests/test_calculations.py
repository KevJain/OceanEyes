"""Tests for analysis calculations."""

import pytest

from oceaneyes.analysis.calculations import (
    SessionStats,
    apply_ema,
    calculate_rpm_series,
    calculate_session_stats,
)
from oceaneyes.analysis.stroke_fsm import Stroke


class TestCalculateRpmSeries:
    """Test cases for calculate_rpm_series function."""

    def test_empty_impulses(self):
        """Test with empty impulse list."""
        result = calculate_rpm_series([])
        assert result == []

    def test_single_impulse_60rpm(self):
        """Test single impulse at 60 RPM (1,000,000 us)."""
        # RPM = 60,000,000 / 1,000,000 = 60
        result = calculate_rpm_series([1_000_000])
        assert len(result) == 1
        time_sec, rpm = result[0]
        assert time_sec == 1.0
        assert rpm == 60.0

    def test_single_impulse_30rpm(self):
        """Test single impulse at 30 RPM (2,000,000 us)."""
        # RPM = 60,000,000 / 2,000,000 = 30
        result = calculate_rpm_series([2_000_000])
        assert len(result) == 1
        time_sec, rpm = result[0]
        assert time_sec == 2.0
        assert rpm == 30.0

    def test_multiple_impulses(self):
        """Test multiple impulses with varying RPM."""
        impulses = [1_000_000, 2_000_000, 500_000]  # 60, 30, 120 RPM
        result = calculate_rpm_series(impulses)

        assert len(result) == 3
        assert result[0] == (1.0, 60.0)
        assert result[1] == (3.0, 30.0)  # cumulative time
        assert result[2] == (3.5, 120.0)

    def test_zero_impulse_skipped(self):
        """Test that zero-value impulses are skipped (would cause division by zero)."""
        impulses = [1_000_000, 0, 2_000_000]
        result = calculate_rpm_series(impulses)

        # Zero impulse should be skipped
        assert len(result) == 2
        assert result[0][1] == 60.0
        assert result[1][1] == 30.0

    def test_cumulative_time_tracking(self):
        """Test that cumulative time is correctly tracked."""
        impulses = [1_000_000, 1_000_000, 1_000_000]  # 3 seconds total
        result = calculate_rpm_series(impulses)

        assert result[0][0] == 1.0
        assert result[1][0] == 2.0
        assert result[2][0] == 3.0


class TestApplyEma:
    """Test cases for apply_ema function."""

    def test_empty_input(self):
        """Test with empty input list."""
        result = apply_ema([])
        assert result == []

    def test_single_value(self):
        """Test with single value returns that value."""
        result = apply_ema([100.0])
        assert result == [100.0]

    def test_constant_values(self):
        """Test with constant values (EMA should converge to that value)."""
        values = [50.0, 50.0, 50.0, 50.0]
        result = apply_ema(values, alpha=0.3)
        for val in result:
            assert val == 50.0

    def test_smoothing_effect(self):
        """Test that EMA smooths out sudden changes."""
        values = [100.0, 200.0, 100.0, 200.0]
        result = apply_ema(values, alpha=0.3)

        # First value unchanged
        assert result[0] == 100.0
        # Second value should be between 100 and 200
        # EMA[1] = 0.3 * 200 + 0.7 * 100 = 60 + 70 = 130
        assert result[1] == 130.0
        # Subsequent values should be smoothed
        assert 100.0 < result[2] < 200.0
        assert 100.0 < result[3] < 200.0

    def test_alpha_affects_responsiveness(self):
        """Test that higher alpha means more responsive to changes."""
        values = [0.0, 100.0]

        result_low_alpha = apply_ema(values, alpha=0.1)
        result_high_alpha = apply_ema(values, alpha=0.9)

        # Higher alpha should be closer to the new value
        assert result_high_alpha[1] > result_low_alpha[1]

    def test_default_alpha(self):
        """Test with default alpha=0.3."""
        values = [100.0, 200.0]
        result = apply_ema(values)  # default alpha=0.3

        assert result[0] == 100.0
        assert result[1] == 0.3 * 200.0 + 0.7 * 100.0


class TestCalculateSessionStats:
    """Test cases for calculate_session_stats function."""

    def test_empty_data(self):
        """Test with empty impulses and strokes."""
        stats = calculate_session_stats([], [])

        assert stats.avg_rpm == 0
        assert stats.peak_rpm == 0
        assert stats.avg_stroke_rate == 0
        assert stats.peak_stroke_rate == 0
        assert stats.duration_seconds == 0
        assert stats.total_impulses == 0

    def test_basic_stats(self):
        """Test basic statistics calculation."""
        impulses = [1_000_000, 2_000_000, 500_000]  # 60, 30, 120 RPM
        strokes = [
            Stroke(0, 2_000_000, 1_000_000, 1_000_000),  # 30 SPM
            Stroke(2_000_000, 3_500_000, 750_000, 750_000),  # 40 SPM
        ]

        stats = calculate_session_stats(impulses, strokes)

        # RPM stats
        assert stats.avg_rpm == pytest.approx((60 + 30 + 120) / 3)
        assert stats.peak_rpm == 120.0

        # Stroke rate stats
        assert stats.avg_stroke_rate == pytest.approx((30 + 40) / 2)
        assert stats.peak_stroke_rate == 40.0

        # Duration and count
        assert stats.duration_seconds == 3.5
        assert stats.total_impulses == 3

    def test_single_impulse(self):
        """Test with single impulse."""
        impulses = [1_000_000]  # 60 RPM
        strokes = []

        stats = calculate_session_stats(impulses, strokes)

        assert stats.avg_rpm == 60.0
        assert stats.peak_rpm == 60.0
        assert stats.avg_stroke_rate == 0
        assert stats.peak_stroke_rate == 0
        assert stats.duration_seconds == 1.0
        assert stats.total_impulses == 1

    def test_zero_impulse_excluded_from_rpm(self):
        """Test that zero impulses don't affect RPM calculations."""
        impulses = [1_000_000, 0, 1_000_000]  # 60 RPM, skip, 60 RPM
        strokes = []

        stats = calculate_session_stats(impulses, strokes)

        # Only non-zero impulses counted for RPM
        assert stats.avg_rpm == 60.0
        assert stats.peak_rpm == 60.0
        # But duration includes all impulses
        assert stats.duration_seconds == 2.0
        assert stats.total_impulses == 3
