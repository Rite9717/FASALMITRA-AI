"""POST /api/v1/forecast endpoint (Day 8 D+1 forecast with baseline gate)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from backend.app.core.config import Settings, get_settings
from backend.app.repositories.market_repository import get_market_prices_df
from backend.app.schemas.forecast import ForecastRequest, ForecastResponse
from backend.app.services.forecast_service import predict_next_day_price
from backend.app.services.market_service import MarketNotFoundError

router = APIRouter(tags=["forecast"])


@router.post("/forecast", response_model=ForecastResponse)
def post_forecast(
    payload: ForecastRequest,
    settings: Settings = Depends(get_settings),
) -> ForecastResponse:
    """Return a gated D+1 modal price estimate (ML accepted / experimental / baseline_only / unavailable)."""
    df = get_market_prices_df(settings.market_prices_path)
    try:
        return predict_next_day_price(payload, df, settings)
    except MarketNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail={
                "error": "market_not_found",
                "message": str(exc),
                "market_id": exc.market_id,
                "available_markets": exc.available_markets,
            },
        ) from exc
