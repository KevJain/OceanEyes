"""Kinematics calculations using Theil-Sen regression."""

import math
from dataclasses import dataclass

# Constants
RADIANS_PER_IMPULSE = 2 * math.pi / 8  # Each impulse = one magnet pass, 8 magnets per revolution
FLYWHEEL_MOMENT_OF_INERTIA = 0.08196  # kg*m^2


@dataclass
class KinematicsData:
    """Kinematics data computed from impulses."""
    elapsed_time_s: list[float]  # Elapsed time in seconds for each impulse
    angular_velocity: list[float]  # rad/s
    angular_acceleration: list[float]  # rad/s^2
    rpm: list[float]  # revolutions per minute
    torque: list[float]  # N*m


def theil_sen_slope(x: list[float], y: list[float]) -> float:
    """
    Compute Theil-Sen estimator (median of pairwise slopes).

    More robust to outliers than ordinary least squares.

    Args:
        x: Independent variable values
        y: Dependent variable values

    Returns:
        Estimated slope
    """
    n = len(x)
    if n < 2:
        return 0.0

    slopes = []
    for i in range(n):
        for j in range(i + 1, n):
            dx = x[j] - x[i]
            if abs(dx) > 1e-12:
                slopes.append((y[j] - y[i]) / dx)

    if not slopes:
        return 0.0

    slopes.sort()
    mid = len(slopes) // 2
    if len(slopes) % 2 == 0:
        return (slopes[mid - 1] + slopes[mid]) / 2
    return slopes[mid]


def compute_angular_velocity(
    impulse_times_us: list[int],
    window_size: int = 5
) -> tuple[list[float], list[float]]:
    """
    Compute angular velocity using Theil-Sen regression.

    Each impulse represents RADIANS_PER_IMPULSE of angular displacement.
    Angular velocity is estimated as the derivative of cumulative angular displacement.

    Args:
        impulse_times_us: List of impulse durations in microseconds
        window_size: Number of samples to use for regression

    Returns:
        Tuple of (elapsed_times_seconds, angular_velocities_rad_s)
    """
    if not impulse_times_us:
        return [], []

    n = len(impulse_times_us)
    half_window = window_size // 2

    # Compute cumulative time and angular displacement
    cumulative_time_s = []
    cumulative_angle = []
    total_time_us = 0

    for i, dt_us in enumerate(impulse_times_us):
        total_time_us += dt_us
        cumulative_time_s.append(total_time_us / 1_000_000)
        cumulative_angle.append((i + 1) * RADIANS_PER_IMPULSE)

    # Compute angular velocity at each point using Theil-Sen
    angular_velocity = []

    for i in range(n):
        start = max(0, i - half_window)
        end = min(n, i + half_window + 1)

        t_window = cumulative_time_s[start:end]
        theta_window = cumulative_angle[start:end]

        omega = theil_sen_slope(t_window, theta_window)
        angular_velocity.append(omega)

    return cumulative_time_s, angular_velocity


def compute_angular_acceleration(
    elapsed_times_s: list[float],
    angular_velocity: list[float],
    window_size: int = 5
) -> list[float]:
    """
    Compute angular acceleration using Theil-Sen regression on angular velocity.

    Args:
        elapsed_times_s: Elapsed time at each sample
        angular_velocity: Angular velocity at each sample (rad/s)
        window_size: Number of samples to use for regression

    Returns:
        Angular acceleration at each sample (rad/s^2)
    """
    if not angular_velocity:
        return []

    n = len(angular_velocity)
    half_window = window_size // 2

    angular_acceleration = []

    for i in range(n):
        start = max(0, i - half_window)
        end = min(n, i + half_window + 1)

        t_window = elapsed_times_s[start:end]
        omega_window = angular_velocity[start:end]

        alpha = theil_sen_slope(t_window, omega_window)
        angular_acceleration.append(alpha)

    return angular_acceleration


def compute_rpm(angular_velocity: list[float]) -> list[float]:
    """
    Convert angular velocity to RPM.

    RPM = angular_velocity * 60 / (2 * pi)

    Args:
        angular_velocity: Angular velocity in rad/s

    Returns:
        RPM values
    """
    return [omega * 60 / (2 * math.pi) for omega in angular_velocity]


def compute_torque(angular_acceleration: list[float]) -> list[float]:
    """
    Compute torque from angular acceleration.

    Torque = moment_of_inertia * angular_acceleration

    Args:
        angular_acceleration: Angular acceleration in rad/s^2

    Returns:
        Torque values in N*m
    """
    return [FLYWHEEL_MOMENT_OF_INERTIA * alpha for alpha in angular_acceleration]


def compute_kinematics(
    impulse_times_us: list[int],
    window_size: int = 5
) -> KinematicsData:
    """
    Compute all kinematics data from impulse times.

    Args:
        impulse_times_us: List of impulse durations in microseconds
        window_size: Number of samples for Theil-Sen regression

    Returns:
        KinematicsData with all computed values
    """
    elapsed_time_s, angular_velocity = compute_angular_velocity(
        impulse_times_us, window_size
    )
    angular_acceleration = compute_angular_acceleration(
        elapsed_time_s, angular_velocity, window_size
    )
    rpm = compute_rpm(angular_velocity)
    torque = compute_torque(angular_acceleration)

    return KinematicsData(
        elapsed_time_s=elapsed_time_s,
        angular_velocity=angular_velocity,
        angular_acceleration=angular_acceleration,
        rpm=rpm,
        torque=torque,
    )
