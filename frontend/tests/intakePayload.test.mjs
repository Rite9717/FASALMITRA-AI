import assert from "node:assert/strict";
import test from "node:test";
import { SAMPLE_FARMER_CASE } from "../src/data/sampleFarmerCase.js";
import { TRANSLATIONS } from "../src/i18n/translations.js";
import {
  buildFarmerCasePayload,
  computeQuantityKg,
  validateIntakeForm,
} from "../src/utils/intakeHelpers.js";

test("converts quintals and crates to kg accurately and preserves kg", () => {
  assert.equal(computeQuantityKg(20, "quintals"), 2000);
  assert.equal(computeQuantityKg(2.5, "quintals"), 250);
  assert.equal(computeQuantityKg(750, "kg"), 750);
  assert.equal(computeQuantityKg(50, "crates", 20), 1000);
  assert.equal(computeQuantityKg(50, "crates", ""), 0);
  assert.equal(computeQuantityKg(0, "quintals"), 0);
});

test("validates negative costs, zero quantity, and inverted deadlines", () => {
  const invalid = {
    ...SAMPLE_FARMER_CASE,
    quantityValue: 0,
    harvest_date: "2026-12-03",
    sell_by_date: "2026-12-01",
    transport_quotes: [{ market_id: "KOLAR_APMC", amount_rs: "-50" }],
    handling_fees_known: true,
    handling_fees_rs: "",
  };
  const errors = validateIntakeForm(invalid);
  assert.ok(errors.quantity);
  assert.ok(errors.sell_by_date);
  assert.ok(errors.transport);
  assert.ok(errors.fees);
});

test("emits agreed Section 7.2 JSON payload from demo scenario", () => {
  const errors = validateIntakeForm(SAMPLE_FARMER_CASE);
  assert.deepEqual(errors, {});

  const payload = buildFarmerCasePayload(SAMPLE_FARMER_CASE);
  assert.equal(payload.is_demo_data, true);
  assert.equal(payload.district, "Kolar");
  assert.equal(payload.state, "Karnataka");
  assert.equal(payload.commodity, "Tomato");
  assert.equal(payload.quantity_kg, 2000);
  assert.equal(payload.maturity_stage, "firm_ripe");
  assert.equal(payload.storage_available, false);
  assert.deepEqual(payload.unknown_costs, ["commission", "market_fee"]);
  assert.equal(payload.transport_quotes.length, 4);
  assert.equal(payload.transport_quotes[0].source, "synthetic_demo_only");
});

test("i18n dictionary provides matching top-level keys for en, kn, and hi", () => {
  const enKeys = Object.keys(TRANSLATIONS.en).sort();
  assert.deepEqual(Object.keys(TRANSLATIONS.kn).sort(), enKeys);
  assert.deepEqual(Object.keys(TRANSLATIONS.hi).sort(), enKeys);
  assert.deepEqual(
    Object.keys(TRANSLATIONS.kn.intake).sort(),
    Object.keys(TRANSLATIONS.en.intake).sort()
  );
  assert.deepEqual(
    Object.keys(TRANSLATIONS.hi.intake).sort(),
    Object.keys(TRANSLATIONS.en.intake).sort()
  );
});
