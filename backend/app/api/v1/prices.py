"""GET /api/v1/prices endpoint."""

from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Depends, HTTPException, Query

from backend.app.core.config import Settings, get_settings
from backend.app.repositories.market_repository import get_market_prices_df
from backend.app.schemas.price import PricesResponse
from backend.app.services.market_service import MarketNotFoundError, get_market_prices

router = APIRouter(tags=["prices"])


@router.get("/prices", response_model=PricesResponse)
def get_prices(
    market_id: str = Query(
        ...,
        min_length=1,
        description="Canonical market_id (e.g. KOLAR_APMC) or raw market name.",
    ),
    commodity: str | None = Query(
        default=None,
        description="Commodity name filter (defaults to Tomato).",
    ),
    district: str | None = Query(
        default=None,
        description="District name filter (defaults to Kolar).",
    ),
    variety: str | None = Query(
        default=None,
        description="Optional variety filter (e.g. Tomato or Hybrid).",
    ),
    grade: str | None = Query(
        default=None,
        description="Optional grade filter (e.g. Local or FAQ).",
    ),
    from_date: dt.date | None = Query(
        default=None,
        description="Optional inclusive start report_date (YYYY-MM-DD).",
    ),
    to_date: dt.date | None = Query(
        default=None,
        description="Optional inclusive end report_date (YYYY-MM-DD).",
    ),
    as_of_date: dt.date | None = Query(
        default=None,
        description="Reference date for freshness calculation (defaults to today IST).",
    ),
    stale_after_days: int | None = Query(
        default=None,
        ge=0,
        description="Configurable stale threshold in days.",
    ),
    limit: int | None = Query(
        default=100,
        ge=1,
        le=5000,
        description="Maximum number of observations to return (most recent first).",
    ),
    settings: Settings = Depends(get_settings),
) -> PricesResponse:
    """Return dated wholesale price observations in Rs/Quintal and Rs/kg."""
    if from_date is not None and to_date is not None and from_date > to_date:
        raise HTTPException(
            status_code=400,
            detail={
                "error": "invalid_date_range",
                "message": "from_date must be on or before to_date.",
            },
        )

    df = get_market_prices_df(settings.market_prices_path)
    try:
        return get_market_prices(
            df,
            settings,
            market_id=market_id,
            commodity=commodity,
            district=district,
            variety=variety,
            grade=grade,
            from_date=from_date,
            to_date=to_date,
            as_of_date=as_of_date,
            stale_after_days=stale_after_days,
            limit=limit,
        )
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
