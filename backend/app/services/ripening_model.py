"""Inference service for the Kolar Tomato Ripening & Wait-vs-Sell-Today ML model."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import joblib
import pandas as pd

from backend.app.schemas.ripening import RipeningRiskRequest, RipeningRiskResponse, Verdict
from backend.app.services.perishability import NHB_TOMATO_GUIDANCE
from backend.app.services.weather_live import fetch_kolar_weather_horizon, holding_window_weather

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_RIPENING_MODEL_PATH = PROJECT_ROOT / "models" / "ripening_risk_model.joblib"

# Single source of truth shared with perishability.py and scripts/train_ripening_model.py.
IDEAL_MAX_TEMP_C: dict[str, float] = {k: float(v["temp_max_c"]) for k, v in NHB_TOMATO_GUIDANCE.items()}
MIN_SAFE_TEMP_C: dict[str, float] = {k: float(v["temp_min_c"]) for k, v in NHB_TOMATO_GUIDANCE.items()}

MARKET_COORDS: dict[str, tuple[float, float]] = {
    "KOLAR_APMC": (13.1367, 78.1292),
    "BANGARPET_APMC": (12.9907, 78.1790),
    "SRINIVASAPUR_APMC": (13.3372, 78.2156),
    "MULBAGAL_APMC": (13.1642, 78.3970),
    "CHINTAMANI_APMC": (13.4005, 78.0596),
}


@lru_cache(maxsize=2)
def _load_ripening_bundle(path_str: str) -> dict[str, object] | None:
    p = Path(path_str)
    if not p.is_file():
        return None
    try:
        return joblib.load(p)
    except Exception:
        return None


def _build_follow_up_questions(req: RipeningRiskRequest) -> list[str]:
    questions: list[str] = []
    if req.maturity_stage == "unknown":
        if req.language == "hi":
            questions.append(
                "Aapke tamatar abhi kaise hain — kya woh kachhe/hare hain, thode laal ho rahe hain, pakke tight hain, ya zyada naram ho gaye hain?"
            )
        elif req.language == "kn":
            questions.append(
                "ನಿಮ್ಮ ಟೊಮೆಟೊ ಈಗ ಹೇಗಿದೆ — ಹಸಿರು-ಪಕ್ವವಾಗಿದೆಯೇ, ಸ್ವಲ್ಪ ಕೆಂಪಾಗಿದೆಯೇ, ಗಟ್ಟಿ ಹಣ್ಣಾಗಿದೆಯೇ, ಅಥವಾ ತುಂಬಾ ಮೆತ್ತಗಾಗಿದೆಯೇ?"
            )
        else:
            questions.append(
                "How ripe are your tomatoes right now — green, turning light pink, firm red, or very soft?"
            )
    if req.storage_available and req.storage_temp_c is None:
        if req.language == "hi":
            questions.append("Jahan aap rakh rahe hain, wahan ka temperature lagbhag kitna thanda hai?")
        elif req.language == "kn":
            questions.append("ನೀವು ಇಡುವ ತಂಪಾದ ಜಾಗದ ತಾಪಮಾನ ಸುಮಾರು ಎಷ್ಟು ಡಿಗ್ರಿ ಇದೆ?")
        else:
            questions.append("What is the approximate temperature (°C) of your cold/shaded storage?")
    return questions


def predict_ripening_wait_risk(
    req: RipeningRiskRequest,
    *,
    model_path: Path = DEFAULT_RIPENING_MODEL_PATH,
) -> RipeningRiskResponse:
    """Fetch live Open-Meteo Kolar weather + run ML classifier for OK_TO_WAIT vs SELL_TODAY."""
    lat, lon = MARKET_COORDS.get(req.market_id.upper(), (13.1367, 78.1292))
    weather_source, forecast_days = fetch_kolar_weather_horizon(latitude=lat, longitude=lon, days=4)
    day_idx = min(max(req.wait_days, 0), len(forecast_days) - 1)
    day_w = forecast_days[day_idx]

    # Features describe the whole holding window D+0..D+wait (identical to training).
    window_wx = holding_window_weather(forecast_days, req.wait_days)
    ambient_temp_c = float(window_wx["ambient_temp_c"])
    ambient_humidity_pct = float(window_wx["ambient_humidity_pct"])
    precip_mm = float(window_wx["precip_mm"])

    use_verified_storage = req.storage_available and req.storage_temp_c is not None
    effective_temp_c = float(req.storage_temp_c) if use_verified_storage else ambient_temp_c
    ideal_max = IDEAL_MAX_TEMP_C.get(req.maturity_stage, 13.0)
    min_safe = MIN_SAFE_TEMP_C.get(req.maturity_stage, 10.0)
    temp_excess = effective_temp_c - ideal_max
    temp_below_min = max(0.0, min_safe - effective_temp_c)

    bundle = _load_ripening_bundle(str(model_path))
    model_version = "fallback_heuristic"
    p_low, p_med, p_high = 0.25, 0.25, 0.50

    if bundle is not None:
        model_version = str(bundle.get("model_version", "rf_ripening_nhb_weather_v1"))
        clf = bundle["pipeline"]
        classes = list(bundle["classes"])  # type: ignore[arg-type]
        X = pd.DataFrame(
            [
                {
                    "maturity_stage": req.maturity_stage,
                    "handling_condition": req.handling_condition,
                    "wait_days": int(req.wait_days),
                    "storage_available": int(req.storage_available),
                    "effective_temp_c": round(effective_temp_c, 2),
                    "temp_excess_deg": round(temp_excess, 2),
                    "temp_below_min_deg": round(temp_below_min, 2),
                    "ambient_temp_c": round(ambient_temp_c, 2),
                    "ambient_humidity_pct": round(ambient_humidity_pct, 2),
                    "precip_mm": round(precip_mm, 2),
                }
            ]
        )
        X = X[list(bundle.get("feature_cols", X.columns))]  # older bundles may lack newer columns
        probs = clf.predict_proba(X)[0]  # type: ignore[attr-defined]
        prob_map = {str(cls_name): float(prob) for cls_name, prob in zip(classes, probs)}
        p_low = prob_map.get("low", 0.0)
        p_med = prob_map.get("medium", 0.0)
        p_high = prob_map.get("high", 0.0)

    # Pick risk band from predicted class probabilities
    if req.wait_days == 0 and req.maturity_stage != "overripe" and req.handling_condition == "normal":
        risk_band = "low"
        verdict: Verdict = "OK_TO_WAIT"
    elif p_high >= max(p_low, p_med):
        risk_band = "high"
        verdict = "SELL_TODAY"
    elif p_med >= p_low:
        risk_band = "medium"
        verdict = "WAIT_WITH_CAUTION"
    else:
        risk_band = "low"
        verdict = "OK_TO_WAIT"

    reasons: list[str] = [
        (
            f"Weather over the {req.wait_days}-day hold to {day_w['date']} ({weather_source}): "
            f"mean {ambient_temp_c:.1f}°C, humidity {ambient_humidity_pct:.0f}%, wettest day {precip_mm:.1f} mm."
        ),
        (
            f"Effective holding temp is {effective_temp_c:.1f}°C vs NHB ideal <= {ideal_max:.0f}°C "
            f"for {req.maturity_stage.replace('_', ' ')} tomatoes."
        ),
    ]
    if use_verified_storage and temp_below_min > 0 and req.wait_days >= 1:
        reasons.append(
            f"Storage at {effective_temp_c:.1f}°C is below the NHB minimum of {min_safe:.0f}°C for "
            f"{req.maturity_stage.replace('_', ' ')} tomatoes (chilling injury risk)."
        )
    if req.wait_days >= 1 and not req.storage_available:
        reasons.append("No cold storage available; ambient temperatures accelerate softening and weight loss.")
    if req.handling_condition in {"bruised", "wet"}:
        reasons.append(f"Handling flagged as '{req.handling_condition}', raising rot risk if held.")

    safe_prob = round(min(1.0, max(0.0, p_low + p_med)), 3)
    high_prob = round(min(1.0, max(0.0, p_high)), 3)
    follow_ups = _build_follow_up_questions(req)

    if req.language == "hi":
        if verdict == "SELL_TODAY":
            spoken = (
                f"{day_w['date']} ke mausam ({ambient_temp_c:.1f}°C) aur tamatar ki sthiti ke hisaab se "
                f"zyada pakne/kharab hone ka khatra ({int(high_prob * 100)}%) hai, isliye aaj bechna behtar rahega."
            )
        elif verdict == "WAIT_WITH_CAUTION":
            spoken = (
                f"Thandi aur chhaon wali jagah mein {req.wait_days} din ruk sakte hain, par thoda risk "
                f"({int(high_prob * 100)}%) hai — chhaon mein rakhein aur kharab daane alag karein."
            )
        else:
            spoken = (
                f"{req.wait_days} din rukna surakshit lag raha hai (surakshit probability {int(safe_prob * 100)}%), "
                f"kyunki thande storage mein tamatar theek rahenge."
            )
    elif req.language == "kn":
        if verdict == "SELL_TODAY":
            spoken = (
                f"{day_w['date']} ಹವಾಮಾನ ({ambient_temp_c:.1f}°C) ಪ್ರಕಾರ ಕಾಯಿದರೆ ಹಾಳಾಗುವ ಅಪಾಯ "
                f"({int(high_prob * 100)}%) ಹೆಚ್ಚು ಇದೆ, ಇಂದೇ ಮಾರಾಟ ಮಾಡುವುದು ಉತ್ತಮ."
            )
        else:
            spoken = (
                f"ತಂಪಾದ ಸಂಗ್ರಹಣೆಯಲ್ಲಿ {req.wait_days} ದಿನ ಕಾಯಲು ಸುರಕ್ಷಿತವಾಗಿದೆ ({int(safe_prob * 100)}%)."
            )
    else:
        if verdict == "SELL_TODAY":
            spoken = (
                f"Based on {day_w['date']} weather ({ambient_temp_c:.1f}°C) and tomato stage, holding raises "
                f"ripening/spoilage risk ({int(high_prob * 100)}%) — selling today is safer."
            )
        elif verdict == "WAIT_WITH_CAUTION":
            spoken = (
                f"Holding {req.wait_days} day(s) is borderline ({int(safe_prob * 100)}% safe); "
                "keep crates shaded and ventilated if you wait."
            )
        else:
            spoken = (
                f"Holding {req.wait_days} day(s) looks safe ({int(safe_prob * 100)}% safe) under verified cooling."
            )

    return RipeningRiskResponse(
        verdict=verdict,
        risk_band=risk_band,
        safe_to_wait_probability=safe_prob,
        high_risk_probability=high_prob,
        model_version=model_version,
        weather_source=weather_source,  # type: ignore[arg-type]
        forecast_date=str(day_w["date"]),
        weather_snapshot=day_w,
        follow_up_questions=follow_ups,
        reasons=reasons,
        spoken_summary=spoken,
        calibration_note=(
            "Surrogate biological classifier calibrated on NHB tomato thresholds over historical Kolar Open-Meteo weather; "
            "live daily forecast via Open-Meteo."
        ),
    )
