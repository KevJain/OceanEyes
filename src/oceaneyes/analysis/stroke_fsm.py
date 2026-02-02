"""Finite state machine for stroke detection."""

from dataclasses import dataclass
from enum import Enum


class Phase(Enum):
    """Rowing phase."""

    DRIVE = "drive"
    RECOVERY = "recovery"


@dataclass
class Stroke:
    """Represents a complete rowing stroke."""

    start_time_us: int
    end_time_us: int
    drive_duration_us: int
    recovery_duration_us: int

    @property
    def duration_us(self) -> int:
        """Total stroke duration in microseconds."""
        return self.end_time_us - self.start_time_us

    @property
    def rate_spm(self) -> float:
        """Strokes per minute."""
        if self.duration_us <= 0:
            return 0
        return 60_000_000 / self.duration_us


class StrokeFSM:
    """
    Finite state machine for stroke detection.

    Detects drive and recovery phases based on flywheel acceleration:
    - Drive phase: Flywheel accelerating (impulse intervals shortening)
    - Recovery phase: Flywheel decelerating (impulse intervals lengthening)
    """

    def __init__(self):
        self.state = Phase.RECOVERY
        self.strokes: list[Stroke] = []
        self._prev_dt: int | None = None
        self._cumulative_time_us = 0
        self._stroke_start_us = 0
        self._drive_start_us = 0
        self._drive_end_us = 0

    def process_impulse(self, impulse_us: int) -> Stroke | None:
        """
        Process a single impulse. Returns a Stroke if one completes.

        State transitions:
        - RECOVERY -> DRIVE: when current_dt < prev_dt (accelerating)
        - DRIVE -> RECOVERY: when current_dt > prev_dt (decelerating)

        Args:
            impulse_us: Impulse duration in microseconds

        Returns:
            Completed Stroke if a stroke cycle finished, else None
        """
        self._cumulative_time_us += impulse_us
        completed_stroke = None

        if self._prev_dt is not None:
            if impulse_us < self._prev_dt:
                # Accelerating
                if self.state == Phase.RECOVERY:
                    # Transition to drive
                    self.state = Phase.DRIVE
                    self._drive_start_us = self._cumulative_time_us - impulse_us

                    # If we have a previous stroke start, complete the stroke
                    if self._stroke_start_us > 0 and self._drive_end_us > 0:
                        completed_stroke = Stroke(
                            start_time_us=self._stroke_start_us,
                            end_time_us=self._drive_start_us,
                            drive_duration_us=(
                                self._drive_end_us - self._stroke_start_us
                            ),
                            recovery_duration_us=(
                                self._drive_start_us - self._drive_end_us
                            ),
                        )
                        self.strokes.append(completed_stroke)

                    self._stroke_start_us = self._drive_start_us

            elif impulse_us > self._prev_dt:
                # Decelerating
                if self.state == Phase.DRIVE:
                    # Transition to recovery
                    self.state = Phase.RECOVERY
                    self._drive_end_us = self._cumulative_time_us - impulse_us

        self._prev_dt = impulse_us
        return completed_stroke

    def process_all(self, impulses: list[int]) -> list[Stroke]:
        """
        Process all impulses and return detected strokes.

        Args:
            impulses: List of impulse values in microseconds

        Returns:
            List of detected strokes
        """
        for impulse in impulses:
            self.process_impulse(impulse)
        return self.strokes


def detect_strokes(impulses: list[int]) -> list[Stroke]:
    """
    Detect strokes from impulse data.

    Convenience function that creates an FSM and processes all impulses.

    Args:
        impulses: List of impulse values in microseconds

    Returns:
        List of detected strokes
    """
    fsm = StrokeFSM()
    return fsm.process_all(impulses)


def get_stroke_rate_series(
    strokes: list[Stroke],
) -> list[tuple[float, float]]:
    """
    Get stroke rate as a time series.

    Args:
        strokes: List of detected strokes

    Returns:
        List of (time_seconds, stroke_rate_spm) tuples
    """
    return [
        (stroke.end_time_us / 1_000_000, stroke.rate_spm) for stroke in strokes
    ]
