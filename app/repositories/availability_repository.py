"""Data access repository for availability_data in PostgreSQL."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import text

from app.extensions import db

BOGOTA_TZ = ZoneInfo("America/Bogota")

ALLOWED_SORT_COLUMNS = {
    "id": "id",
    "observed_at": "observed_at",
    "metric_name": "metric_name",
    "plot_name": "plot_name",
    "value": "value",
    "source_file": "source_file",
}


class AvailabilityRepository:
    """Centralized parameterized PostgreSQL queries for availability_data."""

    @staticmethod
    def _build_filters(
        metric_name: str | None,
        start_dt: datetime | None,
        end_dt: datetime | None,
        search: str | None = None,
    ) -> tuple[str, dict[str, Any]]:
        clauses: list[str] = ["1=1"]
        params: dict[str, Any] = {}

        if metric_name:
            clauses.append("metric_name = :metric_name")
            params["metric_name"] = metric_name
        if start_dt is not None:
            clauses.append("observed_at >= :start_dt")
            params["start_dt"] = start_dt
        if end_dt is not None:
            clauses.append("observed_at <= :end_dt")
            params["end_dt"] = end_dt
        if search:
            clauses.append(
                "(source_file ILIKE :search OR metric_name ILIKE :search OR plot_name ILIKE :search)"
            )
            params["search"] = f"%{search.strip()}%"

        return " AND ".join(clauses), params

    def check_health(self) -> dict[str, Any]:
        """Verify DB connection and return global dataset metadata."""
        row = db.session.execute(
            text(
                """
                SELECT
                    COUNT(*) AS total_rows,
                    MIN(observed_at) AS min_observed_at,
                    MAX(observed_at) AS max_observed_at,
                    MAX(imported_at) AS last_imported_at
                FROM availability_data
                """
            )
        ).mappings().one()

        metrics = db.session.execute(
            text(
                """
                SELECT DISTINCT metric_name
                FROM availability_data
                ORDER BY metric_name
                """
            )
        ).scalars().all()

        return {
            "connected": True,
            "total_rows": int(row["total_rows"] or 0),
            "min_observed_at": row["min_observed_at"],
            "max_observed_at": row["max_observed_at"],
            "last_imported_at": row["last_imported_at"],
            "metrics": list(metrics),
        }

    def get_summary_stats(
        self,
        metric_name: str | None,
        start_dt: datetime | None,
        end_dt: datetime | None,
    ) -> dict[str, Any]:
        """Compute KPI summary statistics in SQL for the filtered range."""
        where_sql, params = self._build_filters(metric_name, start_dt, end_dt)

        stats_row = db.session.execute(
            text(
                f"""
                SELECT
                    COUNT(*) AS count,
                    AVG(value) AS avg_val,
                    STDDEV_SAMP(value) AS stddev_val,
                    MIN(value) AS min_val,
                    MAX(value) AS max_val,
                    PERCENTILE_CONT(0.25) WITHIN GROUP (ORDER BY value) AS p25,
                    PERCENTILE_CONT(0.50) WITHIN GROUP (ORDER BY value) AS median_val,
                    PERCENTILE_CONT(0.75) WITHIN GROUP (ORDER BY value) AS p75,
                    PERCENTILE_CONT(0.90) WITHIN GROUP (ORDER BY value) AS p90
                FROM availability_data
                WHERE {where_sql}
                """
            ),
            params,
        ).mappings().one()

        first_row = db.session.execute(
            text(
                f"""
                SELECT value, observed_at
                FROM availability_data
                WHERE {where_sql}
                ORDER BY observed_at ASC
                LIMIT 1
                """
            ),
            params,
        ).mappings().first()

        latest_row = db.session.execute(
            text(
                f"""
                SELECT value, observed_at, source_file
                FROM availability_data
                WHERE {where_sql}
                ORDER BY observed_at DESC
                LIMIT 1
                """
            ),
            params,
        ).mappings().first()

        return {
            "stats": dict(stats_row),
            "first": dict(first_row) if first_row else None,
            "latest": dict(latest_row) if latest_row else None,
        }

    def get_timeseries(
        self,
        metric_name: str | None,
        start_dt: datetime | None,
        end_dt: datetime | None,
        bucket_seconds: int,
        limit: int = 10000,
    ) -> list[dict[str, Any]]:
        """Fetch raw or bucketed time series observations."""
        where_sql, params = self._build_filters(metric_name, start_dt, end_dt)
        params["limit"] = limit

        if bucket_seconds <= 0:
            rows = db.session.execute(
                text(
                    f"""
                    SELECT
                        observed_at AS ts,
                        value AS avg_val,
                        value AS min_val,
                        value AS max_val,
                        1 AS sample_count
                    FROM availability_data
                    WHERE {where_sql}
                    ORDER BY observed_at ASC
                    LIMIT :limit
                    """
                ),
                params,
            ).mappings().all()
            return [dict(r) for r in rows]

        params["bucket_interval"] = f"{int(bucket_seconds)} seconds"
        rows = db.session.execute(
            text(
                f"""
                SELECT
                    date_bin(
                        CAST(:bucket_interval AS INTERVAL),
                        observed_at,
                        TIMESTAMPTZ '2026-01-01 00:00:00-05:00'
                    ) AS ts,
                    AVG(value) AS avg_val,
                    MIN(value) AS min_val,
                    MAX(value) AS max_val,
                    COUNT(*) AS sample_count
                FROM availability_data
                WHERE {where_sql}
                GROUP BY ts
                ORDER BY ts ASC
                LIMIT :limit
                """
            ),
            params,
        ).mappings().all()
        return [dict(r) for r in rows]

    def get_hourly_patterns(
        self,
        metric_name: str | None,
        start_dt: datetime | None,
        end_dt: datetime | None,
    ) -> list[dict[str, Any]]:
        """Aggregate metric behavior by hour of day in America/Bogota."""
        where_sql, params = self._build_filters(metric_name, start_dt, end_dt)
        rows = db.session.execute(
            text(
                f"""
                SELECT
                    EXTRACT(HOUR FROM observed_at AT TIME ZONE 'America/Bogota')::int AS hour,
                    AVG(value) AS avg_val,
                    MIN(value) AS min_val,
                    MAX(value) AS max_val,
                    STDDEV_SAMP(value) AS stddev_val,
                    COUNT(*) AS sample_count
                FROM availability_data
                WHERE {where_sql}
                GROUP BY hour
                ORDER BY hour ASC
                """
            ),
            params,
        ).mappings().all()
        return [dict(r) for r in rows]

    def get_heatmap(
        self,
        metric_name: str | None,
        start_dt: datetime | None,
        end_dt: datetime | None,
    ) -> list[dict[str, Any]]:
        """Aggregate metric by date and hour in America/Bogota for heatmap visualization."""
        where_sql, params = self._build_filters(metric_name, start_dt, end_dt)
        rows = db.session.execute(
            text(
                f"""
                SELECT
                    (observed_at AT TIME ZONE 'America/Bogota')::date AS day,
                    EXTRACT(HOUR FROM observed_at AT TIME ZONE 'America/Bogota')::int AS hour,
                    AVG(value) AS avg_val,
                    COUNT(*) AS sample_count
                FROM availability_data
                WHERE {where_sql}
                GROUP BY day, hour
                ORDER BY day ASC, hour ASC
                """
            ),
            params,
        ).mappings().all()
        return [dict(r) for r in rows]

    def get_daily_patterns(
        self,
        metric_name: str | None,
        start_dt: datetime | None,
        end_dt: datetime | None,
    ) -> list[dict[str, Any]]:
        """Aggregate metric by calendar date in America/Bogota."""
        where_sql, params = self._build_filters(metric_name, start_dt, end_dt)
        rows = db.session.execute(
            text(
                f"""
                SELECT
                    (observed_at AT TIME ZONE 'America/Bogota')::date AS day,
                    EXTRACT(ISODOW FROM observed_at AT TIME ZONE 'America/Bogota')::int AS isodow,
                    AVG(value) AS avg_val,
                    MIN(value) AS min_val,
                    MAX(value) AS max_val,
                    STDDEV_SAMP(value) AS stddev_val,
                    COUNT(*) AS sample_count
                FROM availability_data
                WHERE {where_sql}
                GROUP BY day, isodow
                ORDER BY day ASC
                """
            ),
            params,
        ).mappings().all()
        return [dict(r) for r in rows]

    def get_weekday_patterns(
        self,
        metric_name: str | None,
        start_dt: datetime | None,
        end_dt: datetime | None,
    ) -> list[dict[str, Any]]:
        """Aggregate metric by ISO day of week (1=Mon..7=Sun) in America/Bogota."""
        where_sql, params = self._build_filters(metric_name, start_dt, end_dt)
        rows = db.session.execute(
            text(
                f"""
                SELECT
                    EXTRACT(ISODOW FROM observed_at AT TIME ZONE 'America/Bogota')::int AS isodow,
                    AVG(value) AS avg_val,
                    MIN(value) AS min_val,
                    MAX(value) AS max_val,
                    COUNT(*) AS sample_count
                FROM availability_data
                WHERE {where_sql}
                GROUP BY isodow
                ORDER BY isodow ASC
                """
            ),
            params,
        ).mappings().all()
        return [dict(r) for r in rows]

    def get_histogram(
        self,
        metric_name: str | None,
        start_dt: datetime | None,
        end_dt: datetime | None,
        bins: int = 20,
    ) -> dict[str, Any]:
        """Compute histogram bucket counts in PostgreSQL."""
        where_sql, params = self._build_filters(metric_name, start_dt, end_dt)
        bounds = db.session.execute(
            text(
                f"""
                SELECT MIN(value) AS min_val, MAX(value) AS max_val, COUNT(*) AS total
                FROM availability_data
                WHERE {where_sql}
                """
            ),
            params,
        ).mappings().one()

        total = int(bounds["total"] or 0)
        if total == 0 or bounds["min_val"] is None or bounds["max_val"] is None:
            return {"bins": [], "min_val": None, "max_val": None, "total": 0}

        min_v = float(bounds["min_val"])
        max_v = float(bounds["max_val"])
        if min_v == max_v:
            return {
                "bins": [
                    {
                        "bucket": 1,
                        "range_start": min_v,
                        "range_end": max_v,
                        "count": total,
                    }
                ],
                "min_val": min_v,
                "max_val": max_v,
                "total": total,
            }

        params["min_v"] = min_v
        params["max_v"] = max_v
        params["bins"] = int(bins)
        # Add tiny epsilon to upper bound so max_val lands inside the last bin
        params["upper_v"] = max_v + max((max_v - min_v) * 1e-9, 1e-6)

        rows = db.session.execute(
            text(
                f"""
                SELECT
                    width_bucket(value::double precision, :min_v, :upper_v, :bins) AS bucket,
                    COUNT(*) AS count
                FROM availability_data
                WHERE {where_sql}
                GROUP BY bucket
                ORDER BY bucket ASC
                """
            ),
            params,
        ).mappings().all()

        counts_by_bucket = {int(r["bucket"]): int(r["count"]) for r in rows}
        step = (max_v - min_v) / bins
        result_bins = []
        for idx in range(1, bins + 1):
            start_edge = min_v + (idx - 1) * step
            end_edge = min_v + idx * step
            result_bins.append(
                {
                    "bucket": idx,
                    "range_start": round(start_edge, 2),
                    "range_end": round(end_edge, 2),
                    "count": counts_by_bucket.get(idx, 0),
                }
            )

        return {
            "bins": result_bins,
            "min_val": min_v,
            "max_val": max_v,
            "total": total,
        }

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
        """Return paginated raw records for the historical table."""
        where_sql, params = self._build_filters(metric_name, start_dt, end_dt, search=search)

        col_sql = ALLOWED_SORT_COLUMNS.get(sort_by, "observed_at")
        dir_sql = "ASC" if str(sort_dir).lower() == "asc" else "DESC"

        total = int(
            db.session.execute(
                text(f"SELECT COUNT(*) FROM availability_data WHERE {where_sql}"),
                params,
            ).scalar_one()
        )

        offset = max(page - 1, 0) * page_size
        params["limit"] = page_size
        params["offset"] = offset

        rows = db.session.execute(
            text(
                f"""
                SELECT
                    id,
                    plot_name,
                    metric_name,
                    observed_at,
                    value,
                    value_prefix,
                    value_suffix,
                    source_file,
                    imported_at
                FROM availability_data
                WHERE {where_sql}
                ORDER BY {col_sql} {dir_sql}, id {dir_sql}
                LIMIT :limit OFFSET :offset
                """
            ),
            params,
        ).mappings().all()

        return {
            "total": total,
            "page": page,
            "page_size": page_size,
            "items": [dict(r) for r in rows],
        }
