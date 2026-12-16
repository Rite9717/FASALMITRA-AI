"""Day 8 forecast inference service enforcing data-volume and baseline gates."""

from __future__ import annotations

import datetime as dt
import json
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

import joblib
import numpy as np
import pandas as pd

from backend.app.core.config import Settings
from backend.app.ml.features import build_feature_dataset
from backend.app.schemas.forecast import ForecastRequest, ForecastResponse
from backend.app.services.aliases import DEFAULT_ALIAS_PATH, build_raw_to_canonical_map
from backend.app.services.market_service import MarketNotFoundError

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_MODEL_BUNDLE_PATH = PROJECT_ROOT / "models" / "forecast_model.joblib"
IST = ZoneInfo("Asia/Kolkata")


@lru_cache(maxsize=2)
def _load_bundle_cached(resolved_path: str) -> dict[str, object] | None:
    path = Path(resolved_path)
    if not path.is_file():
        return None
    try:
        return joblib.load(path)
    except Exception:
        # Fallback to JSON model card metadata when an older sklearn pickle fails to load
        # and the selected method is baseline_only (no estimator inference required).
        card_path = path.parent / "model_card.json"
        if not card_path.is_file():
            return None
        try:
            card = json.loads(card_path.read_text(encoding="utf-8"))
        except Exception:
            return None
        if str(card.get("selected_status")) != "baseline_only":
            return None
        selected_method = str(card.get("selected_method", "baseline_last_observation"))
        test_metrics = card.get("test_metrics", {})
        baseline_mae = float(
            test_metrics.get(selected_method, {}).get("mae_rs_per_kg", 0.0)
        )
        model_mae = float(
            test_metrics.get("candidate_ml", {}).get("mae_rs_per_kg", baseline_mae)
        )
        per_market_counts = {
            str(item["market_id"]): int(item["test_count"])
            for item in card.get("per_market_metrics", [])
            if "market_id" in item and "test_count" in item
        }
        return {
            "model_version": str(card.get("model_version", "baseline_only")),
            "selected_status": "baseline_only",
            "selected_method": selected_method,
            "baseline_mae_rs_per_kg": baseline_mae,
            "model_mae_rs_per_kg": model_mae,
            "test_sample_count": int(card.get("counts", {}).get("test_count", 0)),
            "per_market_test_counts": per_market_counts,
            "baseline_q10_resid": -baseline_mae,
            "baseline_q90_resid": baseline_mae,
        }


def clear_forecast_model_cache() -> None:
    _load_bundle_cached.cache_clear()


def _resolve_market_scope(
    df: pd.DataFrame,
    market_id: str,
    *,
    alias_path: Path = DEFAULT_ALIAS_PATH,
) -> tuple[str, str, set[str]]:
    alias_map = build_raw_to_canonical_map(alias_path)
    key = market_id.strip().lower()
    if key in alias_map:
        canon_id = alias_map[key].canonical_market_id
        display_name = alias_map[key].canonical_display_name
        matching_ids = {
            rec.raw_market_id.lower()
            for rec in alias_map.values()
            if rec.canonical_market_id == canon_id
        }
        matching_ids.add(canon_id.lower())
    else:
        canon_id = market_id.strip().upper().replace(" ", "_")
        display_name = market_id.strip()
        matching_ids = {key, canon_id.lower()}

    if df.empty:
        raise MarketNotFoundError(market_id, [])

    market_rows = df[
        df["market_id"].str.lower().isin(matching_ids)
        | df["market"].str.lower().isin(matching_ids)
    ]
    if market_rows.empty:
        available = sorted(df["market_id"].dropna().unique().tolist())
        raise MarketNotFoundError(market_id, available)

    return canon_id, str(market_rows.iloc[-1]["market"]), matching_ids


def predict_next_day_price(
    req: ForecastRequest,
    df: pd.DataFrame,
    settings: Settings,
    *,
    model_bundle_path: Path = DEFAULT_MODEL_BUNDLE_PATH,
    alias_path: Path = DEFAULT_ALIAS_PATH,
) -> ForecastResponse:
    """Produce a gated D+1 price estimate using saved model bundle or safe fallback."""
    issued_at = dt.datetime.now(tz=IST).isoformat(timespec="seconds")
    canon_id, display_name, matching_ids = _resolve_market_scope(
        df, req.market_id, alias_path=alias_path
    )

    scoped = df[
        (df["commodity"].str.lower() == req.commodity.strip().lower())
        & (df["district"].str.lower() == req.district.strip().lower())
        & (
            df["market_id"].str.lower().isin(matching_ids)
            | df["market"].str.lower().isin(matching_ids)
        )
    ].copy()

    if req.as_of_date is not None:
        scoped = scoped[scoped["report_date"] <= req.as_of_date]

    all_variety_scoped = scoped.copy()
    variety_fallback_warning: str | None = None
    if req.variety and req.variety.strip() and req.variety.strip().lower() != "all":
        var_scoped = scoped[scoped["variety"].fillna("").str.lower() == req.variety.strip().lower()]
        if len(var_scoped) >= 15:
            scoped = var_scoped
        elif not all_variety_scoped.empty:
            general_tomato = all_variety_scoped[
                all_variety_scoped["variety"].fillna("").str.lower() == "tomato"
            ]
            scoped = general_tomato if not general_tomato.empty else all_variety_scoped
            variety_fallback_warning = (
                f"Insufficient recent '{req.variety}' series in {display_name}; "
                "using general Tomato series for D+1 estimate."
            )
        else:
            scoped = var_scoped

    if req.grade and req.grade.strip() and req.grade.strip().lower() != "all":
        grade_scoped = scoped[scoped["grade"].fillna("").str.lower() == req.grade.strip().lower()]
        if not grade_scoped.empty:
            scoped = grade_scoped

    def _unavailable(
        reason: str,
        *,
        last_date: dt.date | None = None,
        variety_val: str | None = req.variety,
        grade_val: str | None = req.grade,
        bundle: dict[str, object] | None = None,
        warnings_list: list[str] | None = None,
    ) -> ForecastResponse:
        return ForecastResponse(
            market_id=canon_id,
            display_name=display_name,
            commodity=req.commodity,
            variety=variety_val,
            grade=grade_val,
            forecast_for_date=(last_date + dt.timedelta(days=1)) if last_date else None,
            issued_at=issued_at,
            prediction_p50=None,
            prediction_p10=None,
            prediction_p90=None,
            prediction_p50_rs_qtl=None,
            model_name="unavailable",
            baseline_mae_rs_per_kg=float(bundle["baseline_mae_rs_per_kg"]) if bundle else None,
            model_mae_rs_per_kg=float(bundle["model_mae_rs_per_kg"]) if bundle else None,
            test_sample_count=int(
                bundle.get("per_market_test_counts", {}).get(canon_id, 0)
            )
            if bundle
            else 0,
            global_test_sample_count=int(bundle.get("test_sample_count", 0)) if bundle else 0,
            forecast_status="unavailable",
            last_source_report_date=last_date,
            status_reason=reason,
            warnings=warnings_list or [],
        )

    bundle = _load_bundle_cached(str(model_bundle_path.resolve()))
    if scoped.empty:
        return _unavailable(
            "No historical observations matched the requested market/variety/grade filters.",
            bundle=bundle,
        )

    # Pick the primary series within this market (latest report_date, then largest count)
    series_stats = (
        scoped.groupby(["market_id", "variety", "grade"], dropna=False)
        .agg(last_d=("report_date", "max"), cnt=("report_date", "size"))
        .reset_index()
        .sort_values(["last_d", "cnt"], ascending=[False, False])
    )
    top_series = series_stats.iloc[0]
    series_df = scoped[
        (scoped["market_id"] == top_series["market_id"])
        & (scoped["variety"] == top_series["variety"])
        & (scoped["grade"] == top_series["grade"])
    ].copy()

    last_date: dt.date = series_df["report_date"].max()
    selected_variety = str(top_series["variety"])
    selected_grade = str(top_series["grade"])
    warnings: list[str] = [variety_fallback_warning] if variety_fallback_warning else []

    if len(series_stats) > 1:
        warnings.append(
            f"Multiple series matched; forecast computed for latest series ({top_series['market_id']} / {selected_variety} / {selected_grade})."
        )

    # Build causal features strictly from observations <= last_date
    feat_df = build_feature_dataset(series_df)
    latest_row_df = feat_df.sort_values("report_date").tail(1)
    latest_row = latest_row_df.iloc[0]

    # Check data-coverage gate (Section 5.1 & 5.5): require recent reporting density and enough history
    ref_date = req.as_of_date or dt.datetime.now(tz=IST).date()
    age_days = (ref_date - last_date).days
    labelled_in_series = int(feat_df["has_target_t_plus_1"].sum())
    density_30d = float(latest_row["reporting_density_30d"])

    if age_days > settings.freshness_stale_after_days:
        warnings.append(
            f"Latest source observation ({last_date}) is {age_days} days old (stale threshold: {settings.freshness_stale_after_days}d)."
        )
        return _unavailable(
            f"Forecast unavailable: latest report date ({last_date}) is stale ({age_days} days old). Use latest reported quote only with caution.",
            last_date=last_date,
            variety_val=selected_variety,
            grade_val=selected_grade,
            bundle=bundle,
            warnings_list=warnings,
        )

    if labelled_in_series < 15 or density_30d < 0.30:
        return _unavailable(
            f"Forecast unavailable: series has sparse reporting ({labelled_in_series} D+1 pairs, 30-day density {density_30d:.0%}). Use latest reported price.",
            last_date=last_date,
            variety_val=selected_variety,
            grade_val=selected_grade,
            bundle=bundle,
            warnings_list=warnings,
        )

    if bundle is None:
        # Safe fallback to last-observation baseline if model artifact is missing
        last_modal = float(latest_row["modal_t"])
        return ForecastResponse(
            market_id=canon_id,
            display_name=display_name,
            commodity=req.commodity,
            variety=selected_variety,
            grade=selected_grade,
            forecast_for_date=last_date + dt.timedelta(days=1),
            issued_at=issued_at,
            prediction_p50=round(last_modal, 2),
            prediction_p10=None,
            prediction_p90=None,
            prediction_p50_rs_qtl=round(last_modal * 100.0, 2),
            model_name="baseline_last_observation",
            forecast_status="baseline_only",
            last_source_report_date=last_date,
            status_reason="Trained model artifact missing; displaying latest observation baseline.",
            warnings=["No formal interval available without validation residuals."],
        )

    per_market_counts: dict[str, int] = bundle.get("per_market_test_counts", {})  # type: ignore[assignment]
    market_test_count = int(
        per_market_counts.get(str(top_series["market_id"]), 0)
        or per_market_counts.get(canon_id, 0)
    )
    global_test_count = int(bundle.get("test_sample_count", 0))
    selected_status = str(bundle.get("selected_status", "baseline_only"))
    baseline_mae = float(bundle["baseline_mae_rs_per_kg"])
    model_mae = float(bundle["model_mae_rs_per_kg"])

    if selected_status == "accepted":
        feature_cols: list[str] = bundle["feature_cols"]  # type: ignore[assignment]
        X_pred = latest_row_df[feature_cols].copy()
        for col in bundle["categorical_cols"]:  # type: ignore[attr-defined]
            X_pred[col] = X_pred[col].astype(str).fillna("UNKNOWN")
        for col in bundle["numeric_cols"]:  # type: ignore[attr-defined]
            X_pred[col] = pd.to_numeric(X_pred[col], errors="coerce").astype(float)

        # v2 bundles predict the change from today's modal price; v1 bundles predict the level.
        offset = float(latest_row["modal_t"]) if bundle.get("target_mode", "level") == "delta" else 0.0
        p50 = float(np.maximum(0.0, offset + bundle["point_model"].predict(X_pred)[0]))  # type: ignore[attr-defined]
        p10 = float(np.maximum(0.0, offset + bundle["q10_model"].predict(X_pred)[0]))  # type: ignore[attr-defined]
        p90 = float(np.maximum(p10, offset + bundle["q90_model"].predict(X_pred)[0]))  # type: ignore[attr-defined]
        p10 = min(p10, p50)
        p90 = max(p90, p50)

        if market_test_count < 15 or global_test_count < 30:
            status = "experimental"
            reason = (
                f"Pooled model ({bundle['model_version']}) beat baselines globally, but market has "
                f"{market_test_count} held-out test rows (<15 gate); marked experimental."
            )
            warnings.append("Limited market-specific test evidence; treat interval as experimental.")
        else:
            status = "accepted"
            reason = (
                f"ML model ({bundle['model_version']}) beat best baseline on held-out test MAE "
                f"({model_mae:.4f} vs {baseline_mae:.4f} Rs/kg)."
            )

        model_name = str(bundle["model_version"])
    else:
        status = "baseline_only"
        model_name = str(bundle.get("selected_method", "baseline_last_observation"))
        if "median" in model_name:
            p50 = float(latest_row["rolling_median_7"])
        else:
            p50 = float(latest_row["modal_t"])
        p10 = max(0.0, p50 + float(bundle.get("baseline_q10_resid", 0.0)))
        p90 = max(p50, p50 + float(bundle.get("baseline_q90_resid", 0.0)))
        reason = (
            f"ML candidate did not beat baseline on held-out test MAE "
            f"({model_mae:.4f} vs {baseline_mae:.4f} Rs/kg); using {model_name}."
        )
        if market_test_count < 15:
            warnings.append(
                f"Market has {market_test_count} held-out test samples (<15 gate); no market-specific accuracy claim."
            )

    return ForecastResponse(
        market_id=canon_id,
        display_name=display_name,
        commodity=req.commodity,
        variety=selected_variety,
        grade=selected_grade,
        forecast_for_date=last_date + dt.timedelta(days=1),
        issued_at=issued_at,
        prediction_p50=round(p50, 2),
        prediction_p10=round(p10, 2),
        prediction_p90=round(p90, 2),
        prediction_p50_rs_qtl=round(p50 * 100.0, 2),
        model_name=model_name,
        baseline_mae_rs_per_kg=round(baseline_mae, 4),
        model_mae_rs_per_kg=round(model_mae, 4),
        test_sample_count=market_test_count,
        global_test_sample_count=global_test_count,
        forecast_status=status,
        last_source_report_date=last_date,
        status_reason=reason,
        warnings=warnings,
    )
