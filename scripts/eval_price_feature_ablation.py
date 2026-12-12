"""Ablation: do CEDA arrivals / Open-Meteo weather features improve the D+1 price forecast?

Compares, on the exact held-out test rows used by backend.app.ml.train:
  persistence (modal_t)  |  level model (v1)  |  delta model (v2)  |  delta + arrivals  |
  delta + weather        |  delta + arrivals + weather
Run:  python scripts/eval_price_feature_ablation.py
"""

from __future__ import annotations

import sys
import warnings
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import numpy as np
import pandas as pd

from backend.app.ml import train as T

warnings.filterwarnings("ignore")

BASE_NUM = tuple(T.NUMERIC_FEATURES)
ARR_COLS = ["arr_t", "arr_ratio_7", "arr_ratio_30", "arr_chg_1obs"]
WX_COLS = ["At_temp", "At_humidity", "At_rainfall", "rain_3d"]


def _arrivals_table() -> pd.DataFrame:
    arr = pd.read_parquet(PROJECT_ROOT / "data" / "processed" / "market_arrivals_ceda.parquet")
    arr = arr[["report_date", "canonical_market_id", "arrivals_quantity"]].copy()
    arr["report_date"] = pd.to_datetime(arr["report_date"]).astype("datetime64[ns]")
    arr = (
        arr.groupby(["canonical_market_id", "report_date"], as_index=False)["arrivals_quantity"]
        .sum()
        .sort_values(["canonical_market_id", "report_date"])
    )
    g = arr.groupby("canonical_market_id")["arrivals_quantity"]
    arr["arr_t"] = arr["arrivals_quantity"]
    arr["arr_ratio_7"] = arr["arr_t"] / g.transform(lambda s: s.rolling(7, min_periods=1).mean())
    arr["arr_ratio_30"] = arr["arr_t"] / g.transform(lambda s: s.rolling(30, min_periods=1).mean())
    arr["arr_chg_1obs"] = g.diff() / g.shift(1)
    return arr[["canonical_market_id", "report_date", *ARR_COLS]].rename(columns={"canonical_market_id": "_canon"})


def _enrich(df: pd.DataFrame, arr: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["report_date"] = pd.to_datetime(out["report_date"]).astype("datetime64[ns]")
    # price rows use several spellings per market; market_group + "_APMC" is the arrivals key
    out["_canon"] = out["market_group"].astype(str) + "_APMC"
    out = out.merge(arr, on=["_canon", "report_date"], how="left")
    out["rain_3d"] = out[["At_rainfall", "At-1_rainfall", "At-2_rainfall"]].sum(axis=1, min_count=1)
    return out


def _fit_predict(train_df, test_df, numeric, delta: bool) -> np.ndarray:
    T.NUMERIC_FEATURES = tuple(numeric)
    T.ALL_FEATURE_COLS = T.CATEGORICAL_FEATURES + T.NUMERIC_FEATURES
    y = (train_df["target_y"] - train_df["modal_t"]).to_numpy() if delta else train_df["target_y"].to_numpy()
    model = T._build_hgbr_pipeline(loss="absolute_error", max_iter=150, learning_rate=0.04, max_depth=5)
    model.fit(T._prepare_X(train_df), y)
    pred = model.predict(T._prepare_X(test_df))
    base = test_df["modal_t"].to_numpy()
    return np.maximum(0.0, base + pred if delta else pred)


def main() -> None:
    feats = pd.read_parquet(PROJECT_ROOT / "data" / "processed" / "market_price_features.parquet")
    train_df, val_df, test_df, _ = T.global_chronological_split(feats)
    arr = _arrivals_table()
    train_val = _enrich(pd.concat([train_df, val_df], ignore_index=True), arr)
    test = _enrich(test_df, arr)
    y = test["target_y"].to_numpy()

    results = {"persistence (modal_t)": (np.mean(np.abs(y - test["modal_t"].to_numpy())), 0.0)}
    for name, cols, delta in [
        ("level model (v1)", BASE_NUM, False),
        ("delta model (v2)", BASE_NUM, True),
        ("delta + arrivals", BASE_NUM + tuple(ARR_COLS), True),
        ("delta + weather", BASE_NUM + tuple(WX_COLS), True),
        ("delta + arrivals + weather", BASE_NUM + tuple(ARR_COLS) + tuple(WX_COLS), True),
    ]:
        p = _fit_predict(train_val, test, cols, delta)
        results[name] = (float(np.mean(np.abs(y - p))), float(np.mean(p - y)))

    print(f"Held-out test rows: {len(test):,}   (arrivals join coverage: {test['arr_t'].notna().mean():.0%})\n")
    print(f"{'method':<30}{'MAE Rs/kg':>11}{'bias':>9}")
    for k, (m, b) in results.items():
        print(f"{k:<30}{m:>11.4f}{b:>+9.3f}")


if __name__ == "__main__":
    main()
