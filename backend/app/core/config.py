"""Application settings loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[3]
load_dotenv(PROJECT_ROOT / ".env")


@dataclass(frozen=True)
class Settings:
    """Runtime settings for the FasalMitra AI backend."""

    app_name: str = "FasalMitra AI API"
    app_version: str = "0.1.0"
    app_env: str = os.getenv("APP_ENV", "development")
    app_timezone: str = os.getenv("APP_TIMEZONE", "Asia/Kolkata")
    market_prices_path: Path = Path(
        os.getenv(
            "MARKET_PRICES_PATH",
            str(PROJECT_ROOT / "data" / "processed" / "market_prices.parquet"),
        )
    )
    default_commodity: str = os.getenv("DEFAULT_COMMODITY", "Tomato")
    default_district: str = os.getenv("DEFAULT_DISTRICT", "Kolar")
    freshness_recent_max_days: int = int(os.getenv("FRESHNESS_RECENT_MAX_DAYS", "2"))
    freshness_stale_after_days: int = int(os.getenv("FRESHNESS_STALE_AFTER_DAYS", "7"))


def get_settings() -> Settings:
    """Return current settings resolved from environment variables."""
    raw_path = os.getenv("MARKET_PRICES_PATH")
    resolved_path = (
        Path(raw_path)
        if raw_path
        else PROJECT_ROOT / "data" / "processed" / "market_prices.parquet"
    )
    if not resolved_path.is_absolute():
        resolved_path = PROJECT_ROOT / resolved_path

    return Settings(
        app_env=os.getenv("APP_ENV", "development"),
        app_timezone=os.getenv("APP_TIMEZONE", "Asia/Kolkata"),
        market_prices_path=resolved_path,
        default_commodity=os.getenv("DEFAULT_COMMODITY", "Tomato"),
        default_district=os.getenv("DEFAULT_DISTRICT", "Kolar"),
        freshness_recent_max_days=int(os.getenv("FRESHNESS_RECENT_MAX_DAYS", "2")),
        freshness_stale_after_days=int(os.getenv("FRESHNESS_STALE_AFTER_DAYS", "7")),
    )
