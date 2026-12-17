"""REST API blueprint for the dashboard."""

from __future__ import annotations

import csv
import io
from datetime import datetime
from typing import Tuple

from flask import Blueprint, Response, current_app, jsonify, request

from app.services.analytics_service import (
    GRANULARITY_SECONDS,
    AnalyticsService,
    parse_filter_datetime,
)

api_bp = Blueprint("api", __name__)
analytics_service = AnalyticsService()


def _parse_common_filters() -> Tuple[str | None, datetime | None, datetime | None]:
    metric_name = request.args.get("metric", "").strip() or None
    start_raw = request.args.get("start_date", "").strip() or None
    end_raw = request.args.get("end_date", "").strip() or None

    try:
        start_dt = parse_filter_datetime(start_raw, is_end=False)
        end_dt = parse_filter_datetime(end_raw, is_end=True)
    except ValueError as exc:
        raise ValueError(f"Invalid date filter format: {exc}") from exc

    if start_dt and end_dt and start_dt > end_dt:
        raise ValueError("start_date must be before or equal to end_date")

    return metric_name, start_dt, end_dt


@api_bp.get("/health")
def health():
    try:
        data = analytics_service.get_health_and_metadata()
        return jsonify(data), 200
    except Exception as exc:
        current_app.logger.exception("Database health check failed")
        return jsonify({"status": "error", "connected": False, "message": str(exc)}), 503


@api_bp.get("/summary")
def summary():
    try:
        metric_name, start_dt, end_dt = _parse_common_filters()
    except ValueError as exc:
        return jsonify({"error": "invalid_parameters", "message": str(exc)}), 400

    data = analytics_service.get_summary(metric_name, start_dt, end_dt)
    return jsonify(data), 200


@api_bp.get("/timeseries")
def timeseries():
    try:
        metric_name, start_dt, end_dt = _parse_common_filters()
    except ValueError as exc:
        return jsonify({"error": "invalid_parameters", "message": str(exc)}), 400

    granularity = request.args.get("granularity", "15m").strip()
    if granularity not in GRANULARITY_SECONDS:
        return (
            jsonify(
                {
                    "error": "invalid_parameters",
                    "message": f"granularity must be one of {list(GRANULARITY_SECONDS.keys())}",
                }
            ),
            400,
        )

    limit = min(
        request.args.get("limit", default=5000, type=int) or 5000,
        current_app.config.get("MAX_TIMESERIES_POINTS", 10000),
    )
    data = analytics_service.get_timeseries(
        metric_name=metric_name,
        start_dt=start_dt,
        end_dt=end_dt,
        granularity=granularity,
        limit=max(1, limit),
    )
    return jsonify(data), 200


@api_bp.get("/hourly-patterns")
def hourly_patterns():
    try:
        metric_name, start_dt, end_dt = _parse_common_filters()
    except ValueError as exc:
        return jsonify({"error": "invalid_parameters", "message": str(exc)}), 400

    data = analytics_service.get_hourly_patterns(metric_name, start_dt, end_dt)
    return jsonify(data), 200


@api_bp.get("/daily-patterns")
def daily_patterns():
    try:
        metric_name, start_dt, end_dt = _parse_common_filters()
    except ValueError as exc:
        return jsonify({"error": "invalid_parameters", "message": str(exc)}), 400

    data = analytics_service.get_daily_patterns(metric_name, start_dt, end_dt)
    return jsonify(data), 200


@api_bp.get("/distribution")
def distribution():
    try:
        metric_name, start_dt, end_dt = _parse_common_filters()
    except ValueError as exc:
        return jsonify({"error": "invalid_parameters", "message": str(exc)}), 400

    bins = request.args.get("bins", default=20, type=int) or 20
    bins = max(5, min(bins, 60))
    data = analytics_service.get_distribution(metric_name, start_dt, end_dt, bins=bins)
    return jsonify(data), 200


@api_bp.get("/anomalies")
def anomalies():
    try:
        metric_name, start_dt, end_dt = _parse_common_filters()
    except ValueError as exc:
        return jsonify({"error": "invalid_parameters", "message": str(exc)}), 400

    granularity = request.args.get("granularity", "15m").strip()
    if granularity not in GRANULARITY_SECONDS:
        granularity = "15m"

    z_threshold = request.args.get("z_threshold", default=2.5, type=float) or 2.5
    z_threshold = max(1.0, min(z_threshold, 6.0))

    data = analytics_service.get_anomalies(
        metric_name=metric_name,
        start_dt=start_dt,
        end_dt=end_dt,
        granularity=granularity,
        z_threshold=z_threshold,
    )
    return jsonify(data), 200


@api_bp.get("/records")
def records():
    try:
        metric_name, start_dt, end_dt = _parse_common_filters()
    except ValueError as exc:
        return jsonify({"error": "invalid_parameters", "message": str(exc)}), 400

    search = request.args.get("search", "").strip() or None
    sort_by = request.args.get("sort_by", "observed_at").strip()
    sort_dir = request.args.get("sort_dir", "desc").strip()
    page = max(1, request.args.get("page", default=1, type=int) or 1)
    max_page_size = current_app.config.get("MAX_RECORDS_PAGE_SIZE", 200)
    page_size = max(1, min(request.args.get("page_size", default=25, type=int) or 25, max_page_size))

    data = analytics_service.get_records(
        metric_name=metric_name,
        start_dt=start_dt,
        end_dt=end_dt,
        search=search,
        sort_by=sort_by,
        sort_dir=sort_dir,
        page=page,
        page_size=page_size,
    )
    return jsonify(data), 200


@api_bp.get("/records/export")
def export_records():
    try:
        metric_name, start_dt, end_dt = _parse_common_filters()
    except ValueError as exc:
        return jsonify({"error": "invalid_parameters", "message": str(exc)}), 400

    search = request.args.get("search", "").strip() or None
    data = analytics_service.get_records(
        metric_name=metric_name,
        start_dt=start_dt,
        end_dt=end_dt,
        search=search,
        sort_by="observed_at",
        sort_dir="desc",
        page=1,
        page_size=50000,
    )

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["id", "observed_at", "plot_name", "metric_name", "value", "source_file"])
    for item in data["items"]:
        writer.writerow(
            [
                item["id"],
                item["observed_at"],
                item["plot_name"],
                item["metric_name"],
                item["value"],
                item["source_file"],
            ]
        )

    return Response(
        output.getvalue(),
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=availability_records.csv"},
    )
