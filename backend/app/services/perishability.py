"""Day 9 rule-based tomato perishability assessment grounded in NHB guidance.

Never invents numerical spoilage percentages or guaranteed shelf-life days.
"""

from __future__ import annotations

from backend.app.schemas.perishability import (
    MaturityStage,
    NhbReferenceGuidance,
    PerishabilityRequest,
    PerishabilityResponse,
    RiskBand,
)

# Cited qualitative reference bands adapted from NHB Postharvest Handling guidance for tomato.
NHB_TOMATO_GUIDANCE: dict[MaturityStage, dict[str, object]] = {
    "mature_green": {
        "temp_min_c": 13.0,
        "temp_max_c": 15.0,
        "temp_label": "13–15 °C (chilling injury risk below 12 °C)",
        "rh_label": "90–95% RH",
        "notes": "Firmest harvest stage; tolerates short transit better if shaded and unbruised.",
    },
    "turning": {
        "temp_min_c": 10.0,
        "temp_max_c": 13.0,
        "temp_label": "10–13 °C",
        "rh_label": "90–95% RH",
        "notes": "Actively ripening stage; handle gently in shallow crates to limit compression bruising.",
    },
    "firm_ripe": {
        "temp_min_c": 8.0,
        "temp_max_c": 10.0,
        "temp_label": "8–10 °C",
        "rh_label": "90–95% RH",
        "notes": "Ready for market sale; rapid softening if held at ambient heat without verified cooling.",
    },
    "overripe": {
        "temp_min_c": 7.0,
        "temp_max_c": 10.0,
        "temp_label": "7–10 °C (immediate sale/processing preferred)",
        "rh_label": "90–95% RH",
        "notes": "High risk of splitting, leakage, and decay; avoid multi-day holding.",
    },
    "unknown": {
        "temp_min_c": 10.0,
        "temp_max_c": 13.0,
        "temp_label": "Stage-dependent (approx. 8–15 °C per maturity)",
        "rh_label": "90–95% RH",
        "notes": "Maturity stage not recorded; sort ripe vs. mature-green crates before holding.",
    },
}


def assess_perishability(req: PerishabilityRequest) -> PerishabilityResponse:
    """Evaluate qualitative holding risk from maturity stage, wait days, storage, and handling."""
    stage_meta = NHB_TOMATO_GUIDANCE[req.maturity_stage]
    reasons: list[str] = []
    unknowns: list[str] = []
    required_checks: list[str] = []
    operational_warnings: list[str] = []
    risk_band: RiskBand = "low"

    variety_norm = (req.variety or "").strip().lower()
    if not variety_norm or variety_norm in {"unknown", "mixed", "all"}:
        operational_warnings.append(
            "Variety is unknown or mixed; storage behaviour varies across tomato cultivars."
        )

    if req.handling_condition in {"bruised", "wet"}:
        reasons.append(
            f"Tomatoes marked '{req.handling_condition}' are more prone to rapid post-harvest rot."
        )
        required_checks.append("Sort out bruised/wet fruit and dry crates before loading or storage.")

    if req.weather_warning and req.weather_warning.strip():
        operational_warnings.append(
            f"Operational weather caution ({req.weather_warning.strip()}): cover crates during loading and transit."
        )

    if req.wait_days == 0:
        if req.maturity_stage == "overripe" or req.handling_condition in {"bruised", "wet"}:
            risk_band = "medium"
            reasons.append(
                "Selling today avoids multi-day storage loss, though current ripeness/handling warrants prompt sale."
            )
        else:
            risk_band = "low"
            reasons.append("Immediate sale (0 waiting days) minimises post-harvest holding deterioration.")
    else:
        # Waiting >= 1 day
        if req.maturity_stage == "overripe":
            risk_band = "high"
            reasons.append(
                f"Produce is overripe and cannot safely wait {req.wait_days} day(s) without high spoilage risk."
            )
        elif not req.storage_available:
            if req.maturity_stage in {"firm_ripe", "turning", "unknown"}:
                risk_band = "high"
                reasons.append(
                    f"Tomatoes are '{req.maturity_stage.replace('_', ' ')}' with {req.wait_days} waiting day(s) "
                    "and no suitable storage recorded."
                )
            else:
                # mature_green with no verified storage waiting 1+ days still carries elevated risk
                risk_band = "medium" if req.wait_days == 1 else "high"
                reasons.append(
                    f"No cold/cool storage recorded for {req.wait_days}-day hold; ambient heat can speed ripening."
                )
            required_checks.append(
                "Avoid holding without shaded cool space or sell immediately if ambient temperatures are high."
            )
        else:
            # Storage declared
            if not req.storage_temp_verified or req.storage_temp_c is None:
                risk_band = "high" if req.handling_condition in {"bruised", "wet"} else "unknown"
                unknowns.append("Storage declared by farmer, but facility temperature is not verified.")
                reasons.append(
                    "Storage suitability is unknown until facility temperature and tomato acceptance are confirmed."
                )
                required_checks.append(
                    "Confirm actual storage temperature, humidity, and facility intake acceptance with operator."
                )
            else:
                t_min = float(stage_meta["temp_min_c"])
                t_max = float(stage_meta["temp_max_c"])
                if req.storage_temp_c < t_min or req.storage_temp_c > t_max:
                    risk_band = "high" if req.maturity_stage == "firm_ripe" or req.wait_days > 1 else "medium"
                    reasons.append(
                        f"Facility temperature ({req.storage_temp_c:.1f} °C) falls outside NHB reference "
                        f"guidance ({stage_meta['temp_label']}) for {req.maturity_stage.replace('_', ' ')} tomatoes."
                    )
                    required_checks.append("Verify temperature control with facility/agronomy advisor before holding.")
                else:
                    risk_band = "medium" if req.handling_condition in {"bruised", "wet"} else "low"
                    reasons.append(
                        f"Verified storage ({req.storage_temp_c:.1f} °C) aligns with NHB reference range "
                        f"({stage_meta['temp_label']}) for short holding."
                    )

            if req.storage_rh_pct is None:
                unknowns.append("Relative humidity (RH %) of storage facility is not recorded.")

    if req.maturity_stage == "unknown":
        unknowns.append("Tomato maturity stage is unknown; shelf stability cannot be judged precisely.")
        required_checks.append("Check crates for softness/colour before deciding whether to hold.")

    guidance = NhbReferenceGuidance(
        maturity_stage=req.maturity_stage,
        recommended_temp_c=str(stage_meta["temp_label"]),
        recommended_rh_pct=str(stage_meta["rh_label"]),
        handling_notes=str(stage_meta["notes"]),
    )

    return PerishabilityResponse(
        commodity=req.commodity,
        maturity_stage=req.maturity_stage,
        wait_days=req.wait_days,
        risk_band=risk_band,
        reasons=reasons,
        unknowns=unknowns,
        required_checks=required_checks,
        operational_warnings=operational_warnings,
        reference_guidance=guidance,
    )
