"""Causal feature engineering for Kolar tomato price forecasting (Items 1-3).

Implements Section 5.1 and Section 5.2 of the FasalMitra AI playbook:
1. Price autocorrelation & short-term momentum (exact calendar lags, rolling stats).
2. Seasonality & supply-shock regimes (calendar cyclical encodings, trailing 30/90 ratios).
3. Market, variety, and grade identifiers + reporting cadence + strict D+1 target.

All features at prediction time t use strictly information available on or before t.
"""

from __future__ import annotations

import math
import re
from typing import Iterable

import numpy as np
import pandas as pd

SERIES_KEY_COLS: tuple[str, str, str] = ("market_id", "variety", "grade")
CALENDAR_LAGS: tuple[int, ...] = (1, 2, 3, 7, 14)
ROLLING_WINDOWS: tuple[int, ...] = (3, 7, 14)
REGIME_WINDOWS: tuple[int, ...] = (30, 90)


def derive_market_group(market_id: str) -> str:
    """Group legacy and APMC market spellings for optional pooled analysis."""
    cleaned = re.sub(r"_APMC$", "", str(market_id).strip().upper())
    if cleaned in {"MULBAGAL", "MULABAGILU"}:
        return "MULBAGAL"
    return cleaned


def _safe_divide(numerator: pd.Series, denominator: pd.Series) -> pd.Series:
    denom = denominator.where(denominator > 0)
    return numerator / denom


def _deduplicate_series_dates(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series]:
    """Identify conflicting same-(market, variety, grade, date) rows without averaging.

    Returns a sorted frame with one deterministic row per series-date key and a
    boolean Series marking rows that originally had conflicting duplicate dates.
    """
    ordered = df.copy()
    ordered["report_date"] = pd.to_datetime(ordered["report_date"], errors="coerce")
    ordered = ordered.dropna(subset=["report_date", *SERIES_KEY_COLS]).copy()

    sort_cols = [*SERIES_KEY_COLS, "report_date"]
    if "source_row_id" in ordered.columns:
        sort_cols.append("source_row_id")
    ordered = ordered.sort_values(sort_cols).reset_index(drop=True)

    key_cols = [*SERIES_KEY_COLS, "report_date"]
    dup_counts = ordered.groupby(key_cols)["modal_price_rs_per_kg"].transform("size")
    has_conflict = dup_counts > 1

    # Keep the last deterministic row per series-date key while preserving conflict flag.
    keep_mask = ~ordered.duplicated(subset=key_cols, keep="last")
    deduped = ordered.loc[keep_mask].copy().reset_index(drop=True)
    conflict_flag = has_conflict.loc[keep_mask].reset_index(drop=True)
    return deduped, conflict_flag


def _attach_exact_calendar_lags(
    df: pd.DataFrame,
    *,
    lags: Iterable[int] = CALENDAR_LAGS,
) -> pd.DataFrame:
    """Attach exact calendar-day lags and missingness flags per series."""
    out = df.copy()
    # Exclude conflicting duplicate dates from serving as clean lag/target references.
    clean_lookup = out.loc[
        ~out["has_duplicate_key_conflict"],
        [*SERIES_KEY_COLS, "report_date", "modal_price_rs_per_kg"],
    ].copy()

    for lag in lags:
        lag_date_col = f"_lag_date_{lag}"
        val_col = f"modal_t_minus_{lag}"
        flag_col = f"has_lag_{lag}"

        out[lag_date_col] = out["report_date"] - pd.to_timedelta(lag, unit="D")
        lag_ref = clean_lookup.rename(
            columns={
                "report_date": lag_date_col,
                "modal_price_rs_per_kg": val_col,
            }
        )
        out = out.merge(
            lag_ref,
            on=[*SERIES_KEY_COLS, lag_date_col],
            how="left",
            validate="many_to_one",
        )
        out[flag_col] = out[val_col].notna()
        out = out.drop(columns=[lag_date_col])

    return out


def _attach_next_day_target(df: pd.DataFrame) -> pd.DataFrame:
    """Attach D+1 target only when a real same-series record exists at t+1 calendar day."""
    out = df.copy()
    out["target_date"] = out["report_date"] + pd.to_timedelta(1, unit="D")

    clean_targets = out.loc[
        ~out["has_duplicate_key_conflict"],
        [*SERIES_KEY_COLS, "report_date", "modal_price_rs_per_kg"],
    ].rename(
        columns={
            "report_date": "target_date",
            "modal_price_rs_per_kg": "target_y",
        }
    )

    out = out.merge(
        clean_targets,
        on=[*SERIES_KEY_COLS, "target_date"],
        how="left",
        validate="many_to_one",
    )
    out["has_target_t_plus_1"] = out["target_y"].notna()
    return out


def _compute_calendar_reporting_density(dates: pd.Series, window_days: int = 30) -> pd.Series:
    """Count observations in [t - (window_days - 1), t] divided by window_days (causal <= t)."""
    ts_ns = dates.to_numpy(dtype="datetime64[D]").astype("int64")
    left_bounds = ts_ns - (window_days - 1)
    # Since dates are strictly increasing within a deduplicated series, searchsorted is O(n log n).
    left_indices = np.searchsorted(ts_ns, left_bounds, side="left")
    counts = np.arange(len(ts_ns), dtype=float) - left_indices + 1.0
    return pd.Series(counts / float(window_days), index=dates.index)


def build_feature_dataset(raw_or_weather_df: pd.DataFrame) -> pd.DataFrame:
    """Engineer causal price-momentum, seasonality, regime, and market/grade features.

    Input dataframe must contain canonical columns:
    report_date, market_id, variety, grade, min_price_rs_per_kg,
    modal_price_rs_per_kg, max_price_rs_per_kg.
    """
    required_cols = {
        "report_date",
        "market_id",
        "variety",
        "grade",
        "min_price_rs_per_kg",
        "modal_price_rs_per_kg",
        "max_price_rs_per_kg",
    }
    missing = required_cols - set(raw_or_weather_df.columns)
    if missing:
        raise ValueError(f"Missing required columns for feature engineering: {sorted(missing)}")

    df, conflict_flag = _deduplicate_series_dates(raw_or_weather_df)
    df["has_duplicate_key_conflict"] = conflict_flag

    # Item 3: Market, variety & grade identifiers
    df["market_id"] = df["market_id"].astype(str).str.strip()
    df["market_group"] = df["market_id"].map(derive_market_group)
    df["variety"] = df["variety"].astype(str).str.strip()
    df["grade"] = df["grade"].astype(str).str.strip()

    # Item 1a: Current-day price levels and spread (available at cutoff t)
    df["modal_t"] = df["modal_price_rs_per_kg"].astype(float)
    df["min_t"] = df["min_price_rs_per_kg"].astype(float)
    df["max_t"] = df["max_price_rs_per_kg"].astype(float)
    df["spread_t"] = df["max_t"] - df["min_t"]
    df["spread_pct_t"] = _safe_divide(df["spread_t"], df["modal_t"])

    # Item 1b: Exact calendar lags (t-1, t-2, t-3, t-7, t-14) + missingness flags
    df = _attach_exact_calendar_lags(df, lags=CALENDAR_LAGS)

    # Item 1c: Causal sequential change, gaps, and rolling stats within each series
    grouped = df.groupby(list(SERIES_KEY_COLS), sort=False)

    prev_report_date = grouped["report_date"].shift(1)
    prev_obs_modal = grouped["modal_t"].shift(1)

    df["days_since_prev_report"] = (df["report_date"] - prev_report_date).dt.days
    df["price_change_1obs"] = df["modal_t"] - prev_obs_modal
    df["price_pct_change_1obs"] = _safe_divide(df["price_change_1obs"], prev_obs_modal)

    df["price_change_1d"] = df["modal_t"] - df["modal_t_minus_1"]
    df["price_pct_change_1d"] = _safe_divide(df["price_change_1d"], df["modal_t_minus_1"])

    for window in ROLLING_WINDOWS:
        roll = grouped["modal_t"].rolling(window=window, min_periods=1)
        df[f"rolling_mean_{window}"] = roll.mean().reset_index(level=[0, 1, 2], drop=True)
        df[f"rolling_median_{window}"] = roll.median().reset_index(level=[0, 1, 2], drop=True)
        df[f"rolling_min_{window}"] = roll.min().reset_index(level=[0, 1, 2], drop=True)
        df[f"rolling_max_{window}"] = roll.max().reset_index(level=[0, 1, 2], drop=True)

        roll_std = grouped["modal_t"].rolling(window=window, min_periods=2)
        df[f"rolling_std_{window}"] = roll_std.std().reset_index(level=[0, 1, 2], drop=True)

    # Item 2: Seasonality & supply-shock regimes
    df["report_year"] = df["report_date"].dt.year.astype(int)
    df["report_month"] = df["report_date"].dt.month.astype(int)
    df["report_week_of_year"] = df["report_date"].dt.isocalendar().week.astype(int)
    df["report_day_of_week"] = df["report_date"].dt.day_of_week.astype(int)

    # Target date t+1 calendar attributes (known in advance at time t)
    df = _attach_next_day_target(df)
    df["target_month"] = df["target_date"].dt.month.astype(int)
    df["target_day_of_week"] = df["target_date"].dt.day_of_week.astype(int)
    df["target_is_weekend"] = df["target_day_of_week"].isin([5, 6])

    df["target_month_sin"] = np.sin(2.0 * math.pi * df["target_month"] / 12.0)
    df["target_month_cos"] = np.cos(2.0 * math.pi * df["target_month"] / 12.0)
    df["target_dow_sin"] = np.sin(2.0 * math.pi * df["target_day_of_week"] / 7.0)
    df["target_dow_cos"] = np.cos(2.0 * math.pi * df["target_day_of_week"] / 7.0)

    # Trailing 30 and 90 observation baselines for supply-shock regime detection (causal <= t)
    for window in REGIME_WINDOWS:
        roll = grouped["modal_t"].rolling(window=window, min_periods=1)
        df[f"rolling_mean_{window}"] = roll.mean().reset_index(level=[0, 1, 2], drop=True)

    df["rolling_std_30"] = (
        grouped["modal_t"]
        .rolling(window=30, min_periods=2)
        .std()
        .reset_index(level=[0, 1, 2], drop=True)
    )
    df["regime_ratio_30"] = _safe_divide(df["modal_t"], df["rolling_mean_30"])
    df["regime_ratio_90"] = _safe_divide(df["modal_t"], df["rolling_mean_90"])
    df["zscore_30"] = _safe_divide(df["modal_t"] - df["rolling_mean_30"], df["rolling_std_30"])

    # Reporting cadence within series (causal <= t)
    df["obs_count_in_series_to_date"] = grouped.cumcount() + 1
    df["reporting_density_30d"] = grouped["report_date"].transform(
        lambda s: _compute_calendar_reporting_density(s, window_days=30)
    )

    return df
