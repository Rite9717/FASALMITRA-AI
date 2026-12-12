"""POST /api/v1/perishability endpoint (Day 9 NHB rule-based risk flags)."""

from __future__ import annotations

from fastapi import APIRouter

from backend.app.schemas.perishability import PerishabilityRequest, PerishabilityResponse
from backend.app.services.perishability import assess_perishability

router = APIRouter(tags=["perishability"])


@router.post("/perishability", response_model=PerishabilityResponse)
def post_perishability(payload: PerishabilityRequest) -> PerishabilityResponse:
    """Assess qualitative perishability risk using NHB tomato guidance."""
    return assess_perishability(payload)
