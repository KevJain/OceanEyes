"""Flask routes for OceanEyes web interface."""

import re
from datetime import datetime
from zoneinfo import ZoneInfo

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    url_for,
)

from ..analysis.calculations import calculate_session_stats
from ..analysis.export import export_csv, export_json
from ..analysis.filters import FilterParams, FilterType, apply_filter
from ..analysis.kinematics import compute_kinematics
from ..analysis.stroke_fsm import detect_strokes
from ..db.repository import Repository

bp = Blueprint("main", __name__)

EASTERN = ZoneInfo("America/New_York")


def get_repo() -> Repository:
    """Get the repository from the current app."""
    return current_app.repository


def format_duration(seconds: float) -> str:
    """Format duration as HH:MM:SS."""
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    if hours > 0:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def format_timestamp_eastern(dt: datetime) -> str:
    """Convert UTC datetime to Eastern Time formatted string."""
    eastern_dt = dt.astimezone(EASTERN)
    return eastern_dt.strftime("%Y-%m-%d %I:%M:%S %p %Z")


@bp.route("/")
def session_list():
    """Display all sessions in a table."""
    repo = get_repo()
    sessions = repo.get_all_sessions()

    session_data = []
    for session in sessions:
        impulses = repo.get_impulse_values(session.id)
        impulse_count = len(impulses)

        if impulse_count > 0:
            duration_us = sum(impulses)
            duration_seconds = duration_us / 1_000_000
        else:
            duration_seconds = 0

        session_data.append(
            {
                "id": session.id,
                "name": session.name,
                "date": format_timestamp_eastern(session.created_at),
                "duration": format_duration(duration_seconds),
                "impulses": impulse_count,
            }
        )

    return render_template("session_list.html", sessions=session_data)


@bp.route("/session/<int:session_id>")
def session_detail(session_id: int):
    """Display detailed view of a session with charts."""
    repo = get_repo()
    session = repo.get_session(session_id)

    if session is None:
        abort(404)

    impulses = repo.get_impulse_values(session_id)
    impulse_count = len(impulses)

    if impulse_count > 0:
        duration_us = sum(impulses)
        duration_seconds = duration_us / 1_000_000
    else:
        duration_seconds = 0

    strokes = detect_strokes(impulses)
    stats = calculate_session_stats(impulses, strokes)

    return render_template(
        "session_detail.html",
        session={
            "id": session.id,
            "name": session.name,
            "date": format_timestamp_eastern(session.created_at),
            "duration": format_duration(duration_seconds),
            "impulses": impulse_count,
        },
        stats={
            "avg_rpm": f"{stats.avg_rpm:.1f}",
            "peak_rpm": f"{stats.peak_rpm:.1f}",
            "avg_stroke_rate": f"{stats.avg_stroke_rate:.1f}",
            "peak_stroke_rate": f"{stats.peak_stroke_rate:.1f}",
        },
    )


@bp.route("/session/<int:session_id>/delete", methods=["POST"])
def delete_session(session_id: int):
    """Delete a session after confirmation."""
    repo = get_repo()
    session = repo.get_session(session_id)

    if session is None:
        abort(404)

    repo.delete_session(session_id)
    flash(f'Session "{session.name}" has been deleted.', "success")
    return redirect(url_for("main.session_list"))


@bp.route("/session/<int:session_id>/export/<fmt>")
def export_session(session_id: int, fmt: str):
    """Export session to CSV or JSON."""
    if fmt not in ("csv", "json"):
        abort(400)

    repo = get_repo()
    session = repo.get_session(session_id)

    if session is None:
        abort(404)

    impulses = repo.get_impulses(session_id)

    if fmt == "csv":
        path = export_csv(session, impulses)
        mimetype = "text/csv"
    else:
        path = export_json(session, impulses)
        mimetype = "application/json"

    return send_file(
        path,
        mimetype=mimetype,
        as_attachment=True,
        download_name=path.name,
    )


@bp.route("/api/session/<int:session_id>/impulses")
def api_impulses(session_id: int):
    """API endpoint for paginated impulse data."""
    repo = get_repo()
    session = repo.get_session(session_id)

    if session is None:
        return jsonify({"error": "Session not found"}), 404

    page = request.args.get("page", 1, type=int)
    per_page = request.args.get("per_page", 100, type=int)

    impulses, total = repo.get_impulses_paginated(session_id, page, per_page)

    cumulative_us = 0
    if page > 1:
        prev_impulses = repo.get_impulses_paginated(session_id, 1, (page - 1) * per_page)[0]
        cumulative_us = sum(imp.impulse_us for imp in prev_impulses)

    data = []
    for imp in impulses:
        cumulative_us += imp.impulse_us
        data.append(
            {
                "index": imp.sequence_num,
                "impulse_us": imp.impulse_us,
                "cumulative_time_us": cumulative_us,
            }
        )

    return jsonify(
        {
            "impulses": data,
            "page": page,
            "per_page": per_page,
            "total": total,
            "total_pages": (total + per_page - 1) // per_page,
        }
    )


@bp.route("/api/session/<int:session_id>/chart-data")
def api_chart_data(session_id: int):
    """API endpoint for chart data with filtering and kinematics.

    Query parameters:
        filter: Filter type (none, median, weighted_median, kalman, unscented_kalman, savitzky_golay)
        window_size: Window size for filters (default: 5)
        poly_order: Polynomial order for Savitzky-Golay (default: 2)
        kalman_q: Process noise for Kalman filters (default: 0.001)
        kalman_r: Measurement noise for Kalman filters (default: 0.1)
        regression_window: Window size for Theil-Sen regression (default: 5)
        x_axis: X-axis type (impulse_number or elapsed_time)
    """
    repo = get_repo()
    session = repo.get_session(session_id)

    if session is None:
        return jsonify({"error": "Session not found"}), 404

    impulses = repo.get_impulse_values(session_id)

    # Parse filter parameters
    filter_type_str = request.args.get("filter", "none")
    window_size = request.args.get("window_size", 5, type=int)
    poly_order = request.args.get("poly_order", 2, type=int)
    kalman_q = request.args.get("kalman_q", 0.001, type=float)
    kalman_r = request.args.get("kalman_r", 0.1, type=float)
    regression_window = request.args.get("regression_window", 5, type=int)
    x_axis = request.args.get("x_axis", "impulse_number")

    # Map filter type string to enum
    filter_type_map = {
        "none": FilterType.NONE,
        "median": FilterType.MEDIAN,
        "weighted_median": FilterType.WEIGHTED_MEDIAN,
        "kalman": FilterType.KALMAN,
        "unscented_kalman": FilterType.UNSCENTED_KALMAN,
        "savitzky_golay": FilterType.SAVITZKY_GOLAY,
    }
    filter_type = filter_type_map.get(filter_type_str, FilterType.NONE)

    # Create filter params
    filter_params = FilterParams(
        filter_type=filter_type,
        window_size=window_size,
        polynomial_order=poly_order,
        kalman_q=kalman_q,
        kalman_r=kalman_r,
    )

    # Apply filter to impulse data
    impulses_float = [float(i) for i in impulses]
    filtered_impulses = apply_filter(impulses_float, filter_params)
    filtered_impulses_int = [int(round(i)) for i in filtered_impulses]

    # Compute kinematics using filtered data
    kinematics = compute_kinematics(filtered_impulses_int, regression_window)

    # Prepare x-axis data
    impulse_numbers = list(range(1, len(impulses) + 1))
    elapsed_times = kinematics.elapsed_time_s

    if x_axis == "elapsed_time":
        x_values = elapsed_times
        x_label = "Elapsed Time (s)"
    else:
        x_values = impulse_numbers
        x_label = "Impulse Number"

    # Impulse time data
    impulse_times = filtered_impulses_int

    return jsonify(
        {
            "x_values": x_values,
            "x_label": x_label,
            "rpm": {
                "values": kinematics.rpm,
            },
            "torque": {
                "values": kinematics.torque,
            },
            "impulse_time": {
                "values": impulse_times,
            },
            "filter_applied": filter_type_str,
            "regression_window": regression_window,
        }
    )


@bp.route("/session/<int:session_id>/create-subsession", methods=["POST"])
def create_subsession(session_id: int):
    """Create a new session from a range of impulses."""
    repo = get_repo()
    session = repo.get_session(session_id)

    if session is None:
        abort(404)

    name = request.form.get("name", "").strip()
    start_impulse = request.form.get("start_impulse", type=int)
    end_impulse = request.form.get("end_impulse", type=int)

    # Validate name
    if not name or len(name) > 100:
        flash("Session name must be 1-100 characters.", "error")
        return redirect(url_for("main.session_detail", session_id=session_id))

    if not re.match(r'^[a-zA-Z0-9 _-]+$', name):
        flash("Session name can only contain letters, numbers, spaces, hyphens, and underscores.", "error")
        return redirect(url_for("main.session_detail", session_id=session_id))

    # Validate impulse range
    impulse_count = repo.get_impulse_count(session_id)
    if start_impulse is None or end_impulse is None:
        flash("Start and end impulse are required.", "error")
        return redirect(url_for("main.session_detail", session_id=session_id))

    if start_impulse < 1 or end_impulse > impulse_count or start_impulse > end_impulse:
        flash(f"Invalid impulse range. Must be between 1 and {impulse_count}.", "error")
        return redirect(url_for("main.session_detail", session_id=session_id))

    new_session_id = repo.create_subsession(session_id, name, start_impulse, end_impulse)
    if new_session_id is None:
        flash("Failed to create subsession.", "error")
        return redirect(url_for("main.session_detail", session_id=session_id))

    flash(f'New session "{name}" created with {end_impulse - start_impulse + 1} impulses.', "success")
    return redirect(url_for("main.session_detail", session_id=new_session_id))
