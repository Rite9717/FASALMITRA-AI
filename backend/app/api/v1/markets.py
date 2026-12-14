"""GET /api/v1/markets endpoint."""

from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Depends, Query

from backend.app.core.config import Settings, get_settings
from backend.app.repositories.market_repository import get_market_prices_df
from backend.app.schemas.market import MarketsResponse
from backend.app.services.market_service import list_markets
from backend.app.services.price_sync import get_sync_status, sync_latest_market_prices

router = APIRouter(tags=["markets"])


@router.get("/markets/sync/status")
def get_market_sync_status() -> dict[str, object]:
    """Return latest background/manual OGD market-price sync status."""
    return get_sync_status()


@router.post("/markets/sync")
def sync_markets(
    force: bool = Query(
        default=False,
        description="Bypass cooldown and immediately check data.gov.in OGD for newer prices.",
    ),
    settings: Settings = Depends(get_settings),
) -> dict[str, object]:
    """Fetch any newer Kolar Tomato mandi prices from data.gov.in OGD APIs and reload cache."""
    result = sync_latest_market_prices(settings, force=force)
    return result.to_dict()


@router.get("/markets", response_model=MarketsResponse)
def get_markets(
    commodity: str | None = Query(
        default=None,
        description="Commodity name filter (defaults to pilot commodity Tomato).",
    ),
    district: str | None = Query(
        default=None,
        description="District name filter (defaults to pilot district Kolar).",
    ),
    variety: str | None = Query(
        default=None,
        description="Optional variety filter (e.g. Tomato or Hybrid).",
    ),
    report_date: dt.date | None = Query(
        default=None,
        description="Optional exact report date filter (YYYY-MM-DD).",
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
    settings: Settings = Depends(get_settings),
) -> MarketsResponse:
    """List verified markets with latest report date, prices (Rs/qtl and Rs/kg), and freshness."""
    df = get_market_prices_df(settings.market_prices_path)
    return list_markets(
        df,
        settings,
        commodity=commodity,
        district=district,
        variety=variety,
        report_date=report_date,
        as_of_date=as_of_date,
        stale_after_days=stale_after_days,
    )
