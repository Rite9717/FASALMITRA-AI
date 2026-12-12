"""Pydantic schemas for ML tomato ripening & wait-vs-sell-today risk prediction."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from backend.app.schemas.perishability import HandlingCondition, MaturityStage, RiskBand

Verdict = Literal["OK_TO_WAIT", "WAIT_WITH_CAUTION", "SELL_TODAY"]


class RipeningRiskRequest(BaseModel):
    market_id: str = "KOLAR_APMC"
    maturity_stage: MaturityStage = "unknown"
    wait_days: int = Field(default=1, ge=0, le=3)
    storage_available: bool = False
    storage_temp_c: float | None = Field(default=None, ge=-5.0, le=45.0)
    storage_temp_verified: bool = False
    handling_condition: HandlingCondition = "normal"
    language: Literal["en", "kn", "hi"] = "en"


class RipeningRiskResponse(BaseModel):
    verdict: Verdict
    risk_band: RiskBand
    safe_to_wait_probability: float
    high_risk_probability: float
    model_version: str
    weather_source: Literal["open_meteo_live", "historical_kolar_median_fallback"]
    forecast_date: str
    weather_snapshot: dict[str, float | str]
    follow_up_questions: list[str]
    reasons: list[str]
    spoken_summary: str
    calibration_note: str
