"""Application configuration."""

from __future__ import annotations

import os
from dotenv import load_dotenv

load_dotenv()


def normalize_database_url(raw_url: str) -> str:
    """Ensure SQLAlchemy uses the psycopg (v3) driver."""
    url = raw_url.strip()
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://") :]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://") :]
    return url


class Config:
    """Base configuration."""

    SECRET_KEY: str = os.environ.get("FLASK_SECRET_KEY", "dev-secret-key-change-in-production")
    SQLALCHEMY_DATABASE_URI: str = normalize_database_url(
        os.environ.get("DATABASE_URL", "")
    )
    SQLALCHEMY_TRACK_MODIFICATIONS: bool = False
    SQLALCHEMY_ENGINE_OPTIONS: dict = {
        "pool_pre_ping": True,
        "pool_size": 5,
        "max_overflow": 5,
        "pool_recycle": 300,
    }
    APP_TIMEZONE: str = "America/Bogota"
    DEFAULT_METRIC: str = "synthetic_monitoring_visible_stores"
    MAX_TIMESERIES_POINTS: int = 10000
    MAX_RECORDS_PAGE_SIZE: int = 200
    LLM_PROVIDER: str = os.environ.get("LLM_PROVIDER", "gemini")
    LLM_API_KEY: str = os.environ.get("LLM_API_KEY", "")
    LLM_MODEL: str = os.environ.get("LLM_MODEL") or "gemini-3.5-flash-lite"
    CHATBOT_MAX_INPUT_CHARS: int = 1000
