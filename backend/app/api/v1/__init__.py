"""API v1 routers package."""

from fastapi import APIRouter

from backend.app.api.v1.forecast import router as forecast_router
from backend.app.api.v1.markets import router as markets_router
from backend.app.api.v1.optimise import router as optimise_router
from backend.app.api.v1.prices import router as prices_router
from backend.app.api.v1.trends import router as trends_router

v1_router = APIRouter(prefix="/api/v1")
v1_router.include_router(markets_router)
v1_router.include_router(prices_router)
v1_router.include_router(trends_router)
v1_router.include_router(optimise_router)
v1_router.include_router(forecast_router)

__all__ = ["v1_router"]
