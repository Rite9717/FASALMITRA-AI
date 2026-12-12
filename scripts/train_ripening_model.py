"""Train a lightweight tomato ripening & wait-risk ML classifier over Kolar weather profiles.

Calibrates a scikit-learn classifier against NHB postharvest temperature/humidity/handling
thresholds over real historical Kolar weather records (2002-2026) from Open-Meteo.
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from zoneinfo import ZoneInfo

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, f1_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

PROJECT_ROOT = Path(__file__).resolve().parent.parent
WEATHER_PARQUET = PROJECT_ROOT / "data" / "processed" / "market_prices_with_weather.parquet"
MODEL_OUT = PROJECT_ROOT / "models" / "ripening_risk_model.joblib"
CARD_OUT = PROJECT_ROOT / "models" / "ripening_model_card.json"
IST = ZoneInfo("Asia/Kolkata")

IDEAL_MAX_TEMP_C: dict[str, float] = {
    "mature_green": 15.0,
    "turning": 13.0,
    "firm_ripe": 10.0,
    "overripe": 10.0,
    "unknown": 13.0,
}

CATEGORICAL_COLS = ["maturity_stage", "handling_condition"]
NUMERIC_COLS = [
    "wait_days",
    "storage_available",
    "effective_temp_c",
    "temp_excess_deg",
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
    if storage_available == 1 and storage_temp_c is not None:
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


def build_training_table(weather_df: pd.DataFrame, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    unique_weather = (
        weather_df[["report_date", "At_temp", "At_humidity", "At_rainfall"]]
        .dropna()
        .drop_duplicates(subset=["report_date"])
        .sort_values("report_date")
        .reset_index(drop=True)
    )
    unique_weather["year"] = pd.to_datetime(unique_weather["report_date"]).dt.year

    stages = ["mature_green", "turning", "firm_ripe", "overripe", "unknown"]
    stage_probs = [0.24, 0.26, 0.28, 0.12, 0.10]
    handlings = ["normal", "bruised", "wet"]
    handling_probs = [0.76, 0.14, 0.10]

    rows: list[dict[str, object]] = []
    for _, wrow in unique_weather.iterrows():
        at_temp = float(wrow["At_temp"])
        at_hum = float(wrow["At_humidity"])
        at_rain = float(wrow["At_rainfall"])
        year = int(wrow["year"])

        # Sample 3 representative lot scenarios per historical weather day
        for _ in range(3):
            stage = str(rng.choice(stages, p=stage_probs))
            wait_days = int(rng.choice([0, 1, 2, 3], p=[0.12, 0.44, 0.34, 0.10]))
            storage_avail = int(rng.choice([0, 1], p=[0.65, 0.35]))
            handling = str(rng.choice(handlings, p=handling_probs))

            if storage_avail == 1 and rng.random() < 0.8:
                storage_temp: float | None = float(np.round(rng.uniform(8.0, 16.5), 1))
                eff_temp = storage_temp
            else:
                storage_temp = None
                eff_temp = at_temp

            ideal_max = IDEAL_MAX_TEMP_C.get(stage, 13.0)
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
                    "year": year,
                    "maturity_stage": stage,
                    "handling_condition": handling,
                    "wait_days": wait_days,
                    "storage_available": storage_avail,
                    "effective_temp_c": round(eff_temp, 2),
                    "temp_excess_deg": round(eff_temp - ideal_max, 2),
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
            (
                "cat",
                OneHotEncoder(handle_unknown="ignore"),
                CATEGORICAL_COLS,
            ),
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

    bundle = {
        "model_version": "rf_ripening_nhb_weather_v1",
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
        "model_version": "rf_ripening_nhb_weather_v1",
        "generated_at": bundle["generated_at"],
        "purpose": "Predict tomato wait-vs-sell-today ripening/spoilage risk using lot state and Open-Meteo weather.",
        "calibration_note": (
            "Trained as an NHB biological threshold surrogate over real historical Kolar Open-Meteo weather "
            "(2002-2026); labels reflect NHB postharvest thermal/moisture thresholds, not observed field rot."
        ),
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
        "features": FEATURE_COLS,
        "classes": list(clf.classes_),
    }
    CARD_OUT.write_text(json.dumps(card, indent=2), encoding="utf-8")
    print(json.dumps(card, indent=2))


if __name__ == "__main__":
    main()
