"""POST /api/v1/optimise endpoint (Day 6 net-realisation calculation & ranking)."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from backend.app.core.config import Settings, get_settings
from backend.app.repositories.market_repository import get_market_prices_df
from backend.app.schemas.optimise import OptimiseRequest, OptimiseResponse
from backend.app.services.optimiser import optimise_market_options

router = APIRouter(tags=["optimise"])


@router.post("/optimise", response_model=OptimiseResponse)
def post_optimise(
    payload: OptimiseRequest,
    settings: Settings = Depends(get_settings),
) -> OptimiseResponse:
    """Compute itemised net realisation and rank feasible market options."""
    df = get_market_prices_df(settings.market_prices_path)
    return optimise_market_options(payload, df, settings)
