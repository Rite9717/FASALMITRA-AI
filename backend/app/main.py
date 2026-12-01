"""FastAPI application entrypoint for FasalMitra AI."""

from __future__ import annotations

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.app.api.v1 import v1_router
from backend.app.core.config import Settings, get_settings
from backend.app.repositories.market_repository import get_market_prices_df


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()
    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "Deterministic market price, freshness, and decision-support API "
            "for FasalMitra AI (Kolar Tomato pilot)."
        ),
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["*"],
    )

    @application.get("/health", tags=["system"])
    def health(current_settings: Settings = Depends(get_settings)) -> dict[str, object]:
        try:
            df = get_market_prices_df(current_settings.market_prices_path)
            data_loaded = True
            record_count = int(len(df))
        except FileNotFoundError:
            data_loaded = False
            record_count = 0

        return {
            "status": "ok",
            "service": "fasalmitra-api",
            "environment": current_settings.app_env,
            "data_loaded": data_loaded,
            "record_count": record_count,
        }

    application.include_router(v1_router)
    return application


app = create_app()
