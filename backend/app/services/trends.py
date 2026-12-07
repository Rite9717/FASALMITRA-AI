"""Day 5 comparable series builder and 7/14/30-observation trend calculations."""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

from backend.app.core.config import Settings
from backend.app.schemas.common import SourceMetadata
from backend.app.schemas.trend import (
    MarketTrendSummary,
    ObservationWindowStats,
    TrendsResponse,
)
from backend.app.services.aliases import DEFAULT_ALIAS_PATH, build_raw_to_canonical_map
from backend.app.services.freshness import calculate_freshness

TREND_WINDOWS: tuple[int, ...] = (7, 14, 30)
DISPLAY_UNIT = "Rs/kg"


def _compute_window_stats(
    ordered_series: pd.DataFrame,
    window_obs: int,
    latest_modal_kg: float,
) -> ObservationWindowStats:
    tail = ordered_series.tail(window_obs)
    actual_obs = int(len(tail))
    start_date = tail["report_date"].min()
    end_date = tail["report_date"].max()
    span_days = int((end_date - start_date).days) + 1
    is_irregular = span_days > actual_obs

    modals_kg = tail["modal_price_rs_per_kg"].astype(float)
    mins_kg = tail["min_price_rs_per_kg"].astype(float)
    maxs_kg = tail["max_price_rs_per_kg"].astype(float)
    modals_qtl = tail["modal_price_rs_qtl"].astype(float)
    mins_qtl = tail["min_price_rs_qtl"].astype(float)
    maxs_qtl = tail["max_price_rs_qtl"].astype(float)

    median_kg = float(modals_kg.median())
    diff_kg = float(latest_modal_kg - median_kg)
    diff_pct = (diff_kg / median_kg) * 100.0 if median_kg > 0 else None

    if abs(diff_kg) < 0.25:
        direction = "flat"
    elif diff_kg > 0:
        direction = "above_recent_median"
    else:
        direction = "below_recent_median"

    label = (
        f"last {actual_obs} observations (spanning {span_days} calendar days)"
        if is_irregular
        else f"last {actual_obs} observations"
    )

    return ObservationWindowStats(
        window_observations=window_obs,
        actual_observations=actual_obs,
        window_label=label,
        start_report_date=start_date,
        end_report_date=end_date,
        calendar_span_days=span_days,
        is_irregular_cadence=is_irregular,
        median_rs_per_kg=median_kg,
        min_rs_per_kg=float(mins_kg.min()),
        max_rs_per_kg=float(maxs_kg.max()),
        mean_rs_per_kg=float(modals_kg.mean()),
        median_rs_qtl=float(modals_qtl.median()),
        min_rs_qtl=float(mins_qtl.min()),
        max_rs_qtl=float(maxs_qtl.max()),
        change_vs_window_median_rs_per_kg=diff_kg,
        change_vs_window_median_pct=diff_pct,
        trend_direction=direction,
    )


def build_market_trends(
    df: pd.DataFrame,
    settings: Settings,
    *,
    commodity: str | None = None,
    district: str | None = None,
    variety: str = "Tomato",
    grade: str | None = None,
    include_aliases: bool = True,
    as_of_date: dt.date | None = None,
    stale_after_days: int | None = None,
    alias_path: Path = DEFAULT_ALIAS_PATH,
) -> TrendsResponse:
    """Build comparable daily series and 7/14/30-observation trends per market."""
    target_commodity = (commodity or settings.default_commodity).strip()
    target_district = (district or settings.default_district).strip()
    ref_date = as_of_date or dt.datetime.now(tz=ZoneInfo(settings.app_timezone)).date()
    stale_days = (
        stale_after_days
        if stale_after_days is not None
        else settings.freshness_stale_after_days
    )

    if df.empty:
        return TrendsResponse(
            commodity=target_commodity,
            district=target_district,
            variety=variety,
            grade=grade,
            include_aliases=include_aliases,
            as_of_date=ref_date,
            stale_after_days=stale_days,
            count=0,
            warnings=["No canonical price records loaded."],
            trends=[],
        )

    scoped = df[
        (df["commodity"].str.lower() == target_commodity.lower())
        & (df["district"].str.lower() == target_district.lower())
        & (df["variety"].fillna("").str.lower() == variety.strip().lower())
    ].copy()

    if grade and grade.strip() and grade.strip().lower() != "all":
        scoped = scoped[scoped["grade"].fillna("").str.lower() == grade.strip().lower()]

    if scoped.empty:
        return TrendsResponse(
            commodity=target_commodity,
            district=target_district,
            variety=variety,
            grade=grade,
            include_aliases=include_aliases,
            as_of_date=ref_date,
            stale_after_days=stale_days,
            count=0,
            warnings=[
                f"No comparable observations for {target_commodity} ({variety}"
                f"{f' / {grade}' if grade else ''}) in {target_district}."
            ],
            trends=[],
        )

    alias_map = build_raw_to_canonical_map(alias_path)
    if include_aliases:
        scoped["canonical_market_id"] = scoped["market_id"].apply(
            lambda mid: alias_map[str(mid).lower()].canonical_market_id
            if str(mid).lower() in alias_map
            else str(mid)
        )
        scoped["canonical_display_name"] = scoped["market_id"].apply(
            lambda mid: alias_map[str(mid).lower()].canonical_display_name
            if str(mid).lower() in alias_map
            else str(mid)
        )
    else:
        scoped["canonical_market_id"] = scoped["market_id"]
        scoped["canonical_display_name"] = scoped["market"]

    scoped["is_pilot_candidate"] = scoped["market_id"].apply(
        lambda mid: alias_map[str(mid).lower()].is_pilot_candidate
        if str(mid).lower() in alias_map
        else False
    )

    # Aggregate only within comparable (canonical_market_id, commodity, variety, grade, report_date).
    # Conflicting same-date rows are kept deterministically (latest source_row_id), never averaged blindly.
    sort_cols = ["canonical_market_id", "variety", "grade", "report_date"]
    if "source_row_id" in scoped.columns:
        sort_cols.append("source_row_id")
    scoped = scoped.sort_values(sort_cols)
    dedup_mask = ~scoped.duplicated(
        subset=["canonical_market_id", "commodity", "variety", "grade", "report_date"],
        keep="last",
    )
    series_df = scoped.loc[dedup_mask].copy()

    summaries: list[MarketTrendSummary] = []
    for (canon_id, var_val, grade_val), grp in series_df.groupby(
        ["canonical_market_id", "variety", "grade"], sort=False
    ):
        ordered = grp.sort_values("report_date").reset_index(drop=True)
        latest_row = ordered.iloc[-1]
        latest_date = latest_row["report_date"]

        dates = pd.Series(pd.to_datetime(ordered["report_date"]).sort_values().unique())
        gaps = dates.diff().dt.days.dropna()
        adj_share = (
            round(float((gaps == 1).sum()) / float(len(gaps)) * 100.0, 2)
            if len(gaps) > 0
            else 0.0
        )

        latest_modal_kg = float(latest_row["modal_price_rs_per_kg"])
        windows = [
            _compute_window_stats(ordered, w, latest_modal_kg) for w in TREND_WINDOWS
        ]
        freshness = calculate_freshness(
            latest_date,
            as_of_date=ref_date,
            recent_max_days=settings.freshness_recent_max_days,
            stale_after_days=stale_days,
        )

        notes: list[str] = []
        if any(w.is_irregular_cadence for w in windows):
            notes.append(
                "Reporting cadence is not strictly daily; trend windows count observations rather than calendar days."
            )
        source_ids = sorted(ordered["market_id"].dropna().unique().tolist())
        if len(source_ids) > 1:
            notes.append(
                f"Includes verified market spelling aliases: {', '.join(source_ids)}."
            )
        if freshness.is_stale:
            notes.append(
                f"Series is stale ({freshness.age_days} days old); showing latest report date."
            )

        raw_row_id = latest_row.get("source_row_id")
        summaries.append(
            MarketTrendSummary(
                canonical_market_id=str(canon_id),
                display_name=str(latest_row["canonical_display_name"]),
                source_market_ids=source_ids,
                is_pilot_candidate=bool(ordered["is_pilot_candidate"].any()),
                commodity=str(latest_row["commodity"]),
                variety=str(var_val),
                grade=str(grade_val),
                price_unit=str(latest_row["price_unit"]),
                display_unit=DISPLAY_UNIT,
                latest_report_date=latest_date,
                latest_modal_price_rs_qtl=float(latest_row["modal_price_rs_qtl"]),
                latest_modal_price_rs_per_kg=latest_modal_kg,
                latest_min_price_rs_per_kg=float(latest_row["min_price_rs_per_kg"]),
                latest_max_price_rs_per_kg=float(latest_row["max_price_rs_per_kg"]),
                total_observations=int(len(ordered)),
                adjacent_day_share_pct=adj_share,
                freshness=freshness,
                source=SourceMetadata(
                    source_name=str(latest_row["source_name"]),
                    source_file=str(latest_row["source_file"]),
                    source_fetched_at=str(latest_row["source_fetched_at"]),
                    source_row_id=int(raw_row_id) if pd.notna(raw_row_id) else None,
                ),
                windows=windows,
                notes=notes,
            )
        )

    summaries.sort(
        key=lambda s: (s.is_pilot_candidate, s.latest_report_date, s.total_observations),
        reverse=True,
    )

    warnings: list[str] = []
    if len({(s.variety, s.grade) for s in summaries}) > 1:
        warnings.append(
            "Multiple grades returned; compare like-for-like grade series only."
        )

    return TrendsResponse(
        commodity=target_commodity,
        district=target_district,
        variety=variety,
        grade=grade,
        include_aliases=include_aliases,
        as_of_date=ref_date,
        stale_after_days=stale_days,
        count=len(summaries),
        warnings=warnings,
        trends=summaries,
    )
