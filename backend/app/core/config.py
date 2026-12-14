"""Application settings loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[3]
load_dotenv(PROJECT_ROOT / ".env")


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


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
    data_gov_api_key: str = os.getenv("DATA_GOV_API_KEY", "").strip()
    auto_price_sync_on_startup: bool = _env_bool("AUTO_PRICE_SYNC_ON_STARTUP", True)
    price_sync_lookback_days: int = int(os.getenv("PRICE_SYNC_LOOKBACK_DAYS", "2"))
    price_sync_max_days_back: int = int(os.getenv("PRICE_SYNC_MAX_DAYS_BACK", "45"))
    price_sync_cooldown_minutes: int = int(os.getenv("PRICE_SYNC_COOLDOWN_MINUTES", "60"))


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
        data_gov_api_key=os.getenv("DATA_GOV_API_KEY", "").strip(),
        auto_price_sync_on_startup=_env_bool("AUTO_PRICE_SYNC_ON_STARTUP", True),
        price_sync_lookback_days=int(os.getenv("PRICE_SYNC_LOOKBACK_DAYS", "2")),
        price_sync_max_days_back=int(os.getenv("PRICE_SYNC_MAX_DAYS_BACK", "45")),
        price_sync_cooldown_minutes=int(os.getenv("PRICE_SYNC_COOLDOWN_MINUTES", "60")),
    )
