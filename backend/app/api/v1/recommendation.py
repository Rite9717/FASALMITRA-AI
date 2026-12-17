"""POST /api/v1/recommendation, GET /api/v1/voice-advice, and POST /api/v1/voice-webhook endpoints."""

from __future__ import annotations

import datetime as dt
import os
from typing import Any
from zoneinfo import ZoneInfo

import httpx
from fastapi import APIRouter, Body, Depends, HTTPException, Query

from backend.app.core.config import Settings, get_settings
from backend.app.repositories.market_repository import get_market_prices_df
from backend.app.services.decision_store import list_saved_decisions, save_farmer_decision
from backend.app.schemas.recommendation import (
    AgentChatRequest,
    AgentChatResponse,
    RecommendationRequest,
    RecommendationResponse,
    TransportQuoteInput,
    VoiceWebhookResponse,
)
from backend.app.schemas.ripening import RipeningRiskRequest
from backend.app.services.recommendation import (
    PILOT_DEFAULT_MARKETS,
    _canonicalize_market,
    ask_lyzr_manager_agent,
    build_recommendation,
    handle_voice_webhook,
)
from backend.app.services.ripening_model import predict_ripening_wait_risk

router = APIRouter(tags=["recommendation"])
IST = ZoneInfo("Asia/Kolkata")
_LATEST_VOICE_SESSION: dict[str, Any] | None = None


def _save_latest_voice_session(
    *,
    source_endpoint: str,
    req: RecommendationRequest,
    rec: RecommendationResponse,
) -> None:
    global _LATEST_VOICE_SESSION
    transport_amt: float | None = None
    for q in req.transport_quotes:
        if q.amount_rs is not None:
            transport_amt = float(q.amount_rs)
            break
    best = rec.recommended_option
    _LATEST_VOICE_SESSION = {
        "captured_at": dt.datetime.now(tz=IST).isoformat(timespec="seconds"),
        "source_endpoint": source_endpoint,
        "parsed_request": {
            "market_id": req.target_market_id or (best.market_id if best else "KOLAR_APMC"),
            "variety": req.variety or "Tomato",
            "grade": req.grade or "Local",
            "quantity_kg": float(req.quantity_kg),
            "maturity_stage": req.maturity_stage,
            "cash_urgency": req.cash_urgency,
            "storage_available": bool(req.storage_available),
            "transport_cost_rs": transport_amt,
            "loading_unloading_rs": req.loading_unloading_rs,
            "market_fee_rs": req.market_fee_rs,
            "commission_rate": req.commission_rate,
            "commission_pct": (
                round(float(req.commission_rate) * 100.0, 2)
                if req.commission_rate is not None
                else None
            ),
            "other_known_costs_rs": req.other_known_costs_rs,
            "language": req.language,
        },
        "recommendation_summary": rec.summary,
        "recommended_market": best.display_name if best else None,
        "recommended_action": best.action if best else None,
        "wait_1_day_risk": rec.perishability_wait_1_day.risk_band,
    }


@router.get("/voice-advice")
def get_voice_advice(
    quantity_kg: float = Query(default=2000.0, gt=0, description="Tomato quantity in kg"),
    market_id: str = Query(default="KOLAR_APMC", description="Preferred mandi e.g. KOLAR_APMC"),
    variety: str = Query(default="Tomato", description="Tomato variety e.g. Tomato or Hybrid"),
    grade: str = Query(default="Local", description="Tomato grade e.g. Local or FAQ"),
    maturity_stage: str = Query(default="unknown", description="mature_green, turning, firm_ripe, overripe, unknown"),
    cash_urgency: str = Query(default="tomorrow", description="today, tomorrow, or flexible"),
    storage_available: bool = Query(default=False, description="Whether cool/shaded storage is available"),
    handling_condition: str = Query(default="normal", description="normal, bruised, or wet"),
    wait_days: int = Query(default=1, ge=0, le=2, description="0=today, 1=tomorrow, 2=day after tomorrow"),
    transport_cost_rs: float | None = Query(default=None, ge=0, description="Estimated transport cost in INR"),
    loading_unloading_rs: float | None = Query(default=None, ge=0, description="Loading/unloading charges in INR"),
    market_fee_rs: float | None = Query(default=None, ge=0, description="Mandi/market fee in INR"),
    commission_pct: float | None = Query(default=None, ge=0, le=100, description="Commission percentage (e.g. 5)"),
    other_known_costs_rs: float | None = Query(default=None, ge=0, description="Other charges in INR"),
    language: str = Query(default="en", description="Reply language: en, kn, or hi"),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    """Compact flat-query endpoint ideal for Voice AI tool calling (no nested JSON body)."""
    df = get_market_prices_df(settings.market_prices_path)
    stage = maturity_stage.strip().lower()
    if stage not in {"mature_green", "turning", "firm_ripe", "overripe", "unknown"}:
        stage = "unknown"
    urgency = cash_urgency.strip().lower()
    if urgency not in {"today", "tomorrow", "flexible"}:
        urgency = "tomorrow"
    handling = handling_condition.strip().lower()
    if handling not in {"normal", "bruised", "wet"}:
        handling = "normal"
    lang = language.strip().lower()
    if lang not in {"en", "kn", "hi"}:
        lang = "en"

    canon_market = _canonicalize_market(market_id)
    quotes = []
    if transport_cost_rs is not None:
        quotes.append(
            TransportQuoteInput(market_id=canon_market, amount_rs=transport_cost_rs, source="farmer_quote")
        )
    else:
        quotes.append(TransportQuoteInput(market_id=canon_market, amount_rs=None, source="unknown"))
    for m_default in PILOT_DEFAULT_MARKETS:
        if m_default != canon_market:
            quotes.append(TransportQuoteInput(market_id=m_default, amount_rs=None, source="unknown"))

    req_obj = RecommendationRequest(
        variety=variety,
        grade=grade,
        quantity_kg=quantity_kg,
        maturity_stage=stage,  # type: ignore[arg-type]
        handling_condition=handling,  # type: ignore[arg-type]
        cash_urgency=urgency,  # type: ignore[arg-type]
        storage_available=storage_available,
        target_market_id=canon_market,
        transport_quotes=quotes,
        loading_unloading_rs=loading_unloading_rs,
        market_fee_rs=market_fee_rs,
        commission_rate=(commission_pct / 100.0) if commission_pct is not None else None,
        other_known_costs_rs=other_known_costs_rs,
        language=lang,  # type: ignore[arg-type]
    )
    rec = build_recommendation(
        req_obj,
        df,
        settings,
    )
    _save_latest_voice_session(source_endpoint="/api/v1/voice-advice", req=req_obj, rec=rec)
    ripen_req = RipeningRiskRequest(
        market_id=market_id,
        maturity_stage=stage,  # type: ignore[arg-type]
        wait_days=wait_days,
        storage_available=storage_available,
        handling_condition=handling,  # type: ignore[arg-type]
        language=lang,  # type: ignore[arg-type]
    )
    ripen = predict_ripening_wait_risk(ripen_req)
    bd = rec.calculation_breakdown
    best = rec.recommended_option
    all_opts = [opt for opt in [best, *rec.alternatives] if opt is not None]
    target_opt = next(
        (opt for opt in all_opts if opt.market_id == canon_market and opt.action == "sell_now"),
        None,
    )
    options_compared = [
        {
            "rank": opt.rank,
            "market_id": opt.market_id,
            "display_name": opt.display_name,
            "action": opt.action,
            "feasible": opt.feasible,
            "price_report_date": str(opt.price_report_date) if opt.price_report_date else None,
            "modal_price_rs_per_kg": opt.breakdown.expected_price_rs_per_kg if opt.breakdown else None,
            "net_realisation_rs": opt.breakdown.net_realisation_rs if opt.breakdown else None,
            "net_realisation_per_kg": opt.breakdown.net_realisation_per_kg if opt.breakdown else None,
            "infeasible_reasons": opt.infeasible_reasons,
            "warnings": opt.warnings,
        }
        for opt in all_opts[:5]
    ]
    return {
        "summary": rec.summary,
        "recommended_market": best.display_name if best else None,
        "recommended_action": best.action if best else None,
        "options_compared": options_compared,
        "report_date": str(best.price_report_date) if best and best.price_report_date else None,
        "modal_price_rs_per_kg": bd.expected_price_rs_per_kg if bd else None,
        "gross_value_rs": bd.gross_value_rs if bd else None,
        "transport_cost_rs": bd.transport_cost_rs if bd else None,
        "net_realisation_rs": bd.net_realisation_rs if bd else None,
        "net_realisation_per_kg": bd.net_realisation_per_kg if bd else None,
        "target_market": target_opt.display_name if target_opt else canon_market,
        "target_market_modal_rs_per_kg": (
            target_opt.breakdown.expected_price_rs_per_kg if target_opt and target_opt.breakdown else None
        ),
        "target_market_net_rs": (
            target_opt.breakdown.net_realisation_rs if target_opt and target_opt.breakdown else None
        ),
        "wait_1_day_risk": rec.perishability_wait_1_day.risk_band,
        "wait_1_day_reasons": rec.perishability_wait_1_day.reasons,
        "ripening_verdict": ripen.verdict,
        "ripening_safe_probability": ripen.safe_to_wait_probability,
        "ripening_spoken_advice": ripen.spoken_summary,
        "weather_source": ripen.weather_source,
        "weather_forecast_date": ripen.forecast_date,
        "weather_snapshot": ripen.weather_snapshot,
        "follow_up_questions": ripen.follow_up_questions,
        "ripening_tomorrow": rec.ripening_tomorrow,
        "ripening_day_after": rec.ripening_day_after,
        "unknowns": rec.unknowns,
        "risks": rec.risks,
        "farmer_next_action": rec.farmer_next_action,
        "approval_required": rec.approval_required,
    }


@router.post("/recommendation", response_model=RecommendationResponse)
def post_recommendation(
    payload: RecommendationRequest,
    settings: Settings = Depends(get_settings),
) -> RecommendationResponse:
    """Orchestrate market quotes, gated forecast, NHB perishability, and net-realisation ranking."""
    df = get_market_prices_df(settings.market_prices_path)
    rec = build_recommendation(payload, df, settings)
    if payload.request_id is None:
        _save_latest_voice_session(source_endpoint="/api/v1/recommendation", req=payload, rec=rec)
    return rec


@router.post("/voice-webhook", response_model=VoiceWebhookResponse)
def post_voice_webhook(
    payload: dict[str, Any] = Body(...),
    settings: Settings = Depends(get_settings),
) -> VoiceWebhookResponse:
    """Receive LiveKit or Lyzr structured data JSON and return deterministic advice."""
    df = get_market_prices_df(settings.market_prices_path)
    res = handle_voice_webhook(payload, df, settings)
    _save_latest_voice_session(
        source_endpoint="/api/v1/voice-webhook",
        req=res.parsed_request,
        rec=res.recommendation,
    )
    return res


@router.get("/voice-latest")
def get_latest_voice_session() -> dict[str, Any]:
    """Return the most recent Lyzr / voice tool call parameters for two-way UI sync."""
    return {
        "has_session": _LATEST_VOICE_SESSION is not None,
        "session": _LATEST_VOICE_SESSION,
    }


@router.post("/agent/chat", response_model=AgentChatResponse)
def post_agent_chat(payload: AgentChatRequest) -> AgentChatResponse:
    """Ask the FasalMitra Lyzr Manager Agent a grounded follow-up question."""
    return ask_lyzr_manager_agent(payload)


@router.post("/voice-livekit/start")
def start_lyzr_voice_livekit_session(
    payload: dict[str, Any] = Body(default={}),
) -> dict[str, Any]:
    """Start a WebRTC/LiveKit session for the deployed Lyzr Voice Agent without exposing LYZR_API_KEY."""
    api_key = os.getenv("LYZR_API_KEY", "").strip()
    voice_agent_id = (
        str(payload.get("agentId") or os.getenv("LYZR_VOICE_AGENT_ID") or "6b1c0e18493709a478c8910f")
        .strip()
    )
    if not api_key:
        raise HTTPException(
            status_code=400,
            detail="LYZR_API_KEY must be configured in .env to start a live Lyzr Voice session.",
        )

    body = {
        "agentId": voice_agent_id,
        "userIdentity": str(payload.get("userIdentity") or "fasalmitra_farmer"),
    }
    if payload.get("roomName"):
        body["roomName"] = str(payload["roomName"])

    try:
        with httpx.Client(timeout=20.0) as client:
            resp = client.post(
                "https://voice-livekit.studio.lyzr.ai/v1/sessions/start",
                headers={"Content-Type": "application/json", "x-api-key": api_key},
                json=body,
            )
            resp.raise_for_status()
            return resp.json()
    except httpx.HTTPStatusError as exc:
        raise HTTPException(
            status_code=exc.response.status_code,
            detail=f"Lyzr Voice start failed: {exc.response.text}",
        ) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Could not reach Lyzr Voice server: {exc}") from exc


@router.post("/voice-livekit/end")
def end_lyzr_voice_livekit_session(
    payload: dict[str, Any] = Body(...),
) -> dict[str, Any]:
    """Close an active Lyzr Voice LiveKit room session cleanly."""
    api_key = os.getenv("LYZR_API_KEY", "").strip()
    room_name = str(payload.get("roomName") or "").strip()
    if not api_key or not room_name:
        return {"ended": False, "roomName": room_name}

    try:
        with httpx.Client(timeout=15.0) as client:
            resp = client.post(
                "https://voice-livekit.studio.lyzr.ai/v1/sessions/end",
                headers={"Content-Type": "application/json", "x-api-key": api_key},
                json={"roomName": room_name},
            )
            return {"ended": resp.status_code < 400, "roomName": room_name, "status_code": resp.status_code}
    except Exception:
        return {"ended": False, "roomName": room_name}


@router.get("/decisions")
def get_saved_decisions(limit: int = 50) -> dict[str, Any]:
    """Return finalized farmer decisions saved from Step 4."""
    items = list_saved_decisions(limit=limit)
    return {"count": len(items), "decisions": items}


@router.post("/decisions")
def create_saved_decision(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Persist a farmer-approved decision record so it can be viewed later."""
    saved = save_farmer_decision(payload)
    return {"saved": True, "decision": saved}
