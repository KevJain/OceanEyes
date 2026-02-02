"""Signal filtering implementations for impulse data."""

import math
from dataclasses import dataclass
from enum import Enum


class FilterType(Enum):
    """Available filter types."""
    NONE = "none"
    MEDIAN = "median"
    WEIGHTED_MEDIAN = "weighted_median"
    KALMAN = "kalman"
    UNSCENTED_KALMAN = "unscented_kalman"
    SAVITZKY_GOLAY = "savitzky_golay"


@dataclass
class FilterParams:
    """Parameters for filtering."""
    filter_type: FilterType = FilterType.NONE
    window_size: int = 5
    polynomial_order: int = 2  # For Savitzky-Golay
    kalman_q: float = 0.001  # Process noise
    kalman_r: float = 0.1  # Measurement noise


def median_filter(data: list[float], window_size: int = 5) -> list[float]:
    """
    Apply median filter to data.

    Args:
        data: Input data
        window_size: Size of the sliding window (should be odd)

    Returns:
        Filtered data
    """
    if not data:
        return []

    if window_size % 2 == 0:
        window_size += 1

    half_window = window_size // 2
    result = []

    for i in range(len(data)):
        start = max(0, i - half_window)
        end = min(len(data), i + half_window + 1)
        window = sorted(data[start:end])
        result.append(window[len(window) // 2])

    return result


def weighted_median_filter(
    data: list[float], window_size: int = 5
) -> list[float]:
    """
    Apply weighted median filter with triangular weights.

    Weights are highest at center and decrease linearly toward edges.

    Args:
        data: Input data
        window_size: Size of the sliding window (should be odd)

    Returns:
        Filtered data
    """
    if not data:
        return []

    if window_size % 2 == 0:
        window_size += 1

    half_window = window_size // 2
    result = []

    # Create triangular weights: [1, 2, 3, ..., half+1, ..., 3, 2, 1]
    base_weights = list(range(1, half_window + 2)) + list(range(half_window, 0, -1))

    for i in range(len(data)):
        start = max(0, i - half_window)
        end = min(len(data), i + half_window + 1)

        window_data = data[start:end]

        # Adjust weights for edge cases
        weight_start = half_window - (i - start)
        weight_end = weight_start + len(window_data)
        weights = base_weights[weight_start:weight_end]

        # Create weighted list and sort
        weighted_pairs = sorted(zip(window_data, weights), key=lambda x: x[0])

        # Find weighted median
        total_weight = sum(weights)
        cumulative = 0
        for value, weight in weighted_pairs:
            cumulative += weight
            if cumulative >= total_weight / 2:
                result.append(value)
                break

    return result


def kalman_filter(
    data: list[float], q: float = 0.001, r: float = 0.1
) -> list[float]:
    """
    Apply 1D Kalman filter.

    Args:
        data: Input data
        q: Process noise covariance
        r: Measurement noise covariance

    Returns:
        Filtered data
    """
    if not data:
        return []

    # Initialize
    x = data[0]  # State estimate
    p = 1.0  # Error covariance

    result = []

    for measurement in data:
        # Predict
        x_pred = x
        p_pred = p + q

        # Update
        k = p_pred / (p_pred + r)  # Kalman gain
        x = x_pred + k * (measurement - x_pred)
        p = (1 - k) * p_pred

        result.append(x)

    return result


def unscented_kalman_filter(
    data: list[float], q: float = 0.001, r: float = 0.1
) -> list[float]:
    """
    Apply Unscented Kalman filter for 1D state estimation.

    For 1D linear case, UKF reduces to standard Kalman filter,
    but this implementation uses sigma points for extensibility.

    Args:
        data: Input data
        q: Process noise covariance
        r: Measurement noise covariance

    Returns:
        Filtered data
    """
    if not data:
        return []

    # UKF parameters
    n = 1  # State dimension
    alpha = 0.001
    beta = 2.0
    kappa = 0.0
    lambda_ = alpha**2 * (n + kappa) - n

    # Weights
    w_m_0 = lambda_ / (n + lambda_)
    w_c_0 = w_m_0 + (1 - alpha**2 + beta)
    w_i = 1 / (2 * (n + lambda_))

    # Initialize
    x = data[0]
    p = 1.0

    result = []

    for measurement in data:
        # Generate sigma points
        sqrt_term = math.sqrt((n + lambda_) * p)
        sigma_points = [x, x + sqrt_term, x - sqrt_term]

        # Predict (identity dynamics for 1D)
        x_pred = w_m_0 * sigma_points[0] + w_i * (sigma_points[1] + sigma_points[2])
        p_pred = (
            w_c_0 * (sigma_points[0] - x_pred) ** 2
            + w_i * ((sigma_points[1] - x_pred) ** 2 + (sigma_points[2] - x_pred) ** 2)
            + q
        )

        # Update
        y_pred = x_pred  # Measurement model is identity
        p_yy = p_pred + r
        p_xy = p_pred

        k = p_xy / p_yy
        x = x_pred + k * (measurement - y_pred)
        p = p_pred - k * p_yy * k

        result.append(x)

    return result


def savitzky_golay_filter(
    data: list[float], window_size: int = 5, poly_order: int = 2
) -> list[float]:
    """
    Apply Savitzky-Golay filter.

    Args:
        data: Input data
        window_size: Size of the sliding window (should be odd)
        poly_order: Order of the polynomial (must be less than window_size)

    Returns:
        Filtered data
    """
    if not data:
        return []

    if window_size % 2 == 0:
        window_size += 1

    if poly_order >= window_size:
        poly_order = window_size - 1

    half_window = window_size // 2

    # Precompute convolution coefficients using least squares
    # For the central point derivative order 0
    coeffs = _savgol_coeffs(window_size, poly_order)

    result = []

    for i in range(len(data)):
        if i < half_window:
            # Left edge: use polynomial fit
            end = min(window_size, len(data))
            window = data[:end]
            result.append(_polyfit_point(window, poly_order, i))
        elif i >= len(data) - half_window:
            # Right edge: use polynomial fit
            start = max(0, len(data) - window_size)
            window = data[start:]
            local_idx = i - start
            result.append(_polyfit_point(window, poly_order, local_idx))
        else:
            # Interior: use convolution
            start = i - half_window
            window = data[start : start + window_size]
            result.append(sum(c * v for c, v in zip(coeffs, window)))

    return result


def _savgol_coeffs(window_size: int, poly_order: int) -> list[float]:
    """Compute Savitzky-Golay convolution coefficients."""
    half = window_size // 2
    # Build Vandermonde matrix
    x = list(range(-half, half + 1))

    # Create matrix J where J[i][j] = x[i]^j
    j_matrix = [[xi**p for p in range(poly_order + 1)] for xi in x]

    # Solve normal equations: (J^T J)^-1 J^T for row corresponding to x=0
    # For derivative order 0, we want first row of (J^T J)^-1 J^T

    # Compute J^T J
    jtj = [[0.0] * (poly_order + 1) for _ in range(poly_order + 1)]
    for i in range(poly_order + 1):
        for j in range(poly_order + 1):
            for k in range(window_size):
                jtj[i][j] += j_matrix[k][i] * j_matrix[k][j]

    # Invert J^T J using Gauss-Jordan elimination
    inv = _matrix_inverse(jtj)

    # Compute first row of (J^T J)^-1 J^T
    coeffs = []
    for k in range(window_size):
        coeff = sum(inv[0][j] * j_matrix[k][j] for j in range(poly_order + 1))
        coeffs.append(coeff)

    return coeffs


def _matrix_inverse(matrix: list[list[float]]) -> list[list[float]]:
    """Invert a matrix using Gauss-Jordan elimination."""
    n = len(matrix)
    # Augment with identity
    aug = [row[:] + [1.0 if i == j else 0.0 for j in range(n)] for i, row in enumerate(matrix)]

    for col in range(n):
        # Find pivot
        max_row = max(range(col, n), key=lambda r: abs(aug[r][col]))
        aug[col], aug[max_row] = aug[max_row], aug[col]

        pivot = aug[col][col]
        if abs(pivot) < 1e-10:
            pivot = 1e-10

        # Scale pivot row
        aug[col] = [x / pivot for x in aug[col]]

        # Eliminate column
        for row in range(n):
            if row != col:
                factor = aug[row][col]
                aug[row] = [aug[row][i] - factor * aug[col][i] for i in range(2 * n)]

    # Extract inverse
    return [row[n:] for row in aug]


def _polyfit_point(data: list[float], order: int, eval_idx: int) -> float:
    """Fit polynomial and evaluate at given index."""
    n = len(data)
    if n == 0:
        return 0.0

    order = min(order, n - 1)

    # Build Vandermonde and solve least squares
    x = list(range(n))
    coeffs = _polyfit(x, data, order)

    # Evaluate polynomial at eval_idx
    result = 0.0
    for i, c in enumerate(coeffs):
        result += c * (eval_idx**i)

    return result


def _polyfit(x: list[float], y: list[float], order: int) -> list[float]:
    """Fit polynomial using least squares."""
    n = len(x)

    # Build Vandermonde matrix
    v = [[xi**p for p in range(order + 1)] for xi in x]

    # Compute V^T V
    vtv = [[0.0] * (order + 1) for _ in range(order + 1)]
    for i in range(order + 1):
        for j in range(order + 1):
            for k in range(n):
                vtv[i][j] += v[k][i] * v[k][j]

    # Compute V^T y
    vty = [0.0] * (order + 1)
    for i in range(order + 1):
        for k in range(n):
            vty[i] += v[k][i] * y[k]

    # Solve (V^T V) c = V^T y
    inv = _matrix_inverse(vtv)
    coeffs = [sum(inv[i][j] * vty[j] for j in range(order + 1)) for i in range(order + 1)]

    return coeffs


def apply_filter(data: list[float], params: FilterParams) -> list[float]:
    """
    Apply the specified filter to data.

    Args:
        data: Input data
        params: Filter parameters

    Returns:
        Filtered data
    """
    if params.filter_type == FilterType.NONE:
        return data[:]
    elif params.filter_type == FilterType.MEDIAN:
        return median_filter(data, params.window_size)
    elif params.filter_type == FilterType.WEIGHTED_MEDIAN:
        return weighted_median_filter(data, params.window_size)
    elif params.filter_type == FilterType.KALMAN:
        return kalman_filter(data, params.kalman_q, params.kalman_r)
    elif params.filter_type == FilterType.UNSCENTED_KALMAN:
        return unscented_kalman_filter(data, params.kalman_q, params.kalman_r)
    elif params.filter_type == FilterType.SAVITZKY_GOLAY:
        return savitzky_golay_filter(data, params.window_size, params.polynomial_order)
    else:
        return data[:]
