"""GET /api/v1/trends endpoint (Day 5 market series trends & coverage)."""

from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Depends, Query

from backend.app.core.config import Settings, get_settings
from backend.app.repositories.market_repository import get_market_prices_df
from backend.app.schemas.trend import TrendsResponse
from backend.app.services.trends import build_market_trends

router = APIRouter(tags=["trends"])


@router.get("/trends", response_model=TrendsResponse)
def get_trends(
    commodity: str | None = Query(default=None),
    district: str | None = Query(default=None),
    variety: str = Query(default="Tomato"),
    grade: str | None = Query(default=None),
    include_aliases: bool = Query(
        default=True,
        description="Group verified legacy and APMC spellings using data/reference/market_aliases.csv.",
    ),
    as_of_date: dt.date | None = Query(default=None),
    stale_after_days: int | None = Query(default=None, ge=0),
    settings: Settings = Depends(get_settings),
) -> TrendsResponse:
    """Return 7/14/30-observation market trends for comparable commodity/variety/grade series."""
    df = get_market_prices_df(settings.market_prices_path)
    return build_market_trends(
        df,
        settings,
        commodity=commodity,
        district=district,
        variety=variety,
        grade=grade,
        include_aliases=include_aliases,
        as_of_date=as_of_date,
        stale_after_days=stale_after_days,
    )
