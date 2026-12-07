"""Pydantic schemas for POST /api/v1/forecast (Section 5.7 & Day 8)."""

from __future__ import annotations

import datetime as dt
from typing import Literal

from pydantic import BaseModel, Field


class ForecastRequest(BaseModel):
    """Request body for POST /api/v1/forecast."""

    market_id: str = Field(..., min_length=1)
    commodity: str = "Tomato"
    district: str = "Kolar"
    variety: str | None = "Tomato"
    grade: str | None = None
    as_of_date: dt.date | None = None
    horizon: int = Field(default=1, ge=1, le=1)


class ForecastResponse(BaseModel):
    """Section 5.7 expected output schema plus explicit uncertainty & fallback metadata."""

    market_id: str
    display_name: str
    commodity: str
    variety: str | None = None
    grade: str | None = None
    forecast_for_date: dt.date | None = None
    issued_at: str
    target: str = "modal_price_rs_per_kg"
    price_unit: str = "Rs/kg"
    prediction_p50: float | None = None
    prediction_p10: float | None = None
    prediction_p90: float | None = None
    prediction_p50_rs_qtl: float | None = None
    model_name: str
    baseline_mae_rs_per_kg: float | None = None
    model_mae_rs_per_kg: float | None = None
    test_sample_count: int = 0
    global_test_sample_count: int = 0
    forecast_status: Literal["accepted", "experimental", "baseline_only", "unavailable"]
    last_source_report_date: dt.date | None = None
    status_reason: str
    interval_label: str = "Indicative range only — not a guaranteed future price."
    disclaimer: str = "Prices are wholesale market observations, not guaranteed farmer sale prices."
    warnings: list[str] = Field(default_factory=list)
