"""SQLAlchemy model for availability_data."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import BigInteger, DateTime, Index, Numeric, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.extensions import db


class AvailabilityData(db.Model):
    """Single business table storing unpivoted metric observations."""

    __tablename__ = "availability_data"
    __table_args__ = (
        UniqueConstraint(
            "plot_name",
            "metric_name",
            "observed_at",
            name="uq_availability_series_time",
        ),
        Index("idx_availability_metric_time", "metric_name", "observed_at"),
        Index("idx_availability_observed_at", "observed_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    plot_name: Mapped[str] = mapped_column(Text, nullable=False)
    metric_name: Mapped[str] = mapped_column(Text, nullable=False)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    value: Mapped[Decimal] = mapped_column(Numeric(20, 6), nullable=False)
    value_prefix: Mapped[str | None] = mapped_column(Text, nullable=True)
    value_suffix: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_file: Mapped[str] = mapped_column(Text, nullable=False)
    imported_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
