"""Pure net-realisation calculator and constraint-aware market ranker (Day 6)."""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import pandas as pd

from backend.app.core.config import Settings
from backend.app.schemas.optimise import (
    CostInputs,
    NetRealisationBreakdown,
    OptimiseRequest,
    OptimiseResponse,
    RankedMarketOption,
)
from backend.app.services.aliases import DEFAULT_ALIAS_PATH, build_raw_to_canonical_map

KILOGRAMS_PER_QUINTAL = 100.0


def quintals_to_kg(quintals: float) -> float:
    """Convert quintals to canonical kilograms (1 quintal = 100 kg)."""
    if quintals < 0:
        raise ValueError("quintals cannot be negative.")
    return float(quintals) * KILOGRAMS_PER_QUINTAL


def rs_per_quintal_to_rs_per_kg(price_rs_qtl: float) -> float:
    """Convert Rs/Quintal to unrounded Rs/kg."""
    if price_rs_qtl < 0:
        raise ValueError("price_rs_qtl cannot be negative.")
    return float(price_rs_qtl) / KILOGRAMS_PER_QUINTAL


def _validate_non_negative(name: str, value: float | None) -> None:
    if value is not None and value < 0:
        raise ValueError(f"{name} cannot be negative (got {value}).")


def calculate_net_realisation(
    *,
    original_quantity_kg: float,
    expected_modal_price_rs_per_kg: float | None = None,
    expected_modal_price_rs_qtl: float | None = None,
    saleable_quantity_kg: float | None = None,
    transport_cost_rs: float | None = None,
    transport_cost_low_rs: float | None = None,
    transport_cost_high_rs: float | None = None,
    loading_unloading_rs: float | None = None,
    market_fee_rs: float | None = None,
    fixed_commission_rs: float | None = None,
    commission_rate: float | None = None,
    storage_cost_rs: float | None = None,
    other_known_costs_rs: float | None = None,
    require_storage_cost: bool = False,
) -> NetRealisationBreakdown:
    """Compute gross value, itemised deductions, net realisation, and unknown flags.

    Uses original_quantity_kg as denominator for net_realisation_per_kg so wait
    scenarios that lose saleable quantity do not appear artificially inflated.
    Unknown (None) costs are never silently treated as complete zeros.
    """
    if original_quantity_kg <= 0:
        raise ValueError("original_quantity_kg must be greater than 0.")

    if expected_modal_price_rs_per_kg is not None:
        _validate_non_negative("expected_modal_price_rs_per_kg", expected_modal_price_rs_per_kg)
        price_kg = float(expected_modal_price_rs_per_kg)
        price_qtl = price_kg * KILOGRAMS_PER_QUINTAL
    elif expected_modal_price_rs_qtl is not None:
        _validate_non_negative("expected_modal_price_rs_qtl", expected_modal_price_rs_qtl)
        price_qtl = float(expected_modal_price_rs_qtl)
        price_kg = price_qtl / KILOGRAMS_PER_QUINTAL
    else:
        raise ValueError(
            "Either expected_modal_price_rs_per_kg or expected_modal_price_rs_qtl is required."
        )

    saleable_kg = (
        float(saleable_quantity_kg)
        if saleable_quantity_kg is not None
        else float(original_quantity_kg)
    )
    if saleable_kg <= 0 or saleable_kg > original_quantity_kg:
        raise ValueError(
            "saleable_quantity_kg must be > 0 and <= original_quantity_kg."
        )

    for label, val in (
        ("transport_cost_rs", transport_cost_rs),
        ("transport_cost_low_rs", transport_cost_low_rs),
        ("transport_cost_high_rs", transport_cost_high_rs),
        ("loading_unloading_rs", loading_unloading_rs),
        ("market_fee_rs", market_fee_rs),
        ("fixed_commission_rs", fixed_commission_rs),
        ("storage_cost_rs", storage_cost_rs),
        ("other_known_costs_rs", other_known_costs_rs),
    ):
        _validate_non_negative(label, val)

    if commission_rate is not None and not (0.0 <= commission_rate <= 1.0):
        raise ValueError("commission_rate must be between 0.0 and 1.0.")

    if (
        transport_cost_low_rs is not None
        and transport_cost_high_rs is not None
        and transport_cost_low_rs > transport_cost_high_rs
    ):
        raise ValueError("transport_cost_low_rs cannot exceed transport_cost_high_rs.")

    # Do not round prices or quantities before computing gross & commission.
    gross_value = saleable_kg * price_kg

    unknown_costs: list[str] = []

    if fixed_commission_rs is None and commission_rate is None:
        commission_val: float | None = None
        unknown_costs.append("commission")
    else:
        fixed_part = float(fixed_commission_rs) if fixed_commission_rs is not None else 0.0
        rate_part = (
            float(commission_rate) * gross_value if commission_rate is not None else 0.0
        )
        commission_val = fixed_part + rate_part

    effective_transport = transport_cost_rs
    if (
        effective_transport is None
        and transport_cost_low_rs is not None
        and transport_cost_high_rs is not None
    ):
        effective_transport = (transport_cost_low_rs + transport_cost_high_rs) / 2.0

    if effective_transport is None:
        unknown_costs.append("transport")
    if loading_unloading_rs is None:
        unknown_costs.append("loading_unloading")
    if market_fee_rs is None:
        unknown_costs.append("market_fee")

    effective_storage = storage_cost_rs
    if require_storage_cost and effective_storage is None:
        unknown_costs.append("storage")
    elif not require_storage_cost and effective_storage is None:
        effective_storage = 0.0

    known_parts = [
        effective_transport or 0.0,
        loading_unloading_rs or 0.0,
        market_fee_rs or 0.0,
        commission_val or 0.0,
        effective_storage or 0.0,
        other_known_costs_rs or 0.0,
    ]
    known_deductions_total = sum(known_parts)
    net_total = gross_value - known_deductions_total
    net_per_kg = net_total / float(original_quantity_kg)

    # Critical cost completeness check: transport, commission, and market_fee must be known.
    critical_unknowns = {"transport", "commission", "market_fee"} & set(unknown_costs)
    is_incomplete = len(critical_unknowns) > 0 or (
        require_storage_cost and "storage" in unknown_costs
    )

    optimistic_net: float | None = None
    conservative_net: float | None = None
    optimistic_per_kg: float | None = None
    conservative_per_kg: float | None = None

    if transport_cost_low_rs is not None and transport_cost_high_rs is not None:
        non_transport = known_deductions_total - (effective_transport or 0.0)
        optimistic_net = round(gross_value - (non_transport + transport_cost_low_rs), 2)
        conservative_net = round(gross_value - (non_transport + transport_cost_high_rs), 2)
        optimistic_per_kg = round(optimistic_net / float(original_quantity_kg), 2)
        conservative_per_kg = round(conservative_net / float(original_quantity_kg), 2)

    return NetRealisationBreakdown(
        original_quantity_kg=round(float(original_quantity_kg), 2),
        saleable_quantity_kg=round(saleable_kg, 2),
        expected_price_rs_per_kg=round(price_kg, 4),
        expected_price_rs_qtl=round(price_qtl, 2),
        gross_value_rs=round(gross_value, 2),
        transport_cost_rs=round(effective_transport, 2)
        if effective_transport is not None
        else None,
        loading_unloading_rs=round(loading_unloading_rs, 2)
        if loading_unloading_rs is not None
        else None,
        market_fee_rs=round(market_fee_rs, 2) if market_fee_rs is not None else None,
        commission_rs=round(commission_val, 2) if commission_val is not None else None,
        storage_cost_rs=round(effective_storage, 2) if effective_storage is not None else None,
        other_known_costs_rs=round(other_known_costs_rs, 2)
        if other_known_costs_rs is not None
        else None,
        known_deductions_total_rs=round(known_deductions_total, 2),
        net_realisation_rs=round(net_total, 2),
        net_realisation_per_kg=round(net_per_kg, 2),
        net_realisation_optimistic_rs=optimistic_net,
        net_realisation_conservative_rs=conservative_net,
        net_per_kg_optimistic=optimistic_per_kg,
        net_per_kg_conservative=conservative_per_kg,
        cost_completeness="incomplete" if is_incomplete else "complete",
        is_incomplete_estimate=is_incomplete,
        unknown_costs=unknown_costs,
    )


def _lookup_latest_market_quote(
    df: pd.DataFrame,
    *,
    market_id: str,
    commodity: str,
    district: str,
    variety: str | None,
    grade: str | None,
    alias_path: Path = DEFAULT_ALIAS_PATH,
) -> tuple[str, str, float | None, dt.date | None, str | None]:
    """Find latest dated modal price for a market (matching canonical or alias IDs)."""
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
        return canon_id, display_name, None, None, None

    sub = df[
        (df["commodity"].str.lower() == commodity.strip().lower())
        & (df["district"].str.lower() == district.strip().lower())
        & (
            df["market_id"].str.lower().isin(matching_ids)
            | df["market"].str.lower().isin(matching_ids)
        )
    ]
    if sub.empty:
        return canon_id, display_name, None, None, None

    matched_note: str | None = None
    if variety and variety.strip() and variety.strip().lower() != "all":
        all_sub = sub
        var_sub = sub[sub["variety"].fillna("").str.lower() == variety.strip().lower()]
        all_latest_date = all_sub["report_date"].max()
        var_latest_date = var_sub["report_date"].max() if not var_sub.empty else None
        stale_gap = (
            var_latest_date is not None
            and all_latest_date is not None
            and (all_latest_date - var_latest_date).days > 30
        )
        if var_sub.empty or stale_gap:
            general_tomato = all_sub[all_sub["variety"].fillna("").str.lower() == "tomato"]
            fallback_sub = general_tomato if not general_tomato.empty else all_sub
            fb_latest = fallback_sub["report_date"].max()
            sub = fallback_sub
            if var_sub.empty:
                matched_note = (
                    f"No separate '{variety}' rows reported for {display_name}; "
                    f"using latest general {sub.sort_values('report_date').iloc[-1]['variety']} quote ({fb_latest})."
                )
            else:
                matched_note = (
                    f"Latest '{variety}' row in {display_name} is from {var_latest_date}; "
                    f"using fresher general {sub.sort_values('report_date').iloc[-1]['variety']} quote ({fb_latest})."
                )
        else:
            sub = var_sub

    if grade and grade.strip() and grade.strip().lower() != "all":
        grade_sub = sub[sub["grade"].fillna("").str.lower() == grade.strip().lower()]
        if not grade_sub.empty:
            sub = grade_sub
        else:
            matched_note = (
                f"Grade '{grade}' not found on latest records; showing latest available grade "
                f"({sub.sort_values('report_date').iloc[-1]['grade']})."
            )

    latest_row = sub.sort_values(["report_date", "source_row_id"]).iloc[-1]
    return (
        canon_id,
        str(latest_row["market"]),
        float(latest_row["modal_price_rs_per_kg"]),
        latest_row["report_date"],
        matched_note,
    )


def optimise_market_options(
    req: OptimiseRequest,
    df: pd.DataFrame,
    settings: Settings,
    *,
    alias_path: Path = DEFAULT_ALIAS_PATH,
) -> OptimiseResponse:
    """Evaluate and rank candidate market options under farmer constraints."""
    evaluated: list[RankedMarketOption] = []
    global_warnings: list[str] = []

    for idx, opt in enumerate(req.options):
        option_id = opt.option_id or f"{opt.market_id}_{opt.action}_{idx + 1}"
        infeasible_reasons: list[str] = []
        warnings: list[str] = []
        assumptions: list[str] = []

        canon_id, display_name, latest_kg, latest_date, lookup_note = (
            _lookup_latest_market_quote(
                df,
                market_id=opt.market_id,
                commodity=req.commodity,
                district=req.district,
                variety=req.variety,
                grade=req.grade,
                alias_path=alias_path,
            )
        )
        if lookup_note:
            warnings.append(lookup_note)

        # Resolve price input
        price_kg: float | None = opt.expected_modal_price_rs_per_kg
        price_qtl: float | None = opt.expected_modal_price_rs_qtl
        price_source_type = "user_or_forecast_override"
        price_report_date = opt.target_sale_date

        if price_kg is None and price_qtl is None:
            if opt.action == "wait_1_day":
                infeasible_reasons.append(
                    "No D+1 forecast price supplied; forecast unavailable until Day 8 gate."
                )
                price_source_type = "forecast_unavailable"
            elif latest_kg is not None:
                price_kg = latest_kg
                price_source_type = "latest_observed_modal"
                price_report_date = latest_date
                assumptions.append(
                    f"Using latest observed modal price ₹{round(latest_kg, 2)}/kg from {latest_date}."
                )
            else:
                infeasible_reasons.append(
                    f"No comparable price observations found for {opt.market_id}."
                )
                price_source_type = "price_unavailable"

        # Farmer constraints (Section 6.3)
        if (
            req.sell_by_date is not None
            and opt.target_sale_date is not None
            and opt.target_sale_date > req.sell_by_date
        ):
            infeasible_reasons.append(
                f"Sale date ({opt.target_sale_date}) is after sell-by deadline ({req.sell_by_date})."
            )

        if req.cash_urgency == "today" and opt.action == "wait_1_day":
            infeasible_reasons.append("Cash is required today; waiting 1 day violates urgency.")

        if opt.action == "wait_1_day" and not req.storage_available:
            infeasible_reasons.append(
                "No storage available; cannot recommend waiting on the assumption produce can be stored."
            )

        if opt.costs.transport_source == "no_vehicle":
            infeasible_reasons.append("No transport/vehicle confirmed for this market.")

        saleable_kg = opt.saleable_quantity_kg
        if saleable_kg is None and opt.quality_loss_pct_scenario is not None:
            saleable_kg = req.quantity_kg * (1.0 - opt.quality_loss_pct_scenario / 100.0)
            assumptions.append(
                f"Applied user what-if loss scenario: {opt.quality_loss_pct_scenario}% "
                f"(saleable {round(saleable_kg, 2)} kg / {req.quantity_kg} kg harvested)."
            )

        breakdown: NetRealisationBreakdown | None = None
        if price_kg is not None or price_qtl is not None:
            costs: CostInputs = opt.costs
            breakdown = calculate_net_realisation(
                original_quantity_kg=req.quantity_kg,
                expected_modal_price_rs_per_kg=price_kg,
                expected_modal_price_rs_qtl=price_qtl,
                saleable_quantity_kg=saleable_kg,
                transport_cost_rs=costs.transport_cost_rs,
                transport_cost_low_rs=costs.transport_cost_low_rs,
                transport_cost_high_rs=costs.transport_cost_high_rs,
                loading_unloading_rs=costs.loading_unloading_rs,
                market_fee_rs=costs.market_fee_rs,
                fixed_commission_rs=costs.fixed_commission_rs,
                commission_rate=costs.commission_rate,
                storage_cost_rs=costs.storage_cost_rs,
                other_known_costs_rs=costs.other_known_costs_rs,
                require_storage_cost=(opt.action == "wait_1_day"),
            )
            if breakdown.is_incomplete_estimate:
                warnings.append(
                    f"Incomplete estimate: unverified costs ({', '.join(breakdown.unknown_costs)}) are not set to ₹0."
                )

        if (
            opt.action == "wait_1_day"
            and req.storage_available
            and not req.storage_temp_verified
        ):
            warnings.append("Storage declared by farmer, but temperature/suitability is not verified.")

        feasible = len(infeasible_reasons) == 0 and breakdown is not None
        evaluated.append(
            RankedMarketOption(
                rank=0,
                option_id=option_id,
                market_id=canon_id,
                display_name=display_name,
                action=opt.action,
                target_sale_date=opt.target_sale_date or price_report_date,
                price_source_type=price_source_type,
                price_report_date=price_report_date,
                feasible=feasible,
                infeasible_reasons=infeasible_reasons,
                warnings=warnings,
                assumptions=assumptions,
                breakdown=breakdown,
            )
        )

    # Sort: feasible & complete > feasible & incomplete > infeasible; within group by net_realisation_rs desc
    def _sort_key(item: RankedMarketOption) -> tuple[int, int, float]:
        is_feasible = 1 if item.feasible else 0
        is_complete = (
            1
            if (item.breakdown is not None and not item.breakdown.is_incomplete_estimate)
            else 0
        )
        net = item.breakdown.net_realisation_rs if item.breakdown is not None else -1e12
        return (is_feasible, is_complete, net)

    evaluated.sort(key=_sort_key, reverse=True)
    for idx, item in enumerate(evaluated, start=1):
        item.rank = idx

    best_feasible = next((item.option_id for item in evaluated if item.feasible), None)
    if any(item.breakdown and item.breakdown.is_incomplete_estimate for item in evaluated if item.feasible):
        global_warnings.append(
            "One or more feasible options have incomplete cost estimates (unknown commission/fees/transport)."
        )

    return OptimiseResponse(
        request_id=req.request_id,
        commodity=req.commodity,
        district=req.district,
        quantity_kg=req.quantity_kg,
        best_feasible_option_id=best_feasible,
        warnings=global_warnings,
        options=evaluated,
    )
