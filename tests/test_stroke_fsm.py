"""Tests for stroke detection finite state machine."""

import pytest

from oceaneyes.analysis.stroke_fsm import (
    Phase,
    Stroke,
    StrokeFSM,
    detect_strokes,
    get_stroke_rate_series,
)


class TestStroke:
    """Test cases for Stroke dataclass."""

    def test_duration_us(self):
        """Test duration calculation."""
        stroke = Stroke(
            start_time_us=1_000_000,
            end_time_us=3_000_000,
            drive_duration_us=1_000_000,
            recovery_duration_us=1_000_000,
        )
        assert stroke.duration_us == 2_000_000

    def test_rate_spm_normal(self):
        """Test stroke rate calculation (strokes per minute)."""
        # 2 second stroke = 30 strokes per minute
        stroke = Stroke(
            start_time_us=0,
            end_time_us=2_000_000,
            drive_duration_us=1_000_000,
            recovery_duration_us=1_000_000,
        )
        assert stroke.rate_spm == 30.0

    def test_rate_spm_fast(self):
        """Test stroke rate for fast rowing (1.5 second stroke = 40 SPM)."""
        stroke = Stroke(
            start_time_us=0,
            end_time_us=1_500_000,
            drive_duration_us=750_000,
            recovery_duration_us=750_000,
        )
        assert stroke.rate_spm == 40.0

    def test_rate_spm_zero_duration(self):
        """Test stroke rate returns 0 for zero duration."""
        stroke = Stroke(
            start_time_us=1_000_000,
            end_time_us=1_000_000,
            drive_duration_us=0,
            recovery_duration_us=0,
        )
        assert stroke.rate_spm == 0


class TestStrokeFSM:
    """Test cases for StrokeFSM class."""

    def test_initial_state_is_recovery(self):
        """Test that FSM starts in RECOVERY state."""
        fsm = StrokeFSM()
        assert fsm.state == Phase.RECOVERY

    def test_recovery_to_drive_transition(self):
        """Test transition from RECOVERY to DRIVE on acceleration."""
        fsm = StrokeFSM()
        # First impulse sets prev_dt
        fsm.process_impulse(1_000_000)
        assert fsm.state == Phase.RECOVERY

        # Shorter impulse = accelerating = transition to DRIVE
        fsm.process_impulse(900_000)
        assert fsm.state == Phase.DRIVE

    def test_drive_to_recovery_transition(self):
        """Test transition from DRIVE to RECOVERY on deceleration."""
        fsm = StrokeFSM()
        # Setup: get to DRIVE state
        fsm.process_impulse(1_000_000)
        fsm.process_impulse(900_000)  # accelerating -> DRIVE
        assert fsm.state == Phase.DRIVE

        # Longer impulse = decelerating = transition to RECOVERY
        fsm.process_impulse(1_100_000)
        assert fsm.state == Phase.RECOVERY

    def test_no_transition_on_equal_impulses(self):
        """Test that equal consecutive impulses don't cause transition."""
        fsm = StrokeFSM()
        fsm.process_impulse(1_000_000)
        fsm.process_impulse(900_000)  # -> DRIVE
        assert fsm.state == Phase.DRIVE

        # Equal impulse should not transition
        fsm.process_impulse(900_000)
        assert fsm.state == Phase.DRIVE

    def test_complete_stroke_detection(self):
        """Test detection of a complete stroke (drive + recovery cycle)."""
        fsm = StrokeFSM()

        # Simulate: steady -> accelerate (drive) -> decelerate (recovery) -> accelerate (new drive)
        # This completes one stroke when we start the second drive phase

        # Initial steady state
        fsm.process_impulse(1_000_000)

        # Drive phase (accelerating)
        fsm.process_impulse(900_000)
        fsm.process_impulse(800_000)
        fsm.process_impulse(700_000)

        # Recovery phase (decelerating)
        fsm.process_impulse(800_000)
        fsm.process_impulse(900_000)
        fsm.process_impulse(1_000_000)

        # New drive phase - this should complete the first stroke
        stroke = fsm.process_impulse(900_000)

        assert len(fsm.strokes) == 1
        assert stroke is not None
        assert stroke.rate_spm > 0

    def test_process_all_returns_strokes(self):
        """Test that process_all returns list of detected strokes."""
        fsm = StrokeFSM()

        # Create impulse pattern with multiple strokes
        impulses = [
            1_000_000,  # steady
            900_000,
            800_000,
            700_000,  # drive
            800_000,
            900_000,
            1_000_000,  # recovery
            900_000,
            800_000,
            700_000,  # drive
            800_000,
            900_000,
            1_000_000,  # recovery
            900_000,  # start of next drive
        ]

        strokes = fsm.process_all(impulses)
        assert len(strokes) >= 1


class TestDetectStrokes:
    """Test cases for detect_strokes convenience function."""

    def test_detect_strokes_empty_list(self):
        """Test with empty impulse list."""
        strokes = detect_strokes([])
        assert strokes == []

    def test_detect_strokes_single_impulse(self):
        """Test with single impulse (not enough data for stroke)."""
        strokes = detect_strokes([1_000_000])
        assert strokes == []

    def test_detect_strokes_typical_session(self):
        """Test with typical rowing session pattern."""
        # Simulate a few rowing strokes
        impulses = []
        for _ in range(3):  # 3 strokes
            # Drive phase (accelerating)
            impulses.extend([1_000_000, 900_000, 800_000, 700_000, 600_000])
            # Recovery phase (decelerating)
            impulses.extend([700_000, 800_000, 900_000, 1_000_000, 1_100_000])

        strokes = detect_strokes(impulses)
        # Should detect at least 1 stroke (first stroke completes when second starts)
        assert len(strokes) >= 1


class TestGetStrokeRateSeries:
    """Test cases for get_stroke_rate_series function."""

    def test_empty_strokes(self):
        """Test with empty stroke list."""
        series = get_stroke_rate_series([])
        assert series == []

    def test_single_stroke(self):
        """Test with single stroke."""
        stroke = Stroke(
            start_time_us=0,
            end_time_us=2_000_000,
            drive_duration_us=1_000_000,
            recovery_duration_us=1_000_000,
        )
        series = get_stroke_rate_series([stroke])

        assert len(series) == 1
        time_seconds, rate_spm = series[0]
        assert time_seconds == 2.0  # end_time_us / 1_000_000
        assert rate_spm == 30.0

    def test_multiple_strokes(self):
        """Test with multiple strokes."""
        strokes = [
            Stroke(0, 2_000_000, 1_000_000, 1_000_000),  # 30 SPM
            Stroke(2_000_000, 4_000_000, 1_000_000, 1_000_000),  # 30 SPM
            Stroke(4_000_000, 5_500_000, 750_000, 750_000),  # 40 SPM
        ]
        series = get_stroke_rate_series(strokes)

        assert len(series) == 3
        assert series[0] == (2.0, 30.0)
        assert series[1] == (4.0, 30.0)
        assert series[2] == (5.5, 40.0)
