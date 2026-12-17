"""Analytics business logic service."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from app.repositories.availability_repository import AvailabilityRepository
from app.services.anomaly_service import AnomalyService

BOGOTA_TZ = ZoneInfo("America/Bogota")

GRANULARITY_SECONDS = {
    "raw": 0,
    "1m": 60,
    "5m": 300,
    "15m": 900,
    "1h": 3600,
    "1d": 86400,
}

WEEKDAY_NAMES_ES = {
    1: "Lunes",
    2: "Martes",
    3: "Miércoles",
    4: "Jueves",
    5: "Viernes",
    6: "Sábado",
    7: "Domingo",
}


def to_bogota_iso(dt: datetime | None) -> str | None:
    """Format a timezone-aware datetime in America/Bogota ISO format."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=BOGOTA_TZ)
    return dt.astimezone(BOGOTA_TZ).isoformat()


def parse_filter_datetime(raw: str | None, is_end: bool = False) -> datetime | None:
    """Parse an ISO date or datetime string into an America/Bogota aware datetime."""
    if not raw or not raw.strip():
        return None
    val = raw.strip()
    if len(val) == 10:  # YYYY-MM-DD
        dt = datetime.strptime(val, "%Y-%m-%d").replace(tzinfo=BOGOTA_TZ)
        if is_end:
            dt = dt + timedelta(hours=23, minutes=59, seconds=59, microseconds=999999)
        return dt
    dt = datetime.fromisoformat(val)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=BOGOTA_TZ)
    return dt.astimezone(BOGOTA_TZ)


def safe_pct_change(initial: float | None, current: float | None) -> float | None:
    """Calculate percentage change safely, returning None when denominator is zero."""
    if initial is None or current is None or initial == 0:
        return None
    return round(((current - initial) / abs(initial)) * 100.0, 2)


class AnalyticsService:
    """Coordinates analytics queries and KPI calculations."""

    def __init__(
        self,
        repository: AvailabilityRepository | None = None,
        anomaly_service: AnomalyService | None = None,
    ) -> None:
        self.repo = repository or AvailabilityRepository()
        self.anomaly_service = anomaly_service or AnomalyService()

    def get_health_and_metadata(self) -> dict[str, Any]:
        meta = self.repo.check_health()
        return {
            "status": "ok",
            "connected": meta["connected"],
            "timezone": "America/Bogota",
            "total_rows": meta["total_rows"],
            "min_observed_at": to_bogota_iso(meta["min_observed_at"]),
            "max_observed_at": to_bogota_iso(meta["max_observed_at"]),
            "last_imported_at": to_bogota_iso(meta["last_imported_at"]),
            "metrics": meta["metrics"],
        }

    def get_summary(
        self,
        metric_name: str | None,
        start_dt: datetime | None,
        end_dt: datetime | None,
    ) -> dict[str, Any]:
        raw = self.repo.get_summary_stats(metric_name, start_dt, end_dt)
        stats = raw["stats"]
        first = raw["first"]
        latest = raw["latest"]

        count = int(stats["count"] or 0)
        if count == 0 or first is None or latest is None:
            return {
                "count": 0,
                "latest_value": None,
                "latest_at": None,
                "first_value": None,
                "first_at": None,
                "avg": None,
                "median": None,
                "min": None,
                "max": None,
                "stddev": None,
                "p25": None,
                "p75": None,
                "p90": None,
                "absolute_change": None,
                "pct_change": None,
                "latest_source_file": None,
            }

        first_val = float(first["value"])
        latest_val = float(latest["value"])
        abs_change = round(latest_val - first_val, 2)
        pct_change = safe_pct_change(first_val, latest_val)

        return {
            "count": count,
            "latest_value": round(latest_val, 2),
            "latest_at": to_bogota_iso(latest["observed_at"]),
            "latest_source_file": latest["source_file"],
            "first_value": round(first_val, 2),
            "first_at": to_bogota_iso(first["observed_at"]),
            "avg": round(float(stats["avg_val"]), 2) if stats["avg_val"] is not None else None,
            "median": round(float(stats["median_val"]), 2) if stats["median_val"] is not None else None,
            "min": round(float(stats["min_val"]), 2) if stats["min_val"] is not None else None,
            "max": round(float(stats["max_val"]), 2) if stats["max_val"] is not None else None,
            "stddev": round(float(stats["stddev_val"]), 2) if stats["stddev_val"] is not None else 0.0,
            "p25": round(float(stats["p25"]), 2) if stats["p25"] is not None else None,
            "p75": round(float(stats["p75"]), 2) if stats["p75"] is not None else None,
            "p90": round(float(stats["p90"]), 2) if stats["p90"] is not None else None,
            "absolute_change": abs_change,
            "pct_change": pct_change,
        }

    def get_timeseries(
        self,
        metric_name: str | None,
        start_dt: datetime | None,
        end_dt: datetime | None,
        granularity: str = "15m",
        limit: int = 5000,
    ) -> dict[str, Any]:
        bucket_seconds = GRANULARITY_SECONDS.get(granularity, 900)
        rows = self.repo.get_timeseries(
            metric_name=metric_name,
            start_dt=start_dt,
            end_dt=end_dt,
            bucket_seconds=bucket_seconds,
            limit=limit,
        )
        points = [
            {
                "timestamp": to_bogota_iso(r["ts"]),
                "avg_val": round(float(r["avg_val"]), 2),
                "min_val": round(float(r["min_val"]), 2),
                "max_val": round(float(r["max_val"]), 2),
                "sample_count": int(r["sample_count"]),
            }
            for r in rows
        ]
        return {
            "granularity": granularity if granularity in GRANULARITY_SECONDS else "15m",
            "count": len(points),
            "points": points,
        }

    def get_hourly_patterns(
        self,
        metric_name: str | None,
        start_dt: datetime | None,
        end_dt: datetime | None,
    ) -> dict[str, Any]:
        hourly = self.repo.get_hourly_patterns(metric_name, start_dt, end_dt)
        heatmap = self.repo.get_heatmap(metric_name, start_dt, end_dt)

        return {
            "timezone": "America/Bogota",
            "hourly": [
                {
                    "hour": int(r["hour"]),
                    "label": f"{int(r['hour']):02d}:00",
                    "avg_val": round(float(r["avg_val"]), 2),
                    "min_val": round(float(r["min_val"]), 2),
                    "max_val": round(float(r["max_val"]), 2),
                    "stddev_val": round(float(r["stddev_val"]), 2) if r["stddev_val"] is not None else 0.0,
                    "sample_count": int(r["sample_count"]),
                }
                for r in hourly
            ],
            "heatmap": [
                {
                    "day": r["day"].isoformat(),
                    "hour": int(r["hour"]),
                    "avg_val": round(float(r["avg_val"]), 2),
                    "sample_count": int(r["sample_count"]),
                }
                for r in heatmap
            ],
        }

    def get_daily_patterns(
        self,
        metric_name: str | None,
        start_dt: datetime | None,
        end_dt: datetime | None,
    ) -> dict[str, Any]:
        daily = self.repo.get_daily_patterns(metric_name, start_dt, end_dt)
        weekdays = self.repo.get_weekday_patterns(metric_name, start_dt, end_dt)

        return {
            "daily": [
                {
                    "day": r["day"].isoformat(),
                    "weekday": WEEKDAY_NAMES_ES.get(int(r["isodow"]), ""),
                    "avg_val": round(float(r["avg_val"]), 2),
                    "min_val": round(float(r["min_val"]), 2),
                    "max_val": round(float(r["max_val"]), 2),
                    "stddev_val": round(float(r["stddev_val"]), 2) if r["stddev_val"] is not None else 0.0,
                    "sample_count": int(r["sample_count"]),
                }
                for r in daily
            ],
            "weekdays": [
                {
                    "isodow": int(r["isodow"]),
                    "weekday": WEEKDAY_NAMES_ES.get(int(r["isodow"]), ""),
                    "avg_val": round(float(r["avg_val"]), 2),
                    "min_val": round(float(r["min_val"]), 2),
                    "max_val": round(float(r["max_val"]), 2),
                    "sample_count": int(r["sample_count"]),
                }
                for r in weekdays
            ],
        }

    def get_distribution(
        self,
        metric_name: str | None,
        start_dt: datetime | None,
        end_dt: datetime | None,
        bins: int = 20,
    ) -> dict[str, Any]:
        return self.repo.get_histogram(metric_name, start_dt, end_dt, bins=bins)

    def get_anomalies(
        self,
        metric_name: str | None,
        start_dt: datetime | None,
        end_dt: datetime | None,
        granularity: str = "15m",
        z_threshold: float = 2.5,
    ) -> dict[str, Any]:
        ts_data = self.get_timeseries(
            metric_name=metric_name,
            start_dt=start_dt,
            end_dt=end_dt,
            granularity=granularity,
            limit=5000,
        )
        result = self.anomaly_service.detect(ts_data["points"], z_threshold=z_threshold)
        result["granularity"] = ts_data["granularity"]
        return result

    def get_records(
        self,
        metric_name: str | None,
        start_dt: datetime | None,
        end_dt: datetime | None,
        search: str | None = None,
        sort_by: str = "observed_at",
        sort_dir: str = "desc",
        page: int = 1,
        page_size: int = 25,
    ) -> dict[str, Any]:
        data = self.repo.get_records(
            metric_name=metric_name,
            start_dt=start_dt,
            end_dt=end_dt,
            search=search,
            sort_by=sort_by,
            sort_dir=sort_dir,
            page=page,
            page_size=page_size,
        )
        items = [
            {
                "id": int(r["id"]),
                "plot_name": r["plot_name"],
                "metric_name": r["metric_name"],
                "observed_at": to_bogota_iso(r["observed_at"]),
                "value": float(r["value"]),
                "source_file": r["source_file"],
                "imported_at": to_bogota_iso(r["imported_at"]),
            }
            for r in data["items"]
        ]
        total_pages = max((data["total"] + page_size - 1) // page_size, 1)
        return {
            "total": data["total"],
            "page": data["page"],
            "page_size": data["page_size"],
            "total_pages": total_pages,
            "items": items,
        }
