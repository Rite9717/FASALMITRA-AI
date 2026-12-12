"""Day 13 transport/storage/FPO registry loader and consent-gated enquiry handler."""

from __future__ import annotations

import datetime as dt
import json
import uuid
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

from backend.app.schemas.services_registry import (
    QuoteRequestAuditResponse,
    QuoteRequestInput,
    ServiceOption,
    ServiceOptionsResponse,
)

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_REGISTRY_PATH = PROJECT_ROOT / "data" / "reference" / "service_registry.csv"
DEFAULT_QUOTE_LOG_PATH = PROJECT_ROOT / "data" / "interim" / "demo_quote_requests.jsonl"
IST = ZoneInfo("Asia/Kolkata")


class ConsentRequiredError(ValueError):
    """Raised when a quote request is submitted without explicit farmer consent."""


class ServiceContactNotFoundError(KeyError):
    """Raised when the requested contact_id does not exist in the registry."""


def get_service_options(
    *,
    service_type: str | None = None,
    area_query: str | None = None,
    registry_path: Path = DEFAULT_REGISTRY_PATH,
) -> ServiceOptionsResponse:
    """Load service options filtered by optional type and area, preserving verification metadata."""
    if not registry_path.is_file():
        return ServiceOptionsResponse(count=0, options=[])

    df = pd.read_csv(registry_path)
    if service_type and service_type.strip().lower() != "all":
        df = df[df["service_type"].astype(str).str.lower() == service_type.strip().lower()]

    if area_query and area_query.strip():
        q = area_query.strip().lower().replace("_apmc", "").replace("_", " ")
        df = df[
            df["area"].astype(str).str.lower().str.contains(q, regex=False)
            | df["area"].astype(str).str.lower().str.contains("kolar", regex=False)
        ]

    options: list[ServiceOption] = []
    for _, row in df.iterrows():
        src = str(row["source"])
        options.append(
            ServiceOption(
                contact_id=str(row["contact_id"]),
                name=str(row["name"]),
                service_type=str(row["service_type"]),  # type: ignore[arg-type]
                area=str(row["area"]),
                crop_served=str(row["crop_served"]),
                phone=str(row["phone"]),
                rate_terms=str(row["rate_terms"]),
                availability_status=str(row["availability_status"]),
                verification_status=str(row["verification_status"]),
                source=src,
                verified_by=str(row["verified_by"]),
                last_verified_at=str(row["last_verified_at"]),
                is_demo_placeholder=(src == "synthetic_demo_only"),
            )
        )

    return ServiceOptionsResponse(count=len(options), options=options)


def submit_quote_request(
    req: QuoteRequestInput,
    *,
    registry_path: Path = DEFAULT_REGISTRY_PATH,
    log_path: Path | None = None,
) -> QuoteRequestAuditResponse:
    """Enforce explicit farmer consent, redact unshared PII, and record a demo enquiry log."""
    target_log_path = log_path or DEFAULT_QUOTE_LOG_PATH
    if not req.farmer_consent:
        raise ConsentRequiredError(
            "Explicit farmer consent (farmer_consent=true) is required before preparing any quote enquiry."
        )

    all_opts = get_service_options(registry_path=registry_path).options
    contact_map = {opt.contact_id: opt for opt in all_opts}
    if req.contact_id not in contact_map:
        raise ServiceContactNotFoundError(req.contact_id)

    contact = contact_map[req.contact_id]
    enquiry_id = f"enq_{uuid.uuid4().hex[:10]}"
    audit_ts = dt.datetime.now(tz=IST).isoformat(timespec="seconds")

    shared_details: dict[str, object] = {
        "request_id": req.request_id or enquiry_id,
        "market_id": req.market_id,
        "commodity": req.commodity,
        "variety": req.variety,
        "grade": req.grade,
        "quantity_kg": req.quantity_kg,
        "preferred_date": str(req.preferred_date) if req.preferred_date else None,
        "notes": req.notes,
        "farmer_phone_shared": bool(req.share_farmer_phone and req.farmer_phone),
        "farmer_phone": (
            req.farmer_phone.strip()
            if req.share_farmer_phone and req.farmer_phone and req.farmer_phone.strip()
            else "[REDACTED — farmer declined phone sharing]"
        ),
    }

    target_log_path.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "enquiry_id": enquiry_id,
        "status": "demo_request_not_sent",
        "audit_timestamp": audit_ts,
        "consent_recorded": True,
        "contact_id": contact.contact_id,
        "shared_details": shared_details,
    }
    with target_log_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record) + "\n")

    return QuoteRequestAuditResponse(
        enquiry_id=enquiry_id,
        status="demo_request_not_sent",
        status_label="Demo request — not sent",
        audit_timestamp=audit_ts,
        consent_recorded=True,
        contact=contact,
        shared_details=shared_details,
    )
