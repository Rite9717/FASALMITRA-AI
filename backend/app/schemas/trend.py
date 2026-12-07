"""Pydantic schemas for Day 5 market series trends and coverage summaries."""

from __future__ import annotations

import datetime as dt

from pydantic import BaseModel

from backend.app.schemas.common import FreshnessInfo, SourceMetadata


class ObservationWindowStats(BaseModel):
    """Summary over the last N comparable observations (labelled 'observations', not 'days')."""

    window_observations: int
    actual_observations: int
    window_label: str
    start_report_date: dt.date
    end_report_date: dt.date
    calendar_span_days: int
    is_irregular_cadence: bool
    median_rs_per_kg: float
    min_rs_per_kg: float
    max_rs_per_kg: float
    mean_rs_per_kg: float
    median_rs_qtl: float
    min_rs_qtl: float
    max_rs_qtl: float
    change_vs_window_median_rs_per_kg: float
    change_vs_window_median_pct: float | None
    trend_direction: str


class MarketTrendSummary(BaseModel):
    """Comparable market x variety x grade series trend summary."""

    canonical_market_id: str
    display_name: str
    source_market_ids: list[str]
    is_pilot_candidate: bool
    commodity: str
    variety: str
    grade: str
    price_unit: str
    display_unit: str
    latest_report_date: dt.date
    latest_modal_price_rs_qtl: float
    latest_modal_price_rs_per_kg: float
    latest_min_price_rs_per_kg: float
    latest_max_price_rs_per_kg: float
    total_observations: int
    adjacent_day_share_pct: float
    freshness: FreshnessInfo
    source: SourceMetadata
    windows: list[ObservationWindowStats]
    notes: list[str]


class TrendsResponse(BaseModel):
    """Response payload for GET /api/v1/trends."""

    commodity: str
    district: str
    variety: str
    grade: str | None = None
    include_aliases: bool
    as_of_date: dt.date
    stale_after_days: int
    count: int
    warnings: list[str]
    trends: list[MarketTrendSummary]
