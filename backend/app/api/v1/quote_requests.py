"""GET /api/v1/service-options and POST /api/v1/quote-requests endpoints (Day 13)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from backend.app.schemas.services_registry import (
    QuoteRequestAuditResponse,
    QuoteRequestInput,
    ServiceOptionsResponse,
)
from backend.app.services.service_registry import (
    ConsentRequiredError,
    ServiceContactNotFoundError,
    get_service_options,
    submit_quote_request,
)

router = APIRouter(tags=["service-registry"])


@router.get("/service-options", response_model=ServiceOptionsResponse)
def list_service_options(
    service_type: str | None = Query(
        default=None,
        description="Optional filter: transport, storage, or fpo.",
    ),
    area: str | None = Query(
        default=None,
        description="Optional area or market_id filter (e.g. KOLAR_APMC).",
    ),
) -> ServiceOptionsResponse:
    """List verified/placeholder transport, storage, and FPO contacts."""
    return get_service_options(service_type=service_type, area_query=area)


@router.post("/quote-requests", response_model=QuoteRequestAuditResponse)
def create_quote_request(payload: QuoteRequestInput) -> QuoteRequestAuditResponse:
    """Record a consent-gated demo quote enquiry without auto-sending external messages."""
    try:
        return submit_quote_request(payload)
    except ConsentRequiredError as exc:
        raise HTTPException(
            status_code=400,
            detail={"error": "consent_required", "message": str(exc)},
        ) from exc
    except ServiceContactNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail={"error": "contact_not_found", "message": f"Unknown contact_id: {exc}"},
        ) from exc
