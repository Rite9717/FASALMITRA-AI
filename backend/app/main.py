"""FastAPI application entrypoint for FasalMitra AI."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path

import pandas as pd
from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.app.api.v1 import v1_router
from backend.app.core.config import Settings, get_settings
from backend.app.repositories.market_repository import get_market_prices_df
from backend.app.services.price_sync import get_sync_status, start_background_price_sync

PROJECT_ROOT = Path(__file__).resolve().parents[2]
FRONTEND_DIST_DIR = PROJECT_ROOT / "frontend" / "dist"


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        if (
            settings.auto_price_sync_on_startup
            and settings.app_env.lower() != "test"
            and not os.getenv("PYTEST_CURRENT_TEST")
        ):
            start_background_price_sync(settings)
        yield

    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "Deterministic market price, freshness, and decision-support API "
            "for FasalMitra AI (Kolar Tomato pilot)."
        ),
        lifespan=lifespan,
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
        latest_report_date: str | None = None
        try:
            df = get_market_prices_df(current_settings.market_prices_path)
            data_loaded = True
            record_count = int(len(df))
            if not df.empty and "report_date" in df.columns:
                max_dt = pd.to_datetime(df["report_date"], errors="coerce").dropna().max()
                if not pd.isna(max_dt):
                    latest_report_date = max_dt.date().isoformat()
        except FileNotFoundError:
            data_loaded = False
            record_count = 0

        return {
            "status": "ok",
            "service": "fasalmitra-api",
            "environment": current_settings.app_env,
            "data_loaded": data_loaded,
            "record_count": record_count,
            "latest_report_date": latest_report_date,
            "price_sync": get_sync_status(),
        }

    application.include_router(v1_router)

    dist_index = FRONTEND_DIST_DIR / "index.html"
    if dist_index.is_file():
        assets_dir = FRONTEND_DIST_DIR / "assets"
        images_dir = FRONTEND_DIST_DIR / "images"
        if assets_dir.is_dir():
            application.mount("/assets", StaticFiles(directory=assets_dir), name="frontend-assets")
        if images_dir.is_dir():
            application.mount("/images", StaticFiles(directory=images_dir), name="frontend-images")

        @application.get("/{full_path:path}", include_in_schema=False)
        def serve_spa(full_path: str) -> FileResponse:
            if full_path.startswith("api/"):
                raise HTTPException(status_code=404, detail="API route not found")
            candidate = (FRONTEND_DIST_DIR / full_path).resolve()
            if (
                full_path
                and candidate.is_file()
                and FRONTEND_DIST_DIR.resolve() in candidate.parents
            ):
                return FileResponse(candidate)
            return FileResponse(dist_index)

    return application


app = create_app()
