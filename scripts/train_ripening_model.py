"""Train the tomato ripening & wait-risk classifier over Kolar weather profiles.

IMPORTANT - what this model is and is not
-----------------------------------------
Labels are produced by the NHB-threshold rule function ``_nhb_calibrator_label`` below, not by
observed rot. The classifier therefore learns *agreement with those rules* (and smooths them
over weather); the reported accuracy/F1 measure rule agreement, not real-world skill.
Replace the labels with logged farmer outcomes as soon as such data exists.

v2 changes
----------
* Chilling-injury lower bound: cold storage *below* the NHB minimum is no longer "low risk"
  (matches ``perishability.py``). Thresholds come from one source of truth, ``NHB_TOMATO_GUIDANCE``.
* Training weather now matches serving weather: the DAY-0..DAY-wait window is aggregated with
  ``holding_window_weather`` (same function inference uses), instead of day-0 weather only.
* Storage temperatures are sampled over 3-18 C so the cold-damage region is represented.
* Weather is averaged across markets per date instead of keeping an arbitrary first row.
"""

from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, f1_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

from backend.app.services.perishability import NHB_TOMATO_GUIDANCE
from backend.app.services.weather_live import holding_window_weather

WEATHER_PARQUET = PROJECT_ROOT / "data" / "processed" / "market_prices_with_weather.parquet"
MODEL_OUT = PROJECT_ROOT / "models" / "ripening_risk_model.joblib"
CARD_OUT = PROJECT_ROOT / "models" / "ripening_model_card.json"
IST = ZoneInfo("Asia/Kolkata")

MODEL_VERSION = "rf_ripening_nhb_weather_v2"

# Single source of truth: the NHB table used by the rule engine.
IDEAL_MAX_TEMP_C: dict[str, float] = {k: float(v["temp_max_c"]) for k, v in NHB_TOMATO_GUIDANCE.items()}
MIN_SAFE_TEMP_C: dict[str, float] = {k: float(v["temp_min_c"]) for k, v in NHB_TOMATO_GUIDANCE.items()}

CATEGORICAL_COLS = ["maturity_stage", "handling_condition"]
NUMERIC_COLS = [
    "wait_days",
    "storage_available",
    "effective_temp_c",
    "temp_excess_deg",
    "temp_below_min_deg",
    "ambient_temp_c",
    "ambient_humidity_pct",
    "precip_mm",
]
FEATURE_COLS = CATEGORICAL_COLS + NUMERIC_COLS


def _nhb_calibrator_label(
    *,
    maturity_stage: str,
    wait_days: int,
    storage_available: int,
    storage_temp_c: float | None,
    handling_condition: str,
    ambient_temp_c: float,
    ambient_humidity_pct: float,
    precip_mm: float,
) -> str:
    if wait_days <= 0:
        if maturity_stage == "overripe" or handling_condition in {"bruised", "wet"}:
            return "medium"
        return "low"

    if maturity_stage == "overripe":
        return "high"

    if handling_condition in {"bruised", "wet"}:
        if wait_days >= 2 or ambient_temp_c >= 22.0 or ambient_humidity_pct >= 85.0 or precip_mm >= 5.0:
            return "high"
        return "medium" if storage_available and storage_temp_c is not None else "high"

    ideal_max = IDEAL_MAX_TEMP_C.get(maturity_stage, 13.0)
    min_safe = MIN_SAFE_TEMP_C.get(maturity_stage, 10.0)
    if storage_available == 1 and storage_temp_c is not None:
        # Too cold: chilling injury / cold damage. Mirrors perishability.assess_perishability.
        if storage_temp_c < min_safe:
            return "high" if (maturity_stage == "firm_ripe" or wait_days > 1) else "medium"
        if storage_temp_c <= ideal_max + 1.5 and (wait_days <= 2 or maturity_stage in {"mature_green", "turning"}):
            return "low"
        if storage_temp_c <= ideal_max + 4.5 and wait_days == 1:
            return "medium"
        return "high"

    # Ambient storage (no verified cooling)
    if maturity_stage == "mature_green":
        if wait_days == 1 and ambient_temp_c <= 25.5 and precip_mm < 5.0:
            return "medium"
        return "high"

    if maturity_stage == "turning":
        if wait_days == 1 and ambient_temp_c <= 22.0 and precip_mm < 3.0:
            return "medium"
        return "high"

    return "high"


def _daily_weather(weather_df: pd.DataFrame) -> pd.DataFrame:
    """One row per calendar date (averaged across markets), indexed by date."""
    w = weather_df[["report_date", "At_temp", "At_humidity", "At_rainfall"]].dropna().copy()
    w["report_date"] = pd.to_datetime(w["report_date"]).dt.normalize()
    return w.groupby("report_date", sort=True).mean(numeric_only=True)


def build_training_table(weather_df: pd.DataFrame, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    daily = _daily_weather(weather_df)
    lookup = {
        ts: {
            "date": str(ts.date()),
            "temp_mean_c": float(r.At_temp),
            "humidity_pct": float(r.At_humidity),
            "precip_mm": float(r.At_rainfall),
        }
        for ts, r in daily.iterrows()
    }

    stages = ["mature_green", "turning", "firm_ripe", "overripe", "unknown"]
    stage_probs = [0.24, 0.26, 0.28, 0.12, 0.10]
    handlings = ["normal", "bruised", "wet"]
    handling_probs = [0.76, 0.14, 0.10]

    rows: list[dict[str, object]] = []
    for ts in daily.index:
        # Sample 3 representative lot scenarios per historical start date
        for _ in range(3):
            stage = str(rng.choice(stages, p=stage_probs))
            wait_days = int(rng.choice([0, 1, 2, 3], p=[0.12, 0.44, 0.34, 0.10]))
            storage_avail = int(rng.choice([0, 1], p=[0.65, 0.35]))
            handling = str(rng.choice(handlings, p=handling_probs))

            # Weather the lot actually experiences: D+0 .. D+wait (same aggregation as serving).
            window_days = [lookup.get(ts + pd.Timedelta(days=k)) for k in range(wait_days + 1)]
            if any(d is None for d in window_days):
                continue  # incomplete window (gap in archive) - skip rather than fabricate
            wx = holding_window_weather(window_days, wait_days)  # type: ignore[arg-type]
            at_temp = wx["ambient_temp_c"]
            at_hum = wx["ambient_humidity_pct"]
            at_rain = wx["precip_mm"]

            if storage_avail == 1 and rng.random() < 0.8:
                storage_temp: float | None = float(np.round(rng.uniform(3.0, 18.0), 1))
                eff_temp = storage_temp
            else:
                storage_temp = None
                eff_temp = at_temp

            ideal_max = IDEAL_MAX_TEMP_C.get(stage, 13.0)
            min_safe = MIN_SAFE_TEMP_C.get(stage, 10.0)
            label = _nhb_calibrator_label(
                maturity_stage=stage,
                wait_days=wait_days,
                storage_available=storage_avail,
                storage_temp_c=storage_temp,
                handling_condition=handling,
                ambient_temp_c=at_temp,
                ambient_humidity_pct=at_hum,
                precip_mm=at_rain,
            )

            rows.append(
                {
                    "year": int(ts.year),
                    "maturity_stage": stage,
                    "handling_condition": handling,
                    "wait_days": wait_days,
                    "storage_available": storage_avail,
                    "effective_temp_c": round(eff_temp, 2),
                    "temp_excess_deg": round(eff_temp - ideal_max, 2),
                    "temp_below_min_deg": round(max(0.0, min_safe - eff_temp), 2),
                    "ambient_temp_c": round(at_temp, 2),
                    "ambient_humidity_pct": round(at_hum, 2),
                    "precip_mm": round(at_rain, 2),
                    "risk_band": label,
                }
            )

    return pd.DataFrame(rows)


def main() -> None:
    if not WEATHER_PARQUET.is_file():
        raise FileNotFoundError(f"Missing weather parquet at {WEATHER_PARQUET}")

    raw_df = pd.read_parquet(WEATHER_PARQUET)
    dataset = build_training_table(raw_df)

    train_df = dataset[dataset["year"] < 2023].copy()
    test_df = dataset[dataset["year"] >= 2023].copy()

    X_train = train_df[FEATURE_COLS]
    y_train = train_df["risk_band"]
    X_test = test_df[FEATURE_COLS]
    y_test = test_df["risk_band"]

    preprocessor = ColumnTransformer(
        transformers=[
            ("cat", OneHotEncoder(handle_unknown="ignore"), CATEGORICAL_COLS),
            ("num", "passthrough", NUMERIC_COLS),
        ]
    )

    clf = Pipeline(
        steps=[
            ("prep", preprocessor),
            (
                "rf",
                RandomForestClassifier(
                    n_estimators=120,
                    max_depth=10,
                    min_samples_leaf=4,
                    random_state=42,
                    n_jobs=-1,
                ),
            ),
        ]
    )
    clf.fit(X_train, y_train)

    y_pred = clf.predict(X_test)
    acc = float(accuracy_score(y_test, y_pred))
    f1 = float(f1_score(y_test, y_pred, average="macro"))

    # Weather sensitivity: how often does the prediction change if weather is replaced by
    # the climatological median? A near-zero value would mean "live weather" is decorative.
    X_neutral = X_test.copy()
    X_neutral["ambient_temp_c"] = float(dataset["ambient_temp_c"].median())
    X_neutral["ambient_humidity_pct"] = float(dataset["ambient_humidity_pct"].median())
    X_neutral["precip_mm"] = 0.0
    no_storage = X_test["storage_available"] == 0
    # Ambient lots hold at ambient temperature, so keep temperature features consistent.
    X_neutral.loc[no_storage, "effective_temp_c"] = X_neutral.loc[no_storage, "ambient_temp_c"]
    X_neutral["temp_excess_deg"] = X_neutral["effective_temp_c"] - X_neutral["maturity_stage"].map(IDEAL_MAX_TEMP_C)
    X_neutral["temp_below_min_deg"] = (
        X_neutral["maturity_stage"].map(MIN_SAFE_TEMP_C) - X_neutral["effective_temp_c"]
    ).clip(lower=0.0)
    weather_flip_rate = float((clf.predict(X_neutral) != y_pred).mean())

    bundle = {
        "model_version": MODEL_VERSION,
        "generated_at": dt.datetime.now(tz=IST).isoformat(timespec="seconds"),
        "pipeline": clf,
        "classes": list(clf.classes_),
        "categorical_cols": CATEGORICAL_COLS,
        "numeric_cols": NUMERIC_COLS,
        "feature_cols": FEATURE_COLS,
    }
    MODEL_OUT.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, MODEL_OUT)

    card = {
        "model_version": MODEL_VERSION,
        "generated_at": bundle["generated_at"],
        "purpose": "Predict tomato wait-vs-sell-today ripening/spoilage risk using lot state and Open-Meteo weather.",
        "calibration_note": (
            "Trained as an NHB biological threshold surrogate over real historical Kolar Open-Meteo weather "
            "(2002-2026); labels reflect NHB postharvest thermal/moisture thresholds, not observed field rot."
        ),
        "label_source": "rule_function_nhb_surrogate",
        "metric_interpretation": (
            "test_metrics measure agreement with the rule-based surrogate labels, NOT real-world accuracy. "
            "Probabilities are not calibrated against observed outcomes."
        ),
        "weather_features": "mean temp / mean humidity / max daily rain over the holding window D+0..D+wait_days",
        "chilling_injury_modelled": True,
        "split": {
            "train_years": "< 2023",
            "test_years": ">= 2023",
            "train_rows": int(len(train_df)),
            "test_rows": int(len(test_df)),
        },
        "test_metrics": {
            "accuracy": round(acc, 4),
            "macro_f1": round(f1, 4),
        },
        "weather_sensitivity": {
            "share_of_test_predictions_changed_when_weather_neutralised": round(weather_flip_rate, 4),
        },
        "class_balance_all_rows": {k: round(float(v), 3) for k, v in dataset["risk_band"].value_counts(normalize=True).items()},
        "features": FEATURE_COLS,
        "classes": list(clf.classes_),
    }
    CARD_OUT.write_text(json.dumps(card, indent=2), encoding="utf-8")
    print(json.dumps(card, indent=2))


if __name__ == "__main__":
    main()
