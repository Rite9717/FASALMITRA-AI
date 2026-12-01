"""Pydantic schemas for /api/v1/prices responses."""

from __future__ import annotations

import datetime as dt

from pydantic import BaseModel

from backend.app.schemas.common import FreshnessInfo, SourceMetadata


class PriceObservation(BaseModel):
    """Single dated market price observation with explicit units and provenance."""

    market_id: str
    market_name: str
    state: str
    district: str
    commodity: str
    variety: str | None
    grade: str | None
    report_date: dt.date
    price_unit: str
    display_unit: str
    min_price_rs_qtl: float
    modal_price_rs_qtl: float
    max_price_rs_qtl: float
    min_price_rs_per_kg: float
    modal_price_rs_per_kg: float
    max_price_rs_per_kg: float
    arrivals_quantity: float | None = None
    arrivals_unit: str | None = None
    is_valid: bool
    quality_flags: list[str]
    freshness: FreshnessInfo
    source: SourceMetadata


class PricesResponse(BaseModel):
    """Response payload for GET /api/v1/prices."""

    market_id: str
    market_name: str
    commodity: str
    district: str
    variety_filter: str | None = None
    grade_filter: str | None = None
    from_date: dt.date | None = None
    to_date: dt.date | None = None
    as_of_date: dt.date
    price_unit: str
    display_unit: str
    count: int
    data_available: bool
    latest_report_date: dt.date | None = None
    freshness: FreshnessInfo | None = None
    available_varieties: list[str]
    varieties_present: list[str]
    grades_present: list[str]
    multiple_varieties: bool
    multiple_grades: bool
    warnings: list[str]
    observations: list[PriceObservation]
