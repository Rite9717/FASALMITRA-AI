"""Day 10-11 end-to-end recommendation orchestrator and voice webhook normalizer.

All numerical values come strictly from deterministic backend services (forecast,
perishability, net-realisation optimiser). Optional Lyzr agent calls only refine
plain-language phrasing and never alter or invent numbers.
"""

from __future__ import annotations

import datetime as dt
import json
import uuid
from pathlib import Path
from typing import Any

import pandas as pd

from backend.app.agents.lyzr_client import LyzrAgentClient, LyzrConfigError
from backend.app.agents.prompts import (
    CHAT_ASSISTANT_SYSTEM_PROMPT,
    MANAGER_AGENT_SYSTEM_PROMPT,
)
from backend.app.core.config import Settings
from backend.app.schemas.forecast import ForecastRequest, ForecastResponse
from backend.app.schemas.optimise import CostInputs, MarketOptionInput, OptimiseRequest, RankedMarketOption
from backend.app.schemas.perishability import PerishabilityRequest
from backend.app.schemas.recommendation import (
    AgentChatRequest,
    AgentChatResponse,
    RecommendationRequest,
    RecommendationResponse,
    TransportQuoteInput,
    VoiceWebhookResponse,
)
from backend.app.schemas.ripening import RipeningRiskRequest
from backend.app.services.aliases import DEFAULT_ALIAS_PATH, build_raw_to_canonical_map
from backend.app.services.forecast_service import DEFAULT_MODEL_BUNDLE_PATH, predict_next_day_price
from backend.app.services.market_service import MarketNotFoundError
from backend.app.services.optimiser import optimise_market_options
from backend.app.services.perishability import assess_perishability
from backend.app.services.ripening_model import predict_ripening_wait_risk

PILOT_DEFAULT_MARKETS: tuple[str, ...] = (
    "KOLAR_APMC",
    "BANGARPET_APMC",
    "MULBAGAL_APMC",
    "SRINIVASAPUR_APMC",
)


def _dedupe_preserve(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        clean = item.strip()
        if clean and clean not in seen:
            seen.add(clean)
            out.append(clean)
    return out


def _canonicalize_market(market_id: str, alias_path: Path = DEFAULT_ALIAS_PATH) -> str:
    alias_map = build_raw_to_canonical_map(alias_path)
    key = market_id.strip().lower()
    if key in alias_map:
        return alias_map[key].canonical_market_id
    return market_id.strip().upper().replace(" ", "_")


def _build_localised_summary(
    *,
    language: str,
    best: RankedMarketOption | None,
    perish_wait_risk: str,
    forecast_note: str,
) -> tuple[str, str]:
    """Build deterministic 1-2 sentence summary and next-action text without LLM hallucinations."""
    if best is None or best.breakdown is None:
        if language == "kn":
            return (
                "ಲಭ್ಯವಿರುವ ಮಾರುಕಟ್ಟೆ ಮತ್ತು ವೆಚ್ಚದ ವಿವರಗಳಿಂದ ಸದ್ಯಕ್ಕೆ ಸ್ಪಷ್ಟ ಆಯ್ಕೆ ದೊರೆಯಲಿಲ್ಲ.",
                "ದಯವಿಟ್ಟು ಸಾಗಣೆ ವೆಚ್ಚ ಮತ್ತು ಮಾರುಕಟ್ಟೆ ಆಯ್ಕೆಗಳನ್ನು ಪರಿಶೀಲಿಸಿ ಮತ್ತೊಮ್ಮೆ ಪ್ರಯತ್ನಿಸಿ.",
            )
        if language == "hi":
            return (
                "मौजूदा बाज़ार और लागत विवरण के आधार पर अभी कोई स्पष्ट विकल्प नहीं मिला।",
                "कृपया परिवहन लागत और मंडी विकल्प जांचकर दोबारा प्रयास करें।",
            )
        return (
            "No feasible market option could be ranked with the current constraints and price coverage.",
            "Confirm transport availability, harvest deadline, or candidate mandis before deciding.",
        )

    bd = best.breakdown
    action_en = "sell today" if best.action == "sell_now" else "wait 1 day and sell"
    price_str = f"₹{bd.expected_price_rs_per_kg:.2f}/kg"
    net_str = f"₹{bd.net_realisation_rs:,.0f}"
    net_kg_str = f"₹{bd.net_realisation_per_kg:.2f}/kg"

    if language == "kn":
        action_kn = "ಇಂದೇ ಮಾರಾಟ" if best.action == "sell_now" else "ಒಂದು ದಿನ ಕಾದು ಮಾರಾಟ"
        summary = (
            f"{best.display_name} ನಲ್ಲಿ {action_kn} ಮಾಡುವುದು ಉತ್ತಮ ಆಯ್ಕೆಯಾಗಿದೆ "
            f"(ಅಂದಾಜು ಮಾರುಕಟ್ಟೆ ದರ {price_str}, ನಿವ್ವಳ ಆದಾಯ ಸುಮಾರು {net_str} ಅಥವಾ {net_kg_str}). "
            f"{forecast_note}"
        )
        next_action = (
            "ವೆಚ್ಚದ ವಿವರಗಳನ್ನು ದೃಢೀಕರಿಸಿ; ಖರೀದಿದಾರರು ಅಥವಾ ಸಾಗಣೆದಾರರನ್ನು ಸಂಪರ್ಕಿಸುವ ಮೊದಲು ನಿಮ್ಮ ಅನುಮೋದನೆ ಅಗತ್ಯ."
        )
        return summary, next_action

    if language == "hi":
        action_hi = "आज बेचें" if best.action == "sell_now" else "1 दिन रुककर बेचें"
        summary = (
            f"{best.display_name} में {action_hi} सबसे बेहतर विकल्प है "
            f"(मंडी भाव {price_str}, अनुमानित शुद्ध आय {net_str} यानी {net_kg_str})। "
            f"{forecast_note}"
        )
        next_action = (
            "खर्च के विवरण की पुष्टि करें; किसी खरीदार या ट्रांसपोर्टर को अनुरोध भेजने से पहले आपकी सहमति ज़रूरी है।"
        )
        return summary, next_action

    summary = (
        f"Recommended option: {action_en} at {best.display_name} based on reported modal price {price_str}, "
        f"giving an estimated net realisation of {net_str} ({net_kg_str} harvested). {forecast_note}"
    )
    if perish_wait_risk == "high":
        next_action = (
            "Confirm transport and fee details for immediate sale today; review and approve explicitly before sending any enquiry."
        )
    else:
        next_action = (
            "Review itemised deductions and unknown costs; explicitly confirm before sending any buyer or transport enquiry."
        )
    return summary, next_action


def _optional_lyzr_paraphrase(
    req: RecommendationRequest,
    response_payload: RecommendationResponse,
) -> tuple[str, str, bool]:
    """Use LyzrAgentClient solely for plain-language phrasing when explicitly requested."""
    if not req.use_lyzr_explanation:
        return response_payload.summary, response_payload.farmer_next_action, False

    try:
        client = LyzrAgentClient()
        prompt_payload = {
            "instructions": MANAGER_AGENT_SYSTEM_PROMPT,
            "language": req.language,
            "deterministic_summary": response_payload.summary,
            "recommended_option": (
                response_payload.recommended_option.model_dump(mode="json")
                if response_payload.recommended_option
                else None
            ),
            "risks": response_payload.risks,
            "unknowns": response_payload.unknowns,
            "farmer_next_action": response_payload.farmer_next_action,
            "rule": "Keep every rupee amount, price, and market name identical to deterministic_summary.",
        }
        raw = client.chat(
            json.dumps(prompt_payload),
            session_id=response_payload.request_id,
        )
        candidate = (
            (raw.get("response") or raw.get("agent_response") or raw.get("message"))
            if isinstance(raw, dict)
            else None
        )
        if isinstance(candidate, str) and candidate.strip():
            return candidate.strip(), response_payload.farmer_next_action, True
    except (LyzrConfigError, Exception):
        pass
    return response_payload.summary, response_payload.farmer_next_action, False


def _identity_or_intro_reply(message: str, language: str) -> str | None:
    lower = (message or "").strip().lower()
    if not lower:
        return None
    identity_triggers = (
        "who are you",
        "what are you",
        "introduce yourself",
        "your name",
        "what is fasalmitra",
        "what can you do",
        "how do you work",
        "how does this work",
        "तुम कौन हो",
        "आप कौन हैं",
        "फसलमित्र क्या है",
        "ನೀವು ಯಾರು",
    )
    is_pure_greeting = lower in {"hi", "hello", "hey", "namaste", "namaskara", "नमस्ते", "ನಮಸ್ಕಾರ"}
    if not (is_pure_greeting or any(tok in lower for tok in identity_triggers)):
        return None

    if language == "hi":
        return (
            "मैं फ़सलमित्र AI हूँ — कोलार के टमाटर किसानों के लिए एक मंडी निर्णय सहायक। "
            "मैं आपकी स्थानीय मंडियों (कोलार, बंगारपेट, श्रीनिवासपुर, मुलबागल) के ताज़ा भावों की तुलना करता हूँ, "
            "गाड़ी-भाड़े और मंडी खर्च के बाद असली शुद्ध कमाई निकालता हूँ, और टमाटर की पकाई व लाइव मौसम देखकर "
            "बताता हूँ कि आज बेचना सुरक्षित है या 1–2 दिन रुकना। अंतिम निर्णय हमेशा आपका होता है।"
        )
    if language == "kn":
        return (
            "ನಾನು ಫಸಲ್‌ಮಿತ್ರ AI — ಕೋಲಾರದ ಟೊಮೆಟೊ ರೈತರಿಗಾಗಿ ರೂಪಿಸಲಾದ ಮಂಡಿ ನಿರ್ಧಾರ ಸಹಾಯಕ. "
            "ಸಮೀಪದ ಮಂಡಿಗಳ ದರಗಳನ್ನು ಹೋಲಿಸಿ, ಸಾಗಣೆ ಮತ್ತು ಶುಲ್ಕಗಳನ್ನು ಕಳೆದ ನಂತರ ನಿಜವಾದ ನಿವ್ವಳ ಆದಾಯವನ್ನು ತೋರಿಸುತ್ತೇನೆ, "
            "ಹಾಗೂ ಟೊಮೆಟೊ ಹಣ್ಣಾಗುವ ಸ್ಥಿತಿ ಮತ್ತು ಲೈವ್ ಹವಾಮಾನದ ಆಧಾರದಲ್ಲಿ ಇಂದು ಮಾರುವುದು ಸುರಕ್ಷಿತವೇ ಅಥವಾ ಕಾಯಬಹುದೇ ಎಂದು ತಿಳಿಸುತ್ತೇನೆ. ಅಂತಿಮ ನಿರ್ಧಾರ ನಿಮ್ಮದೇ."
        )
    return (
        "I am FasalMitra AI, an agricultural decision assistant built for tomato farmers in Kolar, Karnataka. "
        "I help you compare AGMARKNET prices across nearby mandis (Kolar, Bangarpet, Srinivasapur, and Mulbagal), "
        "deduct real transport and mandi fees to see true net take-home profit, and check tomato ripeness against live local weather "
        "before you decide whether to sell today or wait 1–2 days. Every final decision always stays in your hands."
    )


def ask_lyzr_manager_agent(req: AgentChatRequest) -> AgentChatResponse:
    """Send a farmer question plus deterministic context to the configured Lyzr Manager Agent."""
    intro_reply = _identity_or_intro_reply(req.message, req.language)
    if intro_reply is not None:
        return AgentChatResponse(
            session_id=req.session_id,
            reply=intro_reply,
            configured=True,
            source="fasalmitra_assistant",
        )

    prompt_payload = {
        "instructions": CHAT_ASSISTANT_SYSTEM_PROMPT,
        "response_mode": "plain_text_conversation",
        "language": req.language,
        "farmer_question": req.message,
        "grounded_context": req.recommendation_context or {},
    }
    try:
        client = LyzrAgentClient()
        raw = client.chat(json.dumps(prompt_payload), session_id=req.session_id)
        reply = (
            (raw.get("response") or raw.get("agent_response") or raw.get("message"))
            if isinstance(raw, dict)
            else None
        )
        if isinstance(reply, str) and reply.strip():
            clean_reply = reply.strip()
            if clean_reply.startswith("```"):
                lines = clean_reply.splitlines()
                if len(lines) >= 3:
                    clean_reply = "\n".join(lines[1:-1]).strip()
            if clean_reply.startswith("{"):
                try:
                    parsed_reply = json.loads(clean_reply)
                    if isinstance(parsed_reply, dict) and parsed_reply.get("summary"):
                        parts = [str(parsed_reply["summary"]).strip()]
                        if parsed_reply.get("farmer_next_action"):
                            parts.append(str(parsed_reply["farmer_next_action"]).strip())
                        clean_reply = " ".join(parts)
                except Exception:
                    pass
            return AgentChatResponse(
                session_id=req.session_id,
                reply=clean_reply,
                configured=True,
                source="lyzr_manager_agent",
            )
    except LyzrConfigError as exc:
        ctx = req.recommendation_context or {}
        summary = ctx.get("summary")
        if isinstance(summary, str) and summary.strip():
            risks = ctx.get("risks") or []
            unknowns = ctx.get("unknowns") or []
            parts = [summary.strip()]
            if risks:
                parts.append(f"Key risk: {risks[0]}")
            if unknowns:
                parts.append(f"Open unknown: {unknowns[0]}")
            parts.append(
                "Note: Add LYZR_AGENT_ID in .env (from studio.lyzr.ai) to enable live Lyzr LLM replies."
            )
            reply_text = " ".join(parts)
        else:
            reply_text = (
                f"Lyzr Agent is not configured yet ({exc}). "
                "Add LYZR_API_KEY and LYZR_AGENT_ID in .env to enable live Lyzr replies."
            )
        return AgentChatResponse(
            session_id=req.session_id,
            reply=reply_text,
            configured=False,
            source="fallback_unconfigured",
        )
    except Exception as exc:
        return AgentChatResponse(
            session_id=req.session_id,
            reply=f"Could not reach Lyzr Agent right now ({exc}). Deterministic backend calculations above remain valid.",
            configured=True,
            source="fallback_unconfigured",
        )

    return AgentChatResponse(
        session_id=req.session_id,
        reply="Lyzr Agent returned an empty response. Deterministic backend calculations above remain valid.",
        configured=True,
        source="fallback_unconfigured",
    )


def build_recommendation(
    req: RecommendationRequest,
    df: pd.DataFrame,
    settings: Settings,
    *,
    model_bundle_path: Path = DEFAULT_MODEL_BUNDLE_PATH,
    alias_path: Path = DEFAULT_ALIAS_PATH,
) -> RecommendationResponse:
    """Run Day 10-11 deterministic orchestration across forecasts, perishability, and net optimisation."""
    req_id = req.request_id or f"rec_{uuid.uuid4().hex[:10]}"
    base_date = req.harvest_date or req.as_of_date
    next_date = (base_date + dt.timedelta(days=1)) if base_date else None

    # 1. Determine candidate markets from explicit transport_quotes/target_market_id or Kolar defaults
    quote_by_market: dict[str, TransportQuoteInput] = {}
    candidate_ids: list[str] = []

    if req.target_market_id:
        canon = _canonicalize_market(req.target_market_id, alias_path=alias_path)
        candidate_ids.append(canon)

    for q in req.transport_quotes:
        canon = _canonicalize_market(q.market_id, alias_path=alias_path)
        quote_by_market[canon] = q
        if canon not in candidate_ids:
            candidate_ids.append(canon)

    if not candidate_ids:
        candidate_ids = list(PILOT_DEFAULT_MARKETS)

    # 2. Fetch gated D+1 forecasts per candidate market
    forecasts: list[ForecastResponse] = []
    forecast_by_market: dict[str, ForecastResponse] = {}
    risks: list[str] = []
    unknowns: list[str] = []

    for mid in candidate_ids:
        try:
            f_res = predict_next_day_price(
                ForecastRequest(
                    market_id=mid,
                    commodity=req.commodity,
                    district=req.district,
                    variety=req.variety,
                    grade=req.grade,
                    as_of_date=req.as_of_date,
                ),
                df,
                settings,
                model_bundle_path=model_bundle_path,
                alias_path=alias_path,
            )
            forecasts.append(f_res)
            forecast_by_market[mid] = f_res
        except MarketNotFoundError:
            risks.append(f"Market '{mid}' was not found in historical dataset and was skipped.")

    # 3. Run Day 9 NHB perishability checks for immediate sale (wait=0) and 1-day hold (wait=1)
    perish_now = assess_perishability(
        PerishabilityRequest(
            commodity=req.commodity,
            maturity_stage=req.maturity_stage,
            wait_days=0,
            storage_available=req.storage_available,
            storage_temp_c=req.storage_temp_c,
            storage_rh_pct=req.storage_rh_pct,
            storage_temp_verified=req.storage_temp_verified,
            variety=req.variety,
            handling_condition=req.handling_condition,
            weather_warning=req.weather_warning,
        )
    )
    perish_wait = assess_perishability(
        PerishabilityRequest(
            commodity=req.commodity,
            maturity_stage=req.maturity_stage,
            wait_days=1,
            storage_available=req.storage_available,
            storage_temp_c=req.storage_temp_c,
            storage_rh_pct=req.storage_rh_pct,
            storage_temp_verified=req.storage_temp_verified,
            variety=req.variety,
            handling_condition=req.handling_condition,
            weather_warning=req.weather_warning,
        )
    )

    # 4. Build candidate market options (sell_now per market + wait_1_day on primary market)
    options: list[MarketOptionInput] = []
    for mid in candidate_ids:
        q = quote_by_market.get(mid)
        costs = CostInputs(
            transport_cost_rs=q.amount_rs if q and q.source not in {"unknown", "no_vehicle"} else None,
            transport_source=q.source if q else "unknown",
            loading_unloading_rs=req.loading_unloading_rs,
            market_fee_rs=req.market_fee_rs,
            fixed_commission_rs=req.fixed_commission_rs,
            commission_rate=req.commission_rate,
            storage_cost_rs=0.0,
            other_known_costs_rs=req.other_known_costs_rs,
        )
        options.append(
            MarketOptionInput(
                option_id=f"{mid}_sell_now",
                market_id=mid,
                action="sell_now",
                target_sale_date=base_date,
                costs=costs,
            )
        )

    primary_mid = candidate_ids[0]
    primary_forecast = forecast_by_market.get(primary_mid)
    primary_q = quote_by_market.get(primary_mid)
    wait_expected_kg = (
        primary_forecast.prediction_p50
        if primary_forecast
        and primary_forecast.forecast_status in {"accepted", "experimental", "baseline_only"}
        else None
    )
    if (
        primary_forecast
        and primary_forecast.forecast_status in {"experimental", "baseline_only"}
        and primary_forecast.prediction_p50 is not None
    ):
        risks.append(
            f"Wait-1-day comparison uses indicative {primary_forecast.forecast_status} price "
            f"(₹{primary_forecast.prediction_p50:.2f}/kg); spot price can still swing."
        )
    options.append(
        MarketOptionInput(
            option_id=f"{primary_mid}_wait_1_day",
            market_id=primary_mid,
            action="wait_1_day",
            target_sale_date=next_date,
            expected_modal_price_rs_per_kg=wait_expected_kg,
            costs=CostInputs(
                transport_cost_rs=(
                    primary_q.amount_rs
                    if primary_q and primary_q.source not in {"unknown", "no_vehicle"}
                    else None
                ),
                transport_source=primary_q.source if primary_q else "unknown",
                loading_unloading_rs=req.loading_unloading_rs,
                market_fee_rs=req.market_fee_rs,
                fixed_commission_rs=req.fixed_commission_rs,
                commission_rate=req.commission_rate,
                storage_cost_rs=req.storage_cost_rs,
                other_known_costs_rs=req.other_known_costs_rs,
            ),
        )
    )

    # 5. Deterministic net-realisation optimisation & ranking
    optimised = optimise_market_options(
        OptimiseRequest(
            request_id=req_id,
            district=req.district,
            commodity=req.commodity,
            variety=req.variety,
            grade=req.grade,
            quantity_kg=req.quantity_kg,
            harvest_date=req.harvest_date,
            sell_by_date=req.sell_by_date,
            cash_urgency=req.cash_urgency,
            storage_available=req.storage_available,
            storage_temp_verified=req.storage_temp_verified,
            options=options,
        ),
        df,
        settings,
        alias_path=alias_path,
    )

    best_opt: RankedMarketOption | None = None
    alternatives: list[RankedMarketOption] = []
    if optimised.best_feasible_option_id:
        for opt in optimised.options:
            if opt.option_id == optimised.best_feasible_option_id and best_opt is None:
                best_opt = opt
            else:
                alternatives.append(opt)
    else:
        alternatives = list(optimised.options)

    # 6. Collect risks, unknowns, evidence, and human-readable summary
    risks.extend(perish_wait.reasons)
    risks.extend(perish_wait.operational_warnings)
    if best_opt:
        risks.extend(best_opt.warnings)
    if primary_forecast:
        risks.extend(primary_forecast.warnings)
        if primary_forecast.forecast_status == "baseline_only":
            forecast_note = (
                f"Next-day ML forecast did not beat last-price baseline (status: baseline_only); "
                f"latest reported price is from {primary_forecast.last_source_report_date}."
            )
        elif primary_forecast.forecast_status == "unavailable":
            forecast_note = "Next-day forecast is unavailable due to sparse/stale history."
        else:
            forecast_note = (
                f"Next-day price estimate ({primary_forecast.forecast_status}): "
                f"₹{primary_forecast.prediction_p50}/kg."
            )
    else:
        forecast_note = "Next-day forecast unavailable."

    unknowns.extend(perish_wait.unknowns)
    if best_opt and best_opt.breakdown and best_opt.breakdown.unknown_costs:
        unknowns.append(
            "Unverified deductions not set to zero: "
            + ", ".join(best_opt.breakdown.unknown_costs)
            + "."
        )
    for uc in req.unknown_costs:
        if uc:
            unknowns.append(f"Farmer marked cost unknown: {uc}.")

    summary, next_action = _build_localised_summary(
        language=req.language,
        best=best_opt,
        perish_wait_risk=perish_wait.risk_band,
        forecast_note=forecast_note,
    )

    evidence = {
        "source_name": "data.gov.in / AGMARKNET",
        "price_unit": "Rs/Quintal",
        "display_unit": "Rs/kg",
        "report_dates": {
            f.market_id: str(f.last_source_report_date) if f.last_source_report_date else None
            for f in forecasts
        },
        "forecast_statuses": {f.market_id: f.forecast_status for f in forecasts},
        "model_names": sorted({f.model_name for f in forecasts}),
        "nhb_reference_url": perish_wait.reference_guidance.source_url,
    }

    ripening_1 = predict_ripening_wait_risk(
        RipeningRiskRequest(
            market_id=primary_mid,
            maturity_stage=req.maturity_stage,
            wait_days=1,
            storage_available=req.storage_available,
            storage_temp_c=req.storage_temp_c,
            storage_temp_verified=req.storage_temp_verified,
            handling_condition=req.handling_condition,
            language=req.language,
        )
    )
    ripening_2 = predict_ripening_wait_risk(
        RipeningRiskRequest(
            market_id=primary_mid,
            maturity_stage=req.maturity_stage,
            wait_days=2,
            storage_available=req.storage_available,
            storage_temp_c=req.storage_temp_c,
            storage_temp_verified=req.storage_temp_verified,
            handling_condition=req.handling_condition,
            language=req.language,
        )
    )

    result = RecommendationResponse(
        request_id=req_id,
        summary=summary,
        recommended_option=best_opt,
        alternatives=alternatives,
        forecasts=forecasts,
        perishability_sell_now=perish_now,
        perishability_wait_1_day=perish_wait,
        ripening_tomorrow=ripening_1.model_dump(),
        ripening_day_after=ripening_2.model_dump(),
        evidence=evidence,
        calculation_breakdown=best_opt.breakdown if best_opt else None,
        risks=_dedupe_preserve(risks),
        unknowns=_dedupe_preserve(unknowns),
        farmer_next_action=next_action,
        approval_required=True,
        agent_explanation_source="deterministic_template",
    )

    summary_final, next_final, used_lyzr = _optional_lyzr_paraphrase(req, result)
    if used_lyzr:
        result.summary = summary_final
        result.farmer_next_action = next_final
        result.agent_explanation_source = "lyzr_manager_agent"
    return result


def parse_voice_webhook_payload(
    raw_payload: dict[str, Any],
    *,
    alias_path: Path = DEFAULT_ALIAS_PATH,
) -> RecommendationRequest:
    """Normalize LiveKit Structured Data Collection or flat JSON into RecommendationRequest."""
    # LiveKit may send fields top-level or nested under data / collected_data / fields
    fields: dict[str, Any] = dict(raw_payload)
    for nested_key in ("collected_data", "data", "fields", "metadata"):
        nested = raw_payload.get(nested_key)
        if isinstance(nested, dict):
            fields.update(nested)

    raw_market = str(fields.get("market_id") or "KOLAR_APMC").strip()
    canon_market = _canonicalize_market(raw_market, alias_path=alias_path)

    raw_qty = fields.get("quantity_kg", 2000)
    try:
        qty_kg = float(raw_qty)
        if qty_kg <= 0:
            qty_kg = 2000.0
    except (TypeError, ValueError):
        qty_kg = 2000.0

    raw_urgency = str(fields.get("cash_urgency") or "tomorrow").strip().lower()
    if raw_urgency not in {"today", "tomorrow", "flexible"}:
        raw_urgency = "tomorrow"

    raw_storage = fields.get("storage_available", False)
    if isinstance(raw_storage, str):
        storage_available = raw_storage.strip().lower() in {"true", "yes", "1", "available"}
    else:
        storage_available = bool(raw_storage)

    raw_transport = fields.get("transport_cost_rs")
    transport_quotes: list[TransportQuoteInput] = []
    if raw_transport is not None and str(raw_transport).strip() != "":
        try:
            amt = float(raw_transport)
            if amt >= 0:
                transport_quotes.append(
                    TransportQuoteInput(
                        market_id=canon_market,
                        amount_rs=amt,
                        source="farmer_quote",
                    )
                )
        except (TypeError, ValueError):
            pass

    if not transport_quotes:
        transport_quotes.append(
            TransportQuoteInput(market_id=canon_market, amount_rs=None, source="unknown")
        )
    for m_default in PILOT_DEFAULT_MARKETS:
        if m_default != canon_market:
            transport_quotes.append(
                TransportQuoteInput(market_id=m_default, amount_rs=None, source="unknown")
            )

    lang_raw = str(fields.get("language") or "en").strip().lower()
    language = lang_raw if lang_raw in {"en", "kn", "hi"} else "en"

    maturity_raw = str(fields.get("maturity_stage") or "unknown").strip().lower()
    if maturity_raw not in {"mature_green", "turning", "firm_ripe", "overripe", "unknown"}:
        maturity_raw = "unknown"

    def _opt_nonneg(key: str) -> float | None:
        raw_v = fields.get(key)
        if raw_v is None or str(raw_v).strip() == "":
            return None
        try:
            val = float(raw_v)
            return val if val >= 0 else None
        except (TypeError, ValueError):
            return None

    loading_rs = _opt_nonneg("loading_unloading_rs") or _opt_nonneg("handling_fees_rs")
    market_fee_val = _opt_nonneg("market_fee_rs")
    other_costs_val = _opt_nonneg("other_known_costs_rs") or _opt_nonneg("other_charges_rs")
    comm_rate_val = _opt_nonneg("commission_rate")
    if comm_rate_val is None:
        comm_pct = _opt_nonneg("commission_pct")
        if comm_pct is not None and comm_pct <= 100.0:
            comm_rate_val = comm_pct / 100.0

    return RecommendationRequest(
        request_id=str(fields.get("request_id") or f"voice_{uuid.uuid4().hex[:8]}"),
        district=str(fields.get("district") or "Kolar"),
        commodity=str(fields.get("commodity") or "Tomato"),
        variety=str(fields.get("variety") or "Tomato"),
        grade=str(fields.get("grade") or "Local"),
        quantity_kg=qty_kg,
        maturity_stage=maturity_raw,  # type: ignore[arg-type]
        cash_urgency=raw_urgency,  # type: ignore[arg-type]
        storage_available=storage_available,
        target_market_id=canon_market,
        transport_quotes=transport_quotes,
        loading_unloading_rs=loading_rs,
        market_fee_rs=market_fee_val,
        commission_rate=comm_rate_val,
        other_known_costs_rs=other_costs_val,
        language=language,  # type: ignore[arg-type]
    )


def handle_voice_webhook(
    raw_payload: dict[str, Any],
    df: pd.DataFrame,
    settings: Settings,
    *,
    model_bundle_path: Path = DEFAULT_MODEL_BUNDLE_PATH,
    alias_path: Path = DEFAULT_ALIAS_PATH,
) -> VoiceWebhookResponse:
    """Parse voice data-collection payload and produce recommendation + spoken reply."""
    parsed = parse_voice_webhook_payload(raw_payload, alias_path=alias_path)
    rec = build_recommendation(
        parsed,
        df,
        settings,
        model_bundle_path=model_bundle_path,
        alias_path=alias_path,
    )
    return VoiceWebhookResponse(
        parsed_request=parsed,
        voice_reply=rec.summary,
        recommendation=rec,
    )
