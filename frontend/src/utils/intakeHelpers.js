/**
 * Pure validation and Section 7.2 JSON payload helpers for the Day 2-3 farmer intake form.
 * Supports quintals (100 kg), kilograms (kg), and crates (with explicit user-entered kg/crate).
 */

export function computeQuantityKg(value, unit, kgPerCrate = null) {
  const num = Number(value);
  if (!Number.isFinite(num) || num <= 0) {
    return 0;
  }
  if (unit === "quintals") {
    return num * 100;
  }
  if (unit === "crates") {
    const crateKg = Number(kgPerCrate);
    if (!Number.isFinite(crateKg) || crateKg <= 0) {
      return 0;
    }
    return num * crateKg;
  }
  return num;
}

export function validateIntakeForm(formState) {
  const errors = {};
  const qtyNum = Number(formState.quantityValue);
  if (!Number.isFinite(qtyNum) || qtyNum <= 0) {
    errors.quantity = "Enter a positive quantity greater than 0.";
  } else if (formState.quantityUnit === "crates") {
    const crateKg = Number(formState.kgPerCrate);
    if (!Number.isFinite(crateKg) || crateKg <= 0) {
      errors.quantity = "Enter kg per crate (e.g., 20) to convert crates to kg.";
    }
  }

  if (!formState.harvest_date) {
    errors.harvest_date = "Harvest date is required.";
  }
  if (!formState.sell_by_date) {
    errors.sell_by_date = "Sell-by deadline is required.";
  } else if (formState.harvest_date && formState.sell_by_date < formState.harvest_date) {
    errors.sell_by_date = "Sell-by deadline cannot be before harvest date.";
  }

  for (const q of formState.transport_quotes || []) {
    if (q.amount_rs !== "" && (!Number.isFinite(Number(q.amount_rs)) || Number(q.amount_rs) < 0)) {
      errors.transport = "Transport quotes cannot be negative.";
      break;
    }
  }

  if (
    formState.handling_fees_known &&
    (formState.handling_fees_rs === "" ||
      !Number.isFinite(Number(formState.handling_fees_rs)) ||
      Number(formState.handling_fees_rs) < 0)
  ) {
    errors.fees = "Enter a non-negative handling/fee amount or mark as unknown.";
  }

  return errors;
}

export function buildFarmerCasePayload(formState) {
  const quantityKg = computeQuantityKg(
    formState.quantityValue,
    formState.quantityUnit,
    formState.kgPerCrate
  );
  const unknownCosts = [];

  if (!formState.handling_fees_known) {
    unknownCosts.push("commission", "market_fee");
  }

  const transportQuotes = (formState.transport_quotes || [])
    .filter((q) => q.amount_rs !== "" && Number(q.amount_rs) >= 0)
    .map((q) => ({
      market_id: q.market_id,
      amount_rs: Number(q.amount_rs),
      source: q.source || "farmer_quote",
    }));

  if (transportQuotes.length < (formState.transport_quotes || []).length) {
    unknownCosts.push("partial_transport");
  }

  return {
    request_id: formState.request_id || `case_${Date.now()}`,
    is_demo_data: Boolean(formState.isDemoData),
    district: formState.district,
    state: formState.state,
    commodity: formState.commodity,
    variety: formState.variety,
    grade: formState.grade,
    quantity_kg: quantityKg,
    quantity_unit_entered: formState.quantityUnit,
    kg_per_crate:
      formState.quantityUnit === "crates" && formState.kgPerCrate
        ? Number(formState.kgPerCrate)
        : null,
    maturity_stage: formState.maturity_stage,
    harvest_date: formState.harvest_date,
    sell_by_date: formState.sell_by_date,
    storage_available: Boolean(formState.storage_available),
    storage_temp_c:
      formState.storage_available && formState.storage_temp_c !== ""
        ? Number(formState.storage_temp_c)
        : null,
    storage_temp_verified: Boolean(formState.storage_available && formState.storage_temp_verified),
    cash_needed_by:
      formState.cash_urgency === "today" ? formState.harvest_date : formState.sell_by_date,
    cash_urgency: formState.cash_urgency,
    target_market_id: formState.target_market_id || "",
    transport_quotes: transportQuotes,
    handling_fees_known: Boolean(formState.handling_fees_known),
    handling_fees_rs: formState.handling_fees_known ? Number(formState.handling_fees_rs) : null,
    loading_unloading_rs:
      formState.loading_unloading_rs !== undefined && formState.loading_unloading_rs !== ""
        ? Number(formState.loading_unloading_rs)
        : formState.handling_fees_known
          ? Number(formState.handling_fees_rs)
          : null,
    market_fee_rs:
      formState.market_fee_rs !== undefined && formState.market_fee_rs !== ""
        ? Number(formState.market_fee_rs)
        : null,
    commission_pct:
      formState.commission_pct !== undefined && formState.commission_pct !== ""
        ? Number(formState.commission_pct)
        : null,
    other_known_costs_rs:
      formState.other_known_costs_rs !== undefined && formState.other_known_costs_rs !== ""
        ? Number(formState.other_known_costs_rs)
        : null,
    unknown_costs: unknownCosts,
  };
}
