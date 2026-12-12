"""GET and POST /api/v1/ripening-risk endpoints backed by Kolar weather & ML classifier."""

from __future__ import annotations

from fastapi import APIRouter, Query

from backend.app.schemas.perishability import HandlingCondition, MaturityStage
from backend.app.schemas.ripening import RipeningRiskRequest, RipeningRiskResponse
from backend.app.services.ripening_model import predict_ripening_wait_risk

router = APIRouter(tags=["ripening-ml"])


@router.post("/ripening-risk", response_model=RipeningRiskResponse)
def post_ripening_risk(payload: RipeningRiskRequest) -> RipeningRiskResponse:
    """Predict tomato ripening & wait-vs-sell-today risk using live weather + farmer inputs."""
    return predict_ripening_wait_risk(payload)


@router.get("/ripening-risk", response_model=RipeningRiskResponse)
def get_ripening_risk(
    market_id: str = Query(default="KOLAR_APMC", description="Target mandi e.g. KOLAR_APMC"),
    maturity_stage: MaturityStage = Query(default="unknown", description="mature_green, turning, firm_ripe, overripe, unknown"),
    wait_days: int = Query(default=1, ge=0, le=3, description="0=today, 1=tomorrow, 2=day after tomorrow"),
    storage_available: bool = Query(default=False, description="Whether cool/shaded storage is available"),
    storage_temp_c: float | None = Query(default=None, ge=-5.0, le=45.0, description="Storage temperature in C if verified"),
    handling_condition: HandlingCondition = Query(default="normal", description="normal, bruised, or wet"),
    language: str = Query(default="en", description="Reply language: en, kn, or hi"),
) -> RipeningRiskResponse:
    """Flat-query ML ripening prediction endpoint for Voice AI & frontend widgets."""
    lang = language.strip().lower()
    if lang not in {"en", "kn", "hi"}:
        lang = "en"
    return predict_ripening_wait_risk(
        RipeningRiskRequest(
            market_id=market_id,
            maturity_stage=maturity_stage,
            wait_days=wait_days,
            storage_available=storage_available,
            storage_temp_c=storage_temp_c,
            storage_temp_verified=storage_temp_c is not None,
            handling_condition=handling_condition,
            language=lang,  # type: ignore[arg-type]
        )
    )
