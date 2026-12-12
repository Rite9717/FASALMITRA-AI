"""Pydantic schemas for Day 9 rule-based tomato perishability assessment."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

MaturityStage = Literal["mature_green", "turning", "firm_ripe", "overripe", "unknown"]
HandlingCondition = Literal["normal", "bruised", "wet", "unknown"]
RiskBand = Literal["low", "medium", "high", "unknown"]


class PerishabilityRequest(BaseModel):
    """Input payload for POST /api/v1/perishability."""

    commodity: str = "Tomato"
    maturity_stage: MaturityStage = "unknown"
    wait_days: int = Field(default=0, ge=0, le=14)
    storage_available: bool = False
    storage_temp_c: float | None = None
    storage_rh_pct: float | None = Field(default=None, ge=0.0, le=100.0)
    storage_temp_verified: bool = False
    variety: str | None = None
    handling_condition: HandlingCondition = "unknown"
    weather_warning: str | None = None


class NhbReferenceGuidance(BaseModel):
    """NHB post-harvest reference guidance metadata for a tomato maturity stage."""

    maturity_stage: MaturityStage
    recommended_temp_c: str
    recommended_rh_pct: str
    handling_notes: str
    source_title: str = "National Horticulture Board — Postharvest Handling of Fruits and Vegetables"
    source_url: str = "https://nhb.gov.in/documents/storage-manual.pdf"
    source_accessed_date: str = "2026-11-27"
    caveat: str = (
        "General technical reference only; does not guarantee shelf life for any specific local variety or facility."
    )


class PerishabilityResponse(BaseModel):
    """Qualitative risk assessment returned by POST /api/v1/perishability."""

    commodity: str
    maturity_stage: MaturityStage
    wait_days: int
    risk_band: RiskBand
    reasons: list[str]
    unknowns: list[str]
    required_checks: list[str]
    operational_warnings: list[str]
    reference_guidance: NhbReferenceGuidance
    disclaimer: str = (
        "Qualitative waiting and handling risk only; spoilage percentage is never fabricated."
    )
