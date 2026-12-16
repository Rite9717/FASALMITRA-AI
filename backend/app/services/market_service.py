"""Deterministic market and price query services."""

from __future__ import annotations

import datetime as dt
from zoneinfo import ZoneInfo

import pandas as pd

from backend.app.core.config import Settings
from backend.app.schemas.common import FreshnessInfo, SourceMetadata
from backend.app.schemas.market import MarketDataQuality, MarketsResponse, MarketSummary
from backend.app.schemas.price import PriceObservation, PricesResponse
from backend.app.services.aliases import build_raw_to_canonical_map, resolve_canonical_market
from backend.app.services.freshness import calculate_freshness

DISPLAY_PRICE_UNIT = "Rs/kg"


class MarketNotFoundError(Exception):
    """Raised when a requested market_id does not exist in the dataset."""

    def __init__(self, market_id: str, available_markets: list[str]) -> None:
        self.market_id = market_id
        self.available_markets = available_markets
        super().__init__(f"Market '{market_id}' not found.")


def _today_in_tz(tz_name: str) -> dt.date:
    return dt.datetime.now(tz=ZoneInfo(tz_name)).date()


def _sorted_unique_strings(series: pd.Series) -> list[str]:
    values = [str(v) for v in series.dropna().unique().tolist() if str(v).strip()]
    return sorted(set(values))


def _build_source_metadata(row: pd.Series, *, include_row_id: bool) -> SourceMetadata:
    raw_row_id = row.get("source_row_id")
    row_id = (
        int(raw_row_id)
        if include_row_id and raw_row_id is not None and not pd.isna(raw_row_id)
        else None
    )
    return SourceMetadata(
        source_name=str(row["source_name"]),
        source_file=str(row["source_file"]),
        source_fetched_at=str(row["source_fetched_at"]),
        source_row_id=row_id,
    )


def _select_representative_latest_row(latest_rows: pd.DataFrame) -> pd.Series:
    """Pick a deterministic representative row without averaging across varieties/grades."""
    ranked = latest_rows.copy()
    ranked["_variety_rank"] = ranked["variety"].apply(
        lambda v: 0 if str(v).lower() == "tomato" else 1
    )
    ranked["_grade_rank"] = ranked["grade"].apply(
        lambda g: 0 if str(g).lower() in {"local", "faq"} else 1
    )
    ranked = ranked.sort_values(
        by=["_variety_rank", "_grade_rank", "source_row_id"],
        ascending=[True, True, False],
    )
    return ranked.iloc[0]


def list_markets(
    df: pd.DataFrame,
    settings: Settings,
    *,
    commodity: str | None = None,
    district: str | None = None,
    variety: str | None = None,
    report_date: dt.date | None = None,
    as_of_date: dt.date | None = None,
    stale_after_days: int | None = None,
) -> MarketsResponse:
    """Return supported markets and their latest dated price summary."""
    target_commodity = (commodity or settings.default_commodity).strip()
    target_district = (district or settings.default_district).strip()
    ref_date = as_of_date or _today_in_tz(settings.app_timezone)
    recent_days = settings.freshness_recent_max_days
    stale_days = (
        stale_after_days
        if stale_after_days is not None
        else settings.freshness_stale_after_days
    )

    warnings: list[str] = []
    if df.empty:
        return MarketsResponse(
            commodity=target_commodity,
            district=target_district,
            variety_filter=variety,
            report_date_filter=report_date,
            as_of_date=ref_date,
            count=0,
            available_varieties=[],
            warnings=["No market price observations are loaded."],
            markets=[],
        )

    base = df[
        (df["commodity"].str.lower() == target_commodity.lower())
        & (df["district"].str.lower() == target_district.lower())
    ]

    if base.empty:
        warnings.append(
            f"No markets found for commodity='{target_commodity}' in district='{target_district}'."
        )
        return MarketsResponse(
            commodity=target_commodity,
            district=target_district,
            variety_filter=variety,
            report_date_filter=report_date,
            as_of_date=ref_date,
            count=0,
            available_varieties=[],
            warnings=warnings,
            markets=[],
        )

    available_varieties = _sorted_unique_strings(base["variety"])
    filtered = base

    if variety is not None and variety.strip():
        variety_clean = variety.strip()
        filtered = filtered[
            filtered["variety"].fillna("").str.lower() == variety_clean.lower()
        ]
        if filtered.empty:
            warnings.append(
                f"Unknown or unavailable variety '{variety_clean}' for {target_commodity} "
                f"in {target_district}. Available varieties: {', '.join(available_varieties)}."
            )
            return MarketsResponse(
                commodity=target_commodity,
                district=target_district,
                variety_filter=variety_clean,
                report_date_filter=report_date,
                as_of_date=ref_date,
                count=0,
                available_varieties=available_varieties,
                warnings=warnings,
                markets=[],
            )

    if report_date is not None:
        filtered = filtered[filtered["report_date"] == report_date]
        if filtered.empty:
            warnings.append(
                f"No market observations found on report_date={report_date.isoformat()}."
            )
            return MarketsResponse(
                commodity=target_commodity,
                district=target_district,
                variety_filter=variety.strip() if variety else None,
                report_date_filter=report_date,
                as_of_date=ref_date,
                count=0,
                available_varieties=available_varieties,
                warnings=warnings,
                markets=[],
            )

    alias_map = build_raw_to_canonical_map()

    def _row_canonical(row: pd.Series) -> tuple[str, str]:
        mid = str(row.get("market_id") or "").strip()
        mname = str(row.get("market") or "").strip()
        for candidate in (mid, mname):
            rec = alias_map.get(candidate.lower())
            if rec is not None:
                return rec.canonical_market_id, rec.canonical_display_name
        return (mid.upper() or make_canonical_fallback(mname)), (mname or mid)

    def make_canonical_fallback(name: str) -> str:
        return name.strip().upper().replace(" ", "_")

    filtered = filtered.copy()
    canon_pairs = filtered.apply(_row_canonical, axis=1)
    filtered["_canon_id"] = [p[0] for p in canon_pairs]
    filtered["_canon_name"] = [p[1] for p in canon_pairs]

    summaries: list[MarketSummary] = []
    for market_id, group in filtered.groupby("_canon_id", sort=False):
        valid_dates = group["report_date"].dropna()
        if valid_dates.empty:
            continue
        latest_date = valid_dates.max()
        latest_rows = group[group["report_date"] == latest_date]
        rep_row = _select_representative_latest_row(latest_rows)
        canon_display_name = str(rep_row["_canon_name"])

        varieties_in_market = _sorted_unique_strings(group["variety"])
        grades_in_market = _sorted_unique_strings(group["grade"])
        latest_varieties = _sorted_unique_strings(latest_rows["variety"])
        latest_grades = _sorted_unique_strings(latest_rows["grade"])

        all_flags = sorted(
            {flag for flags in group["quality_flags_list"] for flag in flags}
        )
        valid_count = int(group["is_valid"].sum())
        flagged_count = int(
            group["quality_flags_list"].apply(lambda flags: len(flags) > 0).sum()
        )

        notes: list[str] = []
        multi_var_latest = len(latest_varieties) > 1
        multi_grade_latest = len(latest_grades) > 1
        if len(varieties_in_market) > 1:
            notes.append(
                f"Market reports multiple varieties ({', '.join(varieties_in_market)}); "
                "filter by variety for like-for-like comparison."
            )
        if multi_var_latest or multi_grade_latest:
            notes.append(
                f"Latest date ({latest_date.isoformat()}) has multiple variety/grade rows; "
                f"showing representative quote ({rep_row['variety']} / {rep_row['grade']}) without averaging."
            )

        freshness = calculate_freshness(
            latest_date,
            as_of_date=ref_date,
            recent_max_days=recent_days,
            stale_after_days=stale_days,
        )
        if freshness.is_stale:
            notes.append(
                f"Data is stale ({freshness.age_days} days old vs {stale_days}-day threshold); "
                "displaying latest report date, not live prices."
            )

        summaries.append(
            MarketSummary(
                market_id=str(market_id),
                display_name=canon_display_name,
                state=str(rep_row["state"]),
                district=str(rep_row["district"]),
                commodity=str(rep_row["commodity"]),
                latest_report_date=latest_date,
                latest_variety=rep_row["variety"],
                latest_grade=rep_row["grade"],
                available_varieties=varieties_in_market,
                available_grades=grades_in_market,
                multiple_varieties=len(varieties_in_market) > 1,
                record_count=int(len(group)),
                distinct_dates=int(valid_dates.nunique()),
                price_unit=str(rep_row["price_unit"]),
                display_unit=DISPLAY_PRICE_UNIT,
                latest_min_price_rs_qtl=float(rep_row["min_price_rs_qtl"]),
                latest_modal_price_rs_qtl=float(rep_row["modal_price_rs_qtl"]),
                latest_max_price_rs_qtl=float(rep_row["max_price_rs_qtl"]),
                latest_min_price_rs_per_kg=float(rep_row["min_price_rs_per_kg"]),
                latest_modal_price_rs_per_kg=float(rep_row["modal_price_rs_per_kg"]),
                latest_max_price_rs_per_kg=float(rep_row["max_price_rs_per_kg"]),
                freshness=freshness,
                source=_build_source_metadata(rep_row, include_row_id=True),
                data_quality=MarketDataQuality(
                    valid_records=valid_count,
                    flagged_records=flagged_count,
                    quality_flags=all_flags,
                    has_multiple_varieties_on_latest_date=multi_var_latest,
                    has_multiple_grades_on_latest_date=multi_grade_latest,
                    notes=notes,
                ),
            )
        )

    summaries.sort(
        key=lambda m: (m.latest_report_date, m.record_count, m.display_name),
        reverse=True,
    )

    if summaries and all(m.freshness.is_stale for m in summaries):
        warnings.append(
            f"All returned markets are stale relative to {ref_date.isoformat()} "
            f"(threshold: {stale_days} days). Showing latest report date."
        )
    if any(m.multiple_varieties for m in summaries) and not variety:
        warnings.append(
            "Some markets contain multiple varieties; pass 'variety' for strict like-for-like comparison."
        )

    return MarketsResponse(
        commodity=target_commodity,
        district=target_district,
        variety_filter=variety.strip() if variety else None,
        report_date_filter=report_date,
        as_of_date=ref_date,
        count=len(summaries),
        available_varieties=available_varieties,
        warnings=warnings,
        markets=summaries,
    )


def get_market_prices(
    df: pd.DataFrame,
    settings: Settings,
    *,
    market_id: str,
    commodity: str | None = None,
    district: str | None = None,
    variety: str | None = None,
    grade: str | None = None,
    from_date: dt.date | None = None,
    to_date: dt.date | None = None,
    as_of_date: dt.date | None = None,
    stale_after_days: int | None = None,
    limit: int | None = None,
) -> PricesResponse:
    """Return dated price observations for a market with explicit units and freshness."""
    target_commodity = (commodity or settings.default_commodity).strip()
    target_district = (district or settings.default_district).strip()
    ref_date = as_of_date or _today_in_tz(settings.app_timezone)
    recent_days = settings.freshness_recent_max_days
    stale_days = (
        stale_after_days
        if stale_after_days is not None
        else settings.freshness_stale_after_days
    )

    if df.empty:
        raise MarketNotFoundError(market_id, [])

    alias_map = build_raw_to_canonical_map()
    market_key = market_id.strip().lower()
    if market_key in alias_map:
        canon_id = alias_map[market_key].canonical_market_id
        canon_display_name = alias_map[market_key].canonical_display_name
        matching_ids = {
            rec.raw_market_id.lower()
            for rec in alias_map.values()
            if rec.canonical_market_id == canon_id
        }
        matching_ids.update(
            rec.raw_market_name.lower()
            for rec in alias_map.values()
            if rec.canonical_market_id == canon_id
        )
        matching_ids.add(canon_id.lower())
        matching_ids.add(canon_display_name.lower())
    else:
        canon_id, canon_display_name = resolve_canonical_market(market_id)
        matching_ids = {market_key, canon_id.lower()}

    market_rows = df[
        df["market_id"].str.lower().isin(matching_ids)
        | df["market"].str.lower().isin(matching_ids)
        | df["market_raw"].str.lower().isin(matching_ids)
    ]

    if market_rows.empty:
        available = sorted(df["market_id"].dropna().unique().tolist())
        raise MarketNotFoundError(market_id, available)

    resolved_market_id = canon_id if market_key in alias_map else str(market_rows.iloc[0]["market_id"])
    resolved_market_name = (
        canon_display_name if market_key in alias_map else str(market_rows.iloc[0]["market"])
    )
    price_unit = str(market_rows.iloc[0]["price_unit"])

    scoped = market_rows[
        (market_rows["commodity"].str.lower() == target_commodity.lower())
        & (market_rows["district"].str.lower() == target_district.lower())
    ]
    available_varieties = _sorted_unique_strings(scoped["variety"]) if not scoped.empty else []

    def _empty_response(warnings_list: list[str]) -> PricesResponse:
        return PricesResponse(
            market_id=resolved_market_id,
            market_name=resolved_market_name,
            commodity=target_commodity,
            district=target_district,
            variety_filter=variety.strip() if variety else None,
            grade_filter=grade.strip() if grade else None,
            from_date=from_date,
            to_date=to_date,
            as_of_date=ref_date,
            price_unit=price_unit,
            display_unit=DISPLAY_PRICE_UNIT,
            count=0,
            data_available=False,
            latest_report_date=None,
            freshness=None,
            available_varieties=available_varieties,
            varieties_present=[],
            grades_present=[],
            multiple_varieties=False,
            multiple_grades=False,
            warnings=warnings_list,
            observations=[],
        )

    if scoped.empty:
        return _empty_response(
            [
                f"No observations for commodity='{target_commodity}' and district='{target_district}' "
                f"in market '{resolved_market_id}'."
            ]
        )

    filtered = scoped
    if variety is not None and variety.strip():
        variety_clean = variety.strip()
        filtered = filtered[
            filtered["variety"].fillna("").str.lower() == variety_clean.lower()
        ]
        if filtered.empty:
            return _empty_response(
                [
                    f"Unknown or unavailable variety '{variety_clean}' for {resolved_market_name}. "
                    f"Available varieties: {', '.join(available_varieties)}."
                ]
            )

    if grade is not None and grade.strip():
        grade_clean = grade.strip()
        filtered = filtered[
            filtered["grade"].fillna("").str.lower() == grade_clean.lower()
        ]
        if filtered.empty:
            available_grades = _sorted_unique_strings(scoped["grade"])
            return _empty_response(
                [
                    f"No observations for grade '{grade_clean}' in {resolved_market_name}. "
                    f"Available grades: {', '.join(available_grades)}."
                ]
            )

    if from_date is not None:
        filtered = filtered[filtered["report_date"] >= from_date]
    if to_date is not None:
        filtered = filtered[filtered["report_date"] <= to_date]

    if filtered.empty:
        return _empty_response(
            [
                f"No price records found for {resolved_market_name} within the requested date range "
                f"({from_date.isoformat() if from_date else 'start'} to "
                f"{to_date.isoformat() if to_date else 'latest'})."
            ]
        )

    filtered = filtered.sort_values(
        by=["report_date", "variety", "grade", "source_row_id"],
        ascending=[False, True, True, False],
    )
    if limit is not None and limit > 0:
        filtered = filtered.head(limit)

    varieties_present = _sorted_unique_strings(filtered["variety"])
    grades_present = _sorted_unique_strings(filtered["grade"])
    multiple_varieties = len(varieties_present) > 1
    multiple_grades = len(grades_present) > 1

    latest_date = filtered["report_date"].max()
    overall_freshness = calculate_freshness(
        latest_date,
        as_of_date=ref_date,
        recent_max_days=recent_days,
        stale_after_days=stale_days,
    )

    warnings: list[str] = []
    if overall_freshness.is_stale:
        warnings.append(
            f"Latest report date ({latest_date.isoformat()}) is {overall_freshness.age_days} days old "
            f"(stale threshold: {stale_days} days). Showing latest report date, not live prices."
        )
    if multiple_varieties:
        warnings.append(
            f"Multiple varieties returned ({', '.join(varieties_present)}). "
            "Do not merge or compare prices across varieties without caution."
        )
    if multiple_grades:
        warnings.append(
            f"Multiple grades returned ({', '.join(grades_present)}). "
            "Compare like-for-like grades."
        )
    if any("duplicate_key" in flags for flags in filtered["quality_flags_list"]):
        warnings.append(
            "Some observations share a duplicate key with conflicting source prices and are flagged for review."
        )

    observations: list[PriceObservation] = []
    for _, row in filtered.iterrows():
        row_date = row["report_date"]
        row_freshness = calculate_freshness(
            row_date,
            as_of_date=ref_date,
            recent_max_days=recent_days,
            stale_after_days=stale_days,
        )
        arrivals_qty = row.get("arrivals_quantity")
        arrivals_unit = row.get("arrivals_unit")
        observations.append(
            PriceObservation(
                market_id=str(row["market_id"]),
                market_name=str(row["market"]),
                state=str(row["state"]),
                district=str(row["district"]),
                commodity=str(row["commodity"]),
                variety=row["variety"],
                grade=row["grade"],
                report_date=row_date,
                price_unit=str(row["price_unit"]),
                display_unit=DISPLAY_PRICE_UNIT,
                min_price_rs_qtl=float(row["min_price_rs_qtl"]),
                modal_price_rs_qtl=float(row["modal_price_rs_qtl"]),
                max_price_rs_qtl=float(row["max_price_rs_qtl"]),
                min_price_rs_per_kg=float(row["min_price_rs_per_kg"]),
                modal_price_rs_per_kg=float(row["modal_price_rs_per_kg"]),
                max_price_rs_per_kg=float(row["max_price_rs_per_kg"]),
                arrivals_quantity=(
                    None if arrivals_qty is None or pd.isna(arrivals_qty) else float(arrivals_qty)
                ),
                arrivals_unit=(
                    None if arrivals_unit is None or pd.isna(arrivals_unit) else str(arrivals_unit)
                ),
                is_valid=bool(row["is_valid"]),
                quality_flags=list(row["quality_flags_list"]),
                freshness=row_freshness,
                source=_build_source_metadata(row, include_row_id=True),
            )
        )

    return PricesResponse(
        market_id=resolved_market_id,
        market_name=resolved_market_name,
        commodity=target_commodity,
        district=target_district,
        variety_filter=variety.strip() if variety else None,
        grade_filter=grade.strip() if grade else None,
        from_date=from_date,
        to_date=to_date,
        as_of_date=ref_date,
        price_unit=price_unit,
        display_unit=DISPLAY_PRICE_UNIT,
        count=len(observations),
        data_available=True,
        latest_report_date=latest_date,
        freshness=overall_freshness,
        available_varieties=available_varieties,
        varieties_present=varieties_present,
        grades_present=grades_present,
        multiple_varieties=multiple_varieties,
        multiple_grades=multiple_grades,
        warnings=warnings,
        observations=observations,
    )
