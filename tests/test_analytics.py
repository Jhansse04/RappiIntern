from datetime import datetime, timedelta, timezone

from app.services.analytics_service import (
    BOGOTA_TZ,
    parse_filter_datetime,
    safe_pct_change,
    to_bogota_iso,
)
from app.services.anomaly_service import AnomalyService


def test_safe_pct_change_protects_zero_denominator():
    assert safe_pct_change(0.0, 100.0) is None
    assert safe_pct_change(None, 100.0) is None
    assert safe_pct_change(100.0, 125.0) == 25.0
    assert safe_pct_change(200.0, 150.0) == -25.0


def test_parse_filter_datetime_bogota():
    start = parse_filter_datetime("2026-02-01", is_end=False)
    end = parse_filter_datetime("2026-02-01", is_end=True)
    assert start is not None and start.tzinfo == BOGOTA_TZ
    assert start.hour == 0 and start.minute == 0
    assert end is not None and end.hour == 23 and end.minute == 59


def test_to_bogota_iso_converts_utc():
    utc_dt = datetime(2026, 2, 1, 12, 0, 0, tzinfo=timezone.utc)
    iso = to_bogota_iso(utc_dt)
    assert iso == "2026-02-01T07:00:00-05:00"


def test_anomaly_service_detects_outlier():
    base = datetime(2026, 2, 1, 10, 0, tzinfo=BOGOTA_TZ)
    series = [
        {"timestamp": (base + timedelta(minutes=15 * i)).isoformat(), "avg_val": 1000.0}
        for i in range(19)
    ]
    series.append(
        {"timestamp": (base + timedelta(minutes=15 * 19)).isoformat(), "avg_val": 5000.0}
    )

    result = AnomalyService.detect(series, z_threshold=2.5)
    assert result["anomaly_count"] == 1
    assert result["anomalies"][0]["direction"] == "spike"
    assert result["anomalies"][0]["value"] == 5000.0
