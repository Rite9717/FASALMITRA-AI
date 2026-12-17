"""Pydantic schemas for Day 10-11 end-to-end recommendation and voice webhook."""

from __future__ import annotations

import datetime as dt
from typing import Any, Literal

from pydantic import BaseModel, Field

from backend.app.schemas.forecast import ForecastResponse
from backend.app.schemas.optimise import NetRealisationBreakdown, RankedMarketOption
from backend.app.schemas.perishability import (
    HandlingCondition,
    MaturityStage,
    PerishabilityResponse,
)


class TransportQuoteInput(BaseModel):
    """Per-market transport quote provided by the farmer or partner."""

    market_id: str = Field(..., min_length=1)
    amount_rs: float | None = Field(default=None, ge=0)
    source: Literal[
        "farmer_quote",
        "partner_estimate",
        "synthetic_demo_only",
        "unknown",
        "no_vehicle",
    ] = "farmer_quote"


class RecommendationRequest(BaseModel):
    """Combined farmer intake case for POST /api/v1/recommendation (Section 7.2)."""

    request_id: str | None = None
    district: str = "Kolar"
    state: str = "Karnataka"
    commodity: str = "Tomato"
    variety: str | None = "Tomato"
    grade: str | None = "Local"
    quantity_kg: float = Field(..., gt=0)
    maturity_stage: MaturityStage = "unknown"
    handling_condition: HandlingCondition = "unknown"
    harvest_date: dt.date | None = None
    sell_by_date: dt.date | None = None
    cash_urgency: Literal["today", "tomorrow", "flexible"] = "tomorrow"
    cash_needed_by: dt.date | None = None
    storage_available: bool = False
    storage_temp_c: float | None = None
    storage_rh_pct: float | None = Field(default=None, ge=0.0, le=100.0)
    storage_temp_verified: bool = False
    target_market_id: str | None = None
    transport_quotes: list[TransportQuoteInput] = Field(default_factory=list)
    loading_unloading_rs: float | None = Field(default=None, ge=0)
    market_fee_rs: float | None = Field(default=None, ge=0)
    fixed_commission_rs: float | None = Field(default=None, ge=0)
    commission_rate: float | None = Field(default=None, ge=0.0, le=1.0)
    storage_cost_rs: float | None = Field(default=None, ge=0)
    other_known_costs_rs: float | None = Field(default=None, ge=0)
    unknown_costs: list[str] = Field(default_factory=list)
    weather_warning: str | None = None
    as_of_date: dt.date | None = None
    language: Literal["en", "kn", "hi"] = "en"
    use_lyzr_explanation: bool = False


class RecommendationResponse(BaseModel):
    """Structured decision output matching Section 8.4 and agent output contract."""

    request_id: str
    summary: str
    recommended_option: RankedMarketOption | None = None
    alternatives: list[RankedMarketOption] = Field(default_factory=list)
    forecasts: list[ForecastResponse] = Field(default_factory=list)
    perishability_sell_now: PerishabilityResponse
    perishability_wait_1_day: PerishabilityResponse
    ripening_tomorrow: dict[str, Any] | None = None
    ripening_day_after: dict[str, Any] | None = None
    evidence: dict[str, Any]
    calculation_breakdown: NetRealisationBreakdown | None = None
    risks: list[str] = Field(default_factory=list)
    unknowns: list[str] = Field(default_factory=list)
    farmer_next_action: str
    approval_required: bool = True
    agent_explanation_source: Literal["deterministic_template", "lyzr_manager_agent"] = (
        "deterministic_template"
    )


class VoiceWebhookResponse(BaseModel):
    """Response returned to LiveKit / voice agent webhooks with spoken reply + recommendation."""

    status: Literal["ok"] = "ok"
    parsed_request: RecommendationRequest
    voice_reply: str
    recommendation: RecommendationResponse


class AgentChatRequest(BaseModel):
    """Follow-up farmer question sent to the Lyzr Manager Agent with grounded context."""

    session_id: str = Field(..., min_length=1)
    message: str = Field(..., min_length=1)
    language: Literal["en", "kn", "hi"] = "en"
    recommendation_context: dict[str, Any] | None = None


class AgentChatResponse(BaseModel):
    """Grounded reply returned from the Lyzr Manager Agent."""

    session_id: str
    reply: str
    configured: bool
    source: Literal["lyzr_manager_agent", "fasalmitra_assistant", "fallback_unconfigured"]
