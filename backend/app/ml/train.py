"""Day 7-8 forecasting training, baseline comparison, and model card generation.

Implements Section 5.3-5.6 of the FasalMitra AI playbook:
- Global chronological 70/15/15 train/validation/test split by report_date.
- Expanding-window rolling-origin validation on train+val.
- Baseline A (last observation modal_t) and Baseline B (trailing 7-obs median).
- Candidate model: HistGradientBoostingRegressor (MAE + q10/q50/q90 quantiles),
  used cleanly because catboost/lightgbm binaries are unavailable in this runtime.
- Strict gate: ML model is selected ONLY if its test MAE beats BOTH baselines.
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OrdinalEncoder

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_FEATURES_PATH = PROJECT_ROOT / "data" / "processed" / "market_price_features.parquet"
DEFAULT_MODELS_DIR = PROJECT_ROOT / "models"
DEFAULT_DOCS_DIR = PROJECT_ROOT / "docs"
IST = ZoneInfo("Asia/Kolkata")

MODEL_VERSION = "hgbr_delta_mae_v2"

# v2: the models predict the CHANGE from today's modal price (target_y - modal_t) instead of the
# price level. Daily mandi prices are close to a random walk, so a level model wastes capacity
# re-learning "tomorrow ~ today" and ended up biased (-1.06 Rs/kg in v1). Predicting the delta
# makes persistence the starting point; the model only has to learn the correction.
TARGET_MODE = "delta"

# The ML candidate must beat the best baseline by at least this relative margin before it is
# shipped. A 0.2% MAE edge on ~4.7k autocorrelated rows is noise, not evidence.
GATE_MIN_RELATIVE_IMPROVEMENT = 0.01

CATEGORICAL_FEATURES: tuple[str, ...] = (
    "market_id",
    "market_group",
    "variety",
    "grade",
)

NUMERIC_FEATURES: tuple[str, ...] = (
    "modal_t",
    "min_t",
    "max_t",
    "spread_t",
    "spread_pct_t",
    "modal_t_minus_1",
    "modal_t_minus_2",
    "modal_t_minus_3",
    "modal_t_minus_7",
    "modal_t_minus_14",
    "has_lag_1",
    "has_lag_2",
    "has_lag_3",
    "has_lag_7",
    "has_lag_14",
    "days_since_prev_report",
    "price_change_1obs",
    "price_pct_change_1obs",
    "price_change_1d",
    "price_pct_change_1d",
    "rolling_mean_3",
    "rolling_median_3",
    "rolling_std_3",
    "rolling_mean_7",
    "rolling_median_7",
    "rolling_min_7",
    "rolling_max_7",
    "rolling_std_7",
    "rolling_mean_14",
    "rolling_median_14",
    "rolling_std_14",
    "rolling_mean_30",
    "rolling_std_30",
    "rolling_mean_90",
    "regime_ratio_30",
    "regime_ratio_90",
    "zscore_30",
    "target_month",
    "target_day_of_week",
    "target_month_sin",
    "target_month_cos",
    "target_dow_sin",
    "target_dow_cos",
    "obs_count_in_series_to_date",
    "reporting_density_30d",
)

ALL_FEATURE_COLS: tuple[str, ...] = CATEGORICAL_FEATURES + NUMERIC_FEATURES


def compute_regression_metrics(
    y_true: np.ndarray,
    y_pred: np.ndarray,
) -> dict[str, float | int | None]:
    """Compute MAE, WAPE (%), sMAPE (%), and signed bias (mean(pred - true))."""
    n = int(len(y_true))
    if n == 0:
        return {
            "count": 0,
            "mae_rs_per_kg": None,
            "wape_pct": None,
            "smape_pct": None,
            "signed_bias_rs_per_kg": None,
        }
    err = y_pred - y_true
    abs_err = np.abs(err)
    mae = float(np.mean(abs_err))
    bias = float(np.mean(err))
    denom_sum = float(np.sum(np.abs(y_true)))
    wape = (float(np.sum(abs_err)) / denom_sum * 100.0) if denom_sum > 0 else None
    smape_denom = np.abs(y_true) + np.abs(y_pred)
    valid_smape = smape_denom > 0
    smape = (
        float(np.mean(2.0 * abs_err[valid_smape] / smape_denom[valid_smape]) * 100.0)
        if np.any(valid_smape)
        else None
    )
    return {
        "count": n,
        "mae_rs_per_kg": round(mae, 4),
        "wape_pct": round(wape, 2) if wape is not None else None,
        "smape_pct": round(smape, 2) if smape is not None else None,
        "signed_bias_rs_per_kg": round(bias, 4),
    }


def global_chronological_split(
    labelled_df: pd.DataFrame,
    *,
    train_frac: float = 0.70,
    val_frac: float = 0.15,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, str]]:
    """Split labelled dataset using common calendar date cutoffs across all markets."""
    work = labelled_df.copy()
    work["report_date"] = pd.to_datetime(work["report_date"], errors="coerce")
    work = work[work["has_target_t_plus_1"] & work["target_y"].notna()].copy()
    work = work.sort_values(["report_date", "market_id", "variety", "grade"]).reset_index(drop=True)

    n = len(work)
    if n < 20:
        raise ValueError(f"Insufficient labelled rows for chronological split: {n}")

    val_cutoff = work.iloc[int(n * train_frac)]["report_date"]
    test_cutoff = work.iloc[int(n * (train_frac + val_frac))]["report_date"]

    train_df = work[work["report_date"] < val_cutoff].copy()
    val_df = work[
        (work["report_date"] >= val_cutoff) & (work["report_date"] < test_cutoff)
    ].copy()
    test_df = work[work["report_date"] >= test_cutoff].copy()

    windows = {
        "train_start": train_df["report_date"].min().strftime("%Y-%m-%d"),
        "train_end": train_df["report_date"].max().strftime("%Y-%m-%d"),
        "val_start": val_df["report_date"].min().strftime("%Y-%m-%d"),
        "val_end": val_df["report_date"].max().strftime("%Y-%m-%d"),
        "test_start": test_df["report_date"].min().strftime("%Y-%m-%d"),
        "test_end": test_df["report_date"].max().strftime("%Y-%m-%d"),
        "val_cutoff_date": val_cutoff.strftime("%Y-%m-%d"),
        "test_cutoff_date": test_cutoff.strftime("%Y-%m-%d"),
    }
    return train_df, val_df, test_df, windows


def _delta_target(df: pd.DataFrame) -> np.ndarray:
    """Regression target: next-day modal price minus today's modal price (Rs/kg)."""
    return (df["target_y"] - df["modal_t"]).to_numpy(dtype=float)


def _prepare_X(df: pd.DataFrame) -> pd.DataFrame:
    X = df[list(ALL_FEATURE_COLS)].copy()
    for col in CATEGORICAL_FEATURES:
        X[col] = X[col].astype(str).fillna("UNKNOWN")
    for col in NUMERIC_FEATURES:
        X[col] = pd.to_numeric(X[col], errors="coerce").astype(float)
    return X


def _build_hgbr_pipeline(
    *,
    loss: str,
    quantile: float | None = None,
    max_iter: int = 250,
    learning_rate: float = 0.04,
    max_depth: int = 5,
    min_samples_leaf: int = 30,
    random_state: int = 42,
) -> Pipeline:
    cat_cols = list(CATEGORICAL_FEATURES)
    num_cols = list(NUMERIC_FEATURES)

    preprocessor = ColumnTransformer(
        transformers=[
            (
                "cat",
                OrdinalEncoder(
                    handle_unknown="use_encoded_value",
                    unknown_value=-1,
                    encoded_missing_value=-1,
                ),
                cat_cols,
            ),
            ("num", "passthrough", num_cols),
        ]
    )

    cat_indices = list(range(len(cat_cols)))
    kwargs: dict[str, Any] = {
        "loss": loss,
        "max_iter": max_iter,
        "learning_rate": learning_rate,
        "max_depth": max_depth,
        "min_samples_leaf": min_samples_leaf,
        "categorical_features": cat_indices,
        "early_stopping": False,
        "random_state": random_state,
    }
    if quantile is not None:
        kwargs["quantile"] = quantile

    return Pipeline(
        steps=[
            ("prep", preprocessor),
            ("model", HistGradientBoostingRegressor(**kwargs)),
        ]
    )


def _run_expanding_window_backtest(train_val_df: pd.DataFrame, folds: int = 3) -> list[dict[str, Any]]:
    """Date-based expanding-window backtest inside train+val (Section 5.6)."""
    ordered = train_val_df.sort_values("report_date").reset_index(drop=True)
    dates = sorted(ordered["report_date"].unique())
    if len(dates) < folds + 2:
        return []

    results: list[dict[str, Any]] = []
    start_frac = 0.50
    step = (1.0 - start_frac) / folds
    for k in range(folds):
        cut_idx = int(len(dates) * (start_frac + k * step))
        end_idx = int(len(dates) * min(1.0, start_frac + (k + 1) * step))
        cut_date = dates[cut_idx]
        end_date = dates[end_idx - 1] if end_idx > cut_idx else dates[-1]

        tr = ordered[ordered["report_date"] < cut_date]
        va = ordered[(ordered["report_date"] >= cut_date) & (ordered["report_date"] <= end_date)]
        if len(tr) < 100 or len(va) < 30:
            continue

        model = _build_hgbr_pipeline(loss="absolute_error", max_iter=200)
        model.fit(_prepare_X(tr), _delta_target(tr))
        y_va = va["target_y"].to_numpy(dtype=float)
        pred_ml = np.maximum(0.0, va["modal_t"].to_numpy(dtype=float) + model.predict(_prepare_X(va)))
        pred_last = va["modal_t"].to_numpy(dtype=float)
        pred_med7 = va["rolling_median_7"].to_numpy(dtype=float)

        results.append(
            {
                "fold": k + 1,
                "train_rows": int(len(tr)),
                "val_rows": int(len(va)),
                "val_start": pd.Timestamp(va["report_date"].min()).strftime("%Y-%m-%d"),
                "val_end": pd.Timestamp(va["report_date"].max()).strftime("%Y-%m-%d"),
                "baseline_last_mae": compute_regression_metrics(y_va, pred_last)["mae_rs_per_kg"],
                "baseline_median7_mae": compute_regression_metrics(y_va, pred_med7)["mae_rs_per_kg"],
                "candidate_mae": compute_regression_metrics(y_va, pred_ml)["mae_rs_per_kg"],
            }
        )
    return results


def _evaluate_per_market(
    test_df: pd.DataFrame,
    pred_last: np.ndarray,
    pred_med7: np.ndarray,
    pred_ml: np.ndarray,
    p10: np.ndarray | None,
    p90: np.ndarray | None,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    work = test_df.copy()
    work["_pred_last"] = pred_last
    work["_pred_med7"] = pred_med7
    work["_pred_ml"] = pred_ml
    if p10 is not None and p90 is not None:
        work["_p10"] = p10
        work["_p90"] = p90

    for market_id, grp in work.groupby("market_id", sort=True):
        y = grp["target_y"].to_numpy(dtype=float)
        m_last = compute_regression_metrics(y, grp["_pred_last"].to_numpy(dtype=float))
        m_med7 = compute_regression_metrics(y, grp["_pred_med7"].to_numpy(dtype=float))
        m_ml = compute_regression_metrics(y, grp["_pred_ml"].to_numpy(dtype=float))
        cov = None
        if "_p10" in grp.columns:
            cov = round(
                float(
                    np.mean(
                        (y >= grp["_p10"].to_numpy(dtype=float))
                        & (y <= grp["_p90"].to_numpy(dtype=float))
                    )
                    * 100.0
                ),
                2,
            )
        rows.append(
            {
                "market_id": str(market_id),
                "test_count": int(len(grp)),
                "sufficient_test_volume_ge_15": len(grp) >= 15,
                "baseline_last_mae": m_last["mae_rs_per_kg"],
                "baseline_median7_mae": m_med7["mae_rs_per_kg"],
                "candidate_mae": m_ml["mae_rs_per_kg"],
                "candidate_bias": m_ml["signed_bias_rs_per_kg"],
                "interval_coverage_pct": cov,
            }
        )
    rows.sort(key=lambda r: r["test_count"], reverse=True)
    return rows


def train_and_evaluate(
    *,
    features_path: Path = DEFAULT_FEATURES_PATH,
    models_dir: Path = DEFAULT_MODELS_DIR,
    docs_dir: Path = DEFAULT_DOCS_DIR,
) -> dict[str, Any]:
    """Run Day 7 baselines + Day 8 candidate training and write artifacts."""
    if features_path.suffix == ".parquet":
        try:
            df = pd.read_parquet(features_path)
        except ImportError:
            df = pd.read_csv(features_path.with_suffix(".csv"))
    else:
        df = pd.read_csv(features_path)

    train_df, val_df, test_df, windows = global_chronological_split(df)
    train_val_df = pd.concat([train_df, val_df], ignore_index=True)

    # 1. Day 7 Baselines on exact held-out test rows
    y_val = val_df["target_y"].to_numpy(dtype=float)
    y_test = test_df["target_y"].to_numpy(dtype=float)

    val_last_metrics = compute_regression_metrics(y_val, val_df["modal_t"].to_numpy(dtype=float))
    val_med7_metrics = compute_regression_metrics(
        y_val, val_df["rolling_median_7"].to_numpy(dtype=float)
    )

    test_pred_last = test_df["modal_t"].to_numpy(dtype=float)
    test_pred_med7 = test_df["rolling_median_7"].to_numpy(dtype=float)
    test_pred_med3 = test_df["rolling_median_3"].to_numpy(dtype=float)

    test_last_metrics = compute_regression_metrics(y_test, test_pred_last)
    test_med7_metrics = compute_regression_metrics(y_test, test_pred_med7)
    test_med3_metrics = compute_regression_metrics(y_test, test_pred_med3)

    best_baseline_name = (
        "baseline_last_observation"
        if test_last_metrics["mae_rs_per_kg"] <= test_med7_metrics["mae_rs_per_kg"]
        else "baseline_trailing_median_7"
    )
    best_baseline_mae = min(
        float(test_last_metrics["mae_rs_per_kg"]),
        float(test_med7_metrics["mae_rs_per_kg"]),
    )

    models_dir.mkdir(parents=True, exist_ok=True)
    docs_dir.mkdir(parents=True, exist_ok=True)

    baseline_payload = {
        "generated_at": dt.datetime.now(tz=IST).isoformat(timespec="seconds"),
        "target": "modal_price_rs_per_kg at report_date = t + 1 calendar day",
        "split_windows": windows,
        "counts": {
            "total_rows": int(len(df)),
            "labelled_rows": int(len(train_df) + len(val_df) + len(test_df)),
            "unlabelled_rows_missing_t_plus_1": int(len(df) - (len(train_df) + len(val_df) + len(test_df))),
            "train_count": int(len(train_df)),
            "val_count": int(len(val_df)),
            "test_count": int(len(test_df)),
        },
        "validation": {
            "baseline_last_observation": val_last_metrics,
            "baseline_trailing_median_7": val_med7_metrics,
        },
        "test": {
            "baseline_last_observation": test_last_metrics,
            "baseline_trailing_median_7": test_med7_metrics,
            "baseline_trailing_median_3": test_med3_metrics,
        },
        "best_baseline": {
            "name": best_baseline_name,
            "test_mae_rs_per_kg": best_baseline_mae,
        },
    }
    (models_dir / "baseline_metrics.json").write_text(
        json.dumps(baseline_payload, indent=2), encoding="utf-8"
    )

    # 2. Tune conservative max_iter on validation set (never touching test!)
    X_train = _prepare_X(train_df)
    y_train = _delta_target(train_df)
    X_val = _prepare_X(val_df)
    val_modal_t = val_df["modal_t"].to_numpy(dtype=float)

    best_iter = 150
    best_val_mae = float("inf")
    for n_iter in (80, 150, 250):
        cand = _build_hgbr_pipeline(loss="absolute_error", max_iter=n_iter, learning_rate=0.04, max_depth=5)
        cand.fit(X_train, y_train)
        val_mae = float(np.mean(np.abs(y_val - np.maximum(0.0, val_modal_t + cand.predict(X_val)))))
        if val_mae < best_val_mae:
            best_val_mae = val_mae
            best_iter = n_iter

    backtest_folds = _run_expanding_window_backtest(train_val_df, folds=3)

    # Fit final candidate on train+val (strictly before test_cutoff_date)
    X_train_val = _prepare_X(train_val_df)
    y_train_val = _delta_target(train_val_df)
    X_test = _prepare_X(test_df)
    test_modal_t = test_df["modal_t"].to_numpy(dtype=float)

    point_model = _build_hgbr_pipeline(
        loss="absolute_error", max_iter=best_iter, learning_rate=0.04, max_depth=5
    )
    point_model.fit(X_train_val, y_train_val)
    test_pred_ml = np.maximum(0.0, test_modal_t + point_model.predict(X_test))
    test_ml_metrics = compute_regression_metrics(y_test, test_pred_ml)

    # Train quantile models q10, q50, q90 on train_val for prediction intervals
    q10_model = _build_hgbr_pipeline(loss="quantile", quantile=0.10, max_iter=best_iter, learning_rate=0.04, max_depth=5)
    q50_model = _build_hgbr_pipeline(loss="quantile", quantile=0.50, max_iter=best_iter, learning_rate=0.04, max_depth=5)
    q90_model = _build_hgbr_pipeline(loss="quantile", quantile=0.90, max_iter=best_iter, learning_rate=0.04, max_depth=5)
    q10_model.fit(X_train_val, y_train_val)
    q50_model.fit(X_train_val, y_train_val)
    q90_model.fit(X_train_val, y_train_val)

    pred_p10 = np.maximum(0.0, test_modal_t + q10_model.predict(X_test))
    pred_p50 = np.maximum(0.0, test_modal_t + q50_model.predict(X_test))
    pred_p90 = np.maximum(pred_p10, test_modal_t + q90_model.predict(X_test))
    # Enforce monotonic p10 <= p50 <= p90
    pred_p10 = np.minimum(pred_p10, test_pred_ml)
    pred_p90 = np.maximum(pred_p90, test_pred_ml)

    test_interval_coverage = round(
        float(np.mean((y_test >= pred_p10) & (y_test <= pred_p90)) * 100.0), 2
    )

    # Empirical residual band from validation predictions as baseline fallback interval
    val_point_model = _build_hgbr_pipeline(
        loss="absolute_error", max_iter=best_iter, learning_rate=0.04, max_depth=5
    )
    val_point_model.fit(X_train, y_train)
    val_residuals_last = y_val - val_df["modal_t"].to_numpy(dtype=float)
    baseline_q10_resid = float(np.quantile(val_residuals_last, 0.10))
    baseline_q90_resid = float(np.quantile(val_residuals_last, 0.90))

    # Strict Day 8 selection gate
    ml_mae = float(test_ml_metrics["mae_rs_per_kg"])
    required_mae = best_baseline_mae * (1.0 - GATE_MIN_RELATIVE_IMPROVEMENT)
    beats_both_baselines = ml_mae < required_mae and len(train_val_df) >= 180
    selected_status = "accepted" if beats_both_baselines else "baseline_only"
    selected_method = MODEL_VERSION if beats_both_baselines else best_baseline_name
    selection_reason = (
        f"Candidate {MODEL_VERSION} achieved test MAE {ml_mae:.4f} Rs/kg, beating "
        f"{best_baseline_name} ({best_baseline_mae:.4f} Rs/kg) by more than the "
        f"{GATE_MIN_RELATIVE_IMPROVEMENT:.0%} gate margin on {len(test_df):,} held-out test rows."
        if beats_both_baselines
        else f"Candidate {MODEL_VERSION} test MAE ({ml_mae:.4f} Rs/kg) did not beat "
        f"{best_baseline_name} ({best_baseline_mae:.4f} Rs/kg) by the required {GATE_MIN_RELATIVE_IMPROVEMENT:.0%} "
        f"margin (needs < {required_mae:.4f}); shipping {best_baseline_name} per Day 8 gate."
    )

    per_market = _evaluate_per_market(
        test_df, test_pred_last, test_pred_med7, test_pred_ml, pred_p10, pred_p90
    )

    # Large error inspection (top 5 worst test errors)
    err_df = test_df[["report_date", "market_id", "variety", "grade", "modal_t", "target_y"]].copy()
    err_df["pred_ml"] = np.round(test_pred_ml, 2)
    err_df["pred_last"] = np.round(test_pred_last, 2)
    err_df["abs_err_ml"] = np.abs(err_df["target_y"] - err_df["pred_ml"])
    top_errors = []
    for _, er in err_df.sort_values("abs_err_ml", ascending=False).head(5).iterrows():
        top_errors.append(
            {
                "report_date": pd.Timestamp(er["report_date"]).strftime("%Y-%m-%d"),
                "market_id": str(er["market_id"]),
                "variety": str(er["variety"]),
                "grade": str(er["grade"]),
                "modal_t_kg": float(er["modal_t"]),
                "actual_target_y_kg": float(er["target_y"]),
                "pred_ml_kg": float(er["pred_ml"]),
                "abs_error_kg": round(float(er["abs_err_ml"]), 2),
            }
        )

    bundle = {
        "model_version": MODEL_VERSION,
        "target_mode": TARGET_MODE,
        "selected_status": selected_status,
        "selected_method": selected_method,
        "feature_cols": list(ALL_FEATURE_COLS),
        "categorical_cols": list(CATEGORICAL_FEATURES),
        "numeric_cols": list(NUMERIC_FEATURES),
        "point_model": point_model,
        "q10_model": q10_model,
        "q50_model": q50_model,
        "q90_model": q90_model,
        "baseline_q10_resid": baseline_q10_resid,
        "baseline_q90_resid": baseline_q90_resid,
        "baseline_mae_rs_per_kg": best_baseline_mae,
        "model_mae_rs_per_kg": ml_mae,
        "test_sample_count": int(len(test_df)),
        "per_market_test_counts": {r["market_id"]: r["test_count"] for r in per_market},
        "training_cutoff_date": windows["test_cutoff_date"],
    }
    joblib.dump(bundle, models_dir / "forecast_model.joblib")

    model_card = {
        "model_version": MODEL_VERSION,
        "generated_at": dt.datetime.now(tz=IST).isoformat(timespec="seconds"),
        "target": "modal_price_rs_per_kg at report_date = t + 1 calendar day",
        "algorithm": "scikit-learn HistGradientBoostingRegressor (fallback for CatBoost/LightGBM)",
        "target_mode": f"{TARGET_MODE}: model predicts (modal_t+1 - modal_t); reported predictions are modal_t + delta",
        "gate_min_relative_improvement": GATE_MIN_RELATIVE_IMPROVEMENT,
        "selected_status": selected_status,
        "selected_method": selected_method,
        "selection_reason": selection_reason,
        "features": list(ALL_FEATURE_COLS),
        "split_windows": windows,
        "counts": baseline_payload["counts"],
        "expanding_window_backtest": backtest_folds,
        "test_metrics": {
            "baseline_last_observation": test_last_metrics,
            "baseline_trailing_median_7": test_med7_metrics,
            "baseline_trailing_median_3": test_med3_metrics,
            "candidate_ml": test_ml_metrics,
            "quantile_interval_80_coverage_pct": test_interval_coverage,
        },
        "per_market_metrics": per_market,
        "largest_test_errors": top_errors,
        "limitations": [
            "Only predicts next calendar day (t+1) when a real observation exists; irregular series return forecast_status='unavailable'.",
            "Wholesale APMC modal prices are not guaranteed farm-gate sale prices.",
            "Markets with fewer than 15 held-out test samples do not receive market-specific accuracy claims.",
            "Arrivals quantity is unavailable in the OGD price dataset; sudden supply shocks cause large single-day jumps.",
            "CEDA arrivals and Open-Meteo weather were tested as extra features (scripts/eval_price_feature_ablation.py) and did not beat persistence on the held-out window, so they are not used.",
            "The same physical market appears under several market_id spellings (e.g. KOLAR / KOLAR_APMC), which splits its price history into separate series.",
        ],
    }
    (models_dir / "model_card.json").write_text(
        json.dumps(model_card, indent=2), encoding="utf-8"
    )

    # Human-readable docs/model_card.md
    md_lines = [
        "# FasalMitra AI — Model Card (D+1 Tomato Modal Price)",
        "",
        f"- **Candidate Model:** `{MODEL_VERSION}` (`scikit-learn HistGradientBoostingRegressor`, used per Day 8 fallback because `catboost`/`lightgbm` are not installed)",
        f"- **Selected Status:** **`{selected_status}`** → Selected method: **`{selected_method}`**",
        f"- **Decision Reason:** {selection_reason}",
        f"- **Target:** Next calendar-day (`t+1`) `modal_price_rs_per_kg` (strictly same `market_id × variety × grade` series); the model is trained on the *change* from today's price and reported as `modal_t + delta`",
        f"- **Ship gate:** candidate must beat the best baseline by ≥ {GATE_MIN_RELATIVE_IMPROVEMENT:.0%} MAE",
        "",
        "## Chronological 70 / 15 / 15 Split",
        f"- **Train:** `{windows['train_start']}` → `{windows['train_end']}` (`{baseline_payload['counts']['train_count']:,}` rows)",
        f"- **Validation:** `{windows['val_start']}` → `{windows['val_end']}` (`{baseline_payload['counts']['val_count']:,}` rows)",
        f"- **Untouched Test:** `{windows['test_start']}` → `{windows['test_end']}` (`{baseline_payload['counts']['test_count']:,}` rows)",
        f"- **Unlabelled rows skipped (no real t+1):** `{baseline_payload['counts']['unlabelled_rows_missing_t_plus_1']:,}`",
        "",
        "## Held-Out Test Comparison (Exact Same Test Rows)",
        "",
        "| Method | MAE (₹/kg) | WAPE (%) | sMAPE (%) | Signed Bias (₹/kg) |",
        "|---|---:|---:|---:|---:|",
        f"| Baseline A (`modal_t`) | {test_last_metrics['mae_rs_per_kg']:.4f} | {test_last_metrics['wape_pct']}% | {test_last_metrics['smape_pct']}% | {test_last_metrics['signed_bias_rs_per_kg']:+.4f} |",
        f"| Baseline B (`rolling_median_7`) | {test_med7_metrics['mae_rs_per_kg']:.4f} | {test_med7_metrics['wape_pct']}% | {test_med7_metrics['smape_pct']}% | {test_med7_metrics['signed_bias_rs_per_kg']:+.4f} |",
        f"| Candidate (`{MODEL_VERSION}`) | {test_ml_metrics['mae_rs_per_kg']:.4f} | {test_ml_metrics['wape_pct']}% | {test_ml_metrics['smape_pct']}% | {test_ml_metrics['signed_bias_rs_per_kg']:+.4f} |",
        "",
        f"- **80% Quantile Interval (`q10–q90`) Empirical Coverage on Test:** `{test_interval_coverage}%`",
        "",
        "## Per-Market Test Results",
        "",
        "| Market ID | Test Rows | ≥15 Gate | Last-Obs MAE | Median-7 MAE | Candidate MAE | Coverage (%) |",
        "|---|---:|:---:|---:|---:|---:|---:|",
    ]
    for pm in per_market:
        cov_str = f"{pm['interval_coverage_pct']}%" if pm["interval_coverage_pct"] is not None else "—"
        md_lines.append(
            f"| `{pm['market_id']}` | {pm['test_count']} | {'Yes' if pm['sufficient_test_volume_ge_15'] else 'No'} | "
            f"{pm['baseline_last_mae']:.4f} | {pm['baseline_median7_mae']:.4f} | {pm['candidate_mae']:.4f} | {cov_str} |"
        )
    md_lines.extend(
        [
            "",
            "## Known Limitations",
            *[f"- {lim}" for lim in model_card["limitations"]],
        ]
    )
    (docs_dir / "model_card.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    return model_card
