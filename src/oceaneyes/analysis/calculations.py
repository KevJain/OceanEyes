"""Analysis calculations for RPM, statistics, and smoothing."""

from dataclasses import dataclass

from .stroke_fsm import Stroke


@dataclass
class SessionStats:
    """Summary statistics for a session."""

    avg_rpm: float
    peak_rpm: float
    avg_stroke_rate: float
    peak_stroke_rate: float
    duration_seconds: float
    total_impulses: int


def calculate_rpm_series(impulses: list[int]) -> list[tuple[float, float]]:
    """
    Calculate RPM for each impulse.

    Each impulse represents one magnet pass (8 magnets per revolution):
    RPM = 60,000,000 / (impulse_us * 8)

    Args:
        impulses: List of impulse values in microseconds

    Returns:
        List of (cumulative_time_seconds, rpm) tuples
    """
    rpm_series = []
    cumulative_us = 0

    for impulse_us in impulses:
        cumulative_us += impulse_us

        if impulse_us > 0:
            # Each impulse is 1/8 of a revolution
            rpm = 60_000_000 / (impulse_us * 8)
            time_seconds = cumulative_us / 1_000_000
            rpm_series.append((time_seconds, rpm))

    return rpm_series


def apply_ema(values: list[float], alpha: float = 0.3) -> list[float]:
    """
    Apply Exponential Moving Average smoothing.

    EMA[n] = alpha * value[n] + (1 - alpha) * EMA[n-1]

    Args:
        values: Input values to smooth
        alpha: Smoothing factor (0 < alpha <= 1), higher = more responsive

    Returns:
        Smoothed values
    """
    if not values:
        return []

    smoothed = [values[0]]
    for value in values[1:]:
        smoothed.append(alpha * value + (1 - alpha) * smoothed[-1])

    return smoothed


def calculate_session_stats(
    impulses: list[int], strokes: list[Stroke]
) -> SessionStats:
    """
    Calculate all summary statistics for a session.

    Args:
        impulses: List of impulse values in microseconds
        strokes: List of detected strokes

    Returns:
        SessionStats with all computed metrics
    """
    rpm_series = calculate_rpm_series(impulses)
    rpm_values = [rpm for _, rpm in rpm_series]
    stroke_rates = [s.rate_spm for s in strokes]

    total_time_us = sum(impulses)

    return SessionStats(
        avg_rpm=sum(rpm_values) / len(rpm_values) if rpm_values else 0,
        peak_rpm=max(rpm_values) if rpm_values else 0,
        avg_stroke_rate=(
            sum(stroke_rates) / len(stroke_rates) if stroke_rates else 0
        ),
        peak_stroke_rate=max(stroke_rates) if stroke_rates else 0,
        duration_seconds=total_time_us / 1_000_000,
        total_impulses=len(impulses),
    )
