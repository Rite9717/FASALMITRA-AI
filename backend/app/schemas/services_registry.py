"""Pydantic schemas for Day 13 verified service registry and consent-gated quote requests."""

from __future__ import annotations

import datetime as dt
from typing import Literal

from pydantic import BaseModel, Field

ServiceType = Literal["transport", "storage", "fpo"]


class ServiceOption(BaseModel):
    """A single transport, storage, or FPO contact entry with provenance and verification date."""

    contact_id: str
    name: str
    service_type: ServiceType
    area: str
    crop_served: str
    phone: str
    rate_terms: str
    availability_status: str
    verification_status: str
    source: str
    verified_by: str
    last_verified_at: str
    is_demo_placeholder: bool = True


class ServiceOptionsResponse(BaseModel):
    """Response payload for GET /api/v1/service-options."""

    count: int
    options: list[ServiceOption]
    disclaimer: str = (
        "Contacts marked synthetic_demo_only / demo_placeholder are prototype placeholders; "
        "confirm live availability and rates before dispatching."
    )


class QuoteRequestInput(BaseModel):
    """Consent-gated enquiry request for POST /api/v1/quote-requests."""

    request_id: str | None = None
    contact_id: str = Field(..., min_length=1)
    market_id: str = "KOLAR_APMC"
    commodity: str = "Tomato"
    variety: str | None = "Tomato"
    grade: str | None = "Local"
    quantity_kg: float = Field(..., gt=0)
    preferred_date: dt.date | None = None
    farmer_consent: bool = False
    share_farmer_phone: bool = False
    farmer_phone: str | None = None
    notes: str | None = None


class QuoteRequestAuditResponse(BaseModel):
    """Auditable simulated enquiry confirmation (never auto-books or executes payment)."""

    enquiry_id: str
    status: Literal["demo_request_not_sent"] = "demo_request_not_sent"
    status_label: str = "Demo request — not sent"
    audit_timestamp: str
    consent_recorded: bool
    contact: ServiceOption
    shared_details: dict[str, object]
    disclaimer: str = (
        "Demo request logged locally with explicit farmer consent; no live booking, contract, or payment was sent."
    )
