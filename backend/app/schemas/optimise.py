"""Pydantic schemas for Day 6 net-realisation calculation and POST /api/v1/optimise."""

from __future__ import annotations

import datetime as dt
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class CostInputs(BaseModel):
    """Explicit cost inputs for a market/action option. Missing fields remain unknown (None)."""

    transport_cost_rs: float | None = Field(default=None, ge=0)
    transport_cost_low_rs: float | None = Field(default=None, ge=0)
    transport_cost_high_rs: float | None = Field(default=None, ge=0)
    transport_source: Literal[
        "farmer_quote",
        "partner_estimate",
        "synthetic_demo_only",
        "unknown",
        "no_vehicle",
    ] = "unknown"

    loading_unloading_rs: float | None = Field(default=None, ge=0)
    market_fee_rs: float | None = Field(default=None, ge=0)
    fixed_commission_rs: float | None = Field(default=None, ge=0)
    commission_rate: float | None = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="Percentage commission as a decimal fraction (e.g. 0.05 = 5%).",
    )
    storage_cost_rs: float | None = Field(default=None, ge=0)
    other_known_costs_rs: float | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def validate_transport_range(self) -> "CostInputs":
        if (
            self.transport_cost_low_rs is not None
            and self.transport_cost_high_rs is not None
            and self.transport_cost_low_rs > self.transport_cost_high_rs
        ):
            raise ValueError("transport_cost_low_rs cannot exceed transport_cost_high_rs.")
        return self


class MarketOptionInput(BaseModel):
    """A single candidate market + action option to evaluate and rank."""

    option_id: str | None = None
    market_id: str = Field(..., min_length=1)
    action: Literal["sell_now", "wait_1_day"] = "sell_now"
    target_sale_date: dt.date | None = None
    expected_modal_price_rs_per_kg: float | None = Field(default=None, ge=0)
    expected_modal_price_rs_qtl: float | None = Field(default=None, ge=0)
    saleable_quantity_kg: float | None = Field(default=None, gt=0)
    quality_loss_pct_scenario: float | None = Field(
        default=None,
        ge=0.0,
        le=100.0,
        description="Optional user-supplied what-if loss scenario (%); never auto-invented.",
    )
    costs: CostInputs = Field(default_factory=CostInputs)


class OptimiseRequest(BaseModel):
    """Request body for POST /api/v1/optimise."""

    request_id: str | None = None
    district: str = "Kolar"
    commodity: str = "Tomato"
    variety: str | None = "Tomato"
    grade: str | None = "Local"
    quantity_kg: float = Field(..., gt=0)
    harvest_date: dt.date | None = None
    sell_by_date: dt.date | None = None
    cash_urgency: Literal["today", "tomorrow", "flexible"] = "tomorrow"
    storage_available: bool = False
    storage_temp_verified: bool = False
    options: list[MarketOptionInput] = Field(..., min_length=1)


class NetRealisationBreakdown(BaseModel):
    """Auditable net-realisation breakdown per option (Section 6.1)."""

    original_quantity_kg: float
    saleable_quantity_kg: float
    expected_price_rs_per_kg: float
    expected_price_rs_qtl: float
    gross_value_rs: float
    transport_cost_rs: float | None
    loading_unloading_rs: float | None
    market_fee_rs: float | None
    commission_rs: float | None
    storage_cost_rs: float | None
    other_known_costs_rs: float | None
    known_deductions_total_rs: float
    net_realisation_rs: float
    net_realisation_per_kg: float
    net_realisation_optimistic_rs: float | None = None
    net_realisation_conservative_rs: float | None = None
    net_per_kg_optimistic: float | None = None
    net_per_kg_conservative: float | None = None
    cost_completeness: Literal["complete", "incomplete"]
    is_incomplete_estimate: bool
    unknown_costs: list[str]


class RankedMarketOption(BaseModel):
    """Evaluated market option with rank, feasibility, price source, and breakdown."""

    rank: int
    option_id: str
    market_id: str
    display_name: str
    action: Literal["sell_now", "wait_1_day"]
    target_sale_date: dt.date | None
    price_source_type: str
    price_report_date: dt.date | None = None
    price_unit: str = "Rs/Quintal"
    display_unit: str = "Rs/kg"
    feasible: bool
    infeasible_reasons: list[str]
    warnings: list[str]
    assumptions: list[str]
    breakdown: NetRealisationBreakdown | None = None


class OptimiseResponse(BaseModel):
    """Response payload for POST /api/v1/optimise."""

    request_id: str | None = None
    commodity: str
    district: str
    quantity_kg: float
    best_feasible_option_id: str | None = None
    warnings: list[str]
    options: list[RankedMarketOption]
