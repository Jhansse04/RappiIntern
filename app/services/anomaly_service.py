"""Statistical anomaly detection service."""

from __future__ import annotations

import math
from typing import Any


class AnomalyService:
    """Detects statistically anomalous points using Z-score and IQR rules."""

    @staticmethod
    def detect(
        series: list[dict[str, Any]],
        z_threshold: float = 2.5,
    ) -> dict[str, Any]:
        """Identify anomalous observations from a bucketed or raw time series."""
        if not series:
            return {
                "method": "z_score_and_iqr",
                "z_threshold": z_threshold,
                "mean": None,
                "stddev": None,
                "lower_bound": None,
                "upper_bound": None,
                "total_points": 0,
                "anomaly_count": 0,
                "anomaly_rate_pct": 0.0,
                "anomalies": [],
            }

        values = [float(p["avg_val"]) for p in series]
        n = len(values)
        mean_val = sum(values) / n
        variance = sum((v - mean_val) ** 2 for v in values) / max(n - 1, 1)
        stddev_val = math.sqrt(variance)

        sorted_vals = sorted(values)
        q1 = sorted_vals[int(0.25 * (n - 1))]
        q3 = sorted_vals[int(0.75 * (n - 1))]
        iqr = q3 - q1

        if stddev_val > 0:
            z_lower = mean_val - z_threshold * stddev_val
            z_upper = mean_val + z_threshold * stddev_val
        else:
            z_lower = mean_val
            z_upper = mean_val

        iqr_lower = q1 - 1.5 * iqr
        iqr_upper = q3 + 1.5 * iqr

        anomalies: list[dict[str, Any]] = []
        for point, val in zip(series, values):
            z_score = ((val - mean_val) / stddev_val) if stddev_val > 0 else 0.0
            is_z_anomaly = abs(z_score) >= z_threshold if stddev_val > 0 else False
            is_iqr_anomaly = (val < iqr_lower or val > iqr_upper) if iqr > 0 else False

            if is_z_anomaly or is_iqr_anomaly:
                direction = "spike" if val >= mean_val else "drop"
                anomalies.append(
                    {
                        "timestamp": point["timestamp"],
                        "value": round(val, 2),
                        "z_score": round(z_score, 2),
                        "direction": direction,
                        "reason": (
                            f"Desviación estadística (Z={z_score:+.2f})"
                            if is_z_anomaly
                            else "Fuera de rango intercuartílico (IQR)"
                        ),
                    }
                )

        return {
            "method": "z_score_and_iqr",
            "z_threshold": z_threshold,
            "mean": round(mean_val, 2),
            "stddev": round(stddev_val, 2),
            "lower_bound": round(max(0.0, min(z_lower, iqr_lower)), 2),
            "upper_bound": round(max(z_upper, iqr_upper), 2),
            "total_points": n,
            "anomaly_count": len(anomalies),
            "anomaly_rate_pct": round((len(anomalies) / n) * 100.0, 2) if n > 0 else 0.0,
            "anomalies": anomalies,
        }
