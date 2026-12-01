"""Pydantic schemas for /api/v1/markets responses."""

from __future__ import annotations

import datetime as dt

from pydantic import BaseModel

from backend.app.schemas.common import FreshnessInfo, SourceMetadata


class MarketDataQuality(BaseModel):
    """Per-market data-quality and comparability flags."""

    valid_records: int
    flagged_records: int
    quality_flags: list[str]
    has_multiple_varieties_on_latest_date: bool
    has_multiple_grades_on_latest_date: bool
    notes: list[str]


class MarketSummary(BaseModel):
    """Summary of a supported market and its latest observed tomato quote."""

    market_id: str
    display_name: str
    state: str
    district: str
    commodity: str
    latest_report_date: dt.date
    latest_variety: str | None
    latest_grade: str | None
    available_varieties: list[str]
    available_grades: list[str]
    multiple_varieties: bool
    record_count: int
    distinct_dates: int
    price_unit: str
    display_unit: str
    latest_min_price_rs_qtl: float
    latest_modal_price_rs_qtl: float
    latest_max_price_rs_qtl: float
    latest_min_price_rs_per_kg: float
    latest_modal_price_rs_per_kg: float
    latest_max_price_rs_per_kg: float
    freshness: FreshnessInfo
    source: SourceMetadata
    data_quality: MarketDataQuality


class MarketsResponse(BaseModel):
    """Response payload for GET /api/v1/markets."""

    commodity: str
    district: str
    variety_filter: str | None = None
    report_date_filter: dt.date | None = None
    as_of_date: dt.date
    count: int
    available_varieties: list[str]
    warnings: list[str]
    markets: list[MarketSummary]
