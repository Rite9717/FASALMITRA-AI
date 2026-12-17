/**
 * Sample demo farmer scenario (Day 2 & Section 7.2).
 * Synthetic costs and fictitious personal scenario — clearly labelled as demo data,
 * never real mandi quotes or real farmer PII.
 */
export const SAMPLE_FARMER_CASE = {
  isDemoData: true,
  farmer_alias: "Ramesh K. (Fictitious Demo Persona)",
  village_area: "Kolar Taluk (Sample Only)",
  request_id: "demo_kolar_20q_001",
  district: "Kolar",
  state: "Karnataka",
  commodity: "Tomato",
  variety: "Tomato",
  grade: "Local",
  quantityValue: 20,
  quantityUnit: "quintals",
  quantity_kg: 2000,
  maturity_stage: "firm_ripe",
  harvest_date: "2026-11-26",
  sell_by_date: "2026-11-27",
  cash_urgency: "tomorrow",
  cash_needed_by: "2026-11-27",
  storage_available: false,
  storage_temp_c: "",
  storage_temp_verified: false,
  transport_quotes: [
    {
      market_id: "KOLAR_APMC",
      display_name: "Kolar APMC",
      amount_rs: "250",
      source: "synthetic_demo_only",
    },
    {
      market_id: "BANGARPET_APMC",
      display_name: "Bangarpet APMC",
      amount_rs: "650",
      source: "synthetic_demo_only",
    },
    {
      market_id: "MULBAGAL_APMC",
      display_name: "Mulbagal APMC",
      amount_rs: "800",
      source: "synthetic_demo_only",
    },
    {
      market_id: "SRINIVASAPUR_APMC",
      display_name: "Srinivasapur APMC",
      amount_rs: "900",
      source: "synthetic_demo_only",
    },
  ],
  handling_fees_known: false,
  handling_fees_rs: "",
  unknown_costs: ["commission", "market_fee"],
};

export const PILOT_DISTRICTS = ["Kolar"];
export const PILOT_CROPS = ["Tomato"];
export const SUPPORTED_VARIETIES = ["Tomato", "Hybrid", "All"];
export const SUPPORTED_GRADES = ["Local", "FAQ", "Small", "Medium", "Large", "All"];
export const CANDIDATE_MARKETS = [
  { market_id: "KOLAR_APMC", display_name: "Kolar APMC" },
  { market_id: "BANGARPET_APMC", display_name: "Bangarpet APMC" },
  { market_id: "MULBAGAL_APMC", display_name: "Mulbagal APMC" },
  { market_id: "SRINIVASAPUR_APMC", display_name: "Srinivasapur APMC" },
];

export const MARKET_DISPLAY_MAP = {
  KOLAR_APMC: "Kolar APMC",
  BANGARPET_APMC: "Bangarpet APMC",
  SRINIVASAPUR_APMC: "Srinivasapur APMC",
  MULBAGAL_APMC: "Mulbagal APMC",
  MALUR_APMC: "Malur APMC",
  CHINTAMANI_APMC: "Chintamani APMC",
  CHICKKABALLAPURA_APMC: "Chickkaballapura APMC",
  GOWRIBIDANOOR_APMC: "Gowribidanoor APMC",
  BHAGEPALLI_APMC: "Bhagepalli APMC",
};

export const EMPTY_VOICE_SLOTS = {
  market_id: null,
  variety: null,
  grade: null,
  quantity_kg: null,
  maturity_stage: null,
  cash_urgency: null,
  storage_available: null,
  transport_cost_rs: null,
  loading_unloading_rs: null,
  market_fee_rs: null,
  commission_pct: null,
  other_known_costs_rs: null,
};

export function createEmptyFarmerCase() {
  const today = new Date().toISOString().slice(0, 10);
  return {
    isDemoData: false,
    farmer_alias: "",
    village_area: "",
    request_id: "",
    district: "Kolar",
    state: "Karnataka",
    commodity: "Tomato",
    variety: "Tomato",
    grade: "Local",
    target_market_id: "",
    quantityValue: "",
    quantityUnit: "kg",
    kgPerCrate: "",
    quantity_kg: null,
    maturity_stage: "unknown",
    harvest_date: today,
    sell_by_date: today,
    cash_urgency: "tomorrow",
    cash_needed_by: today,
    storage_available: false,
    storage_temp_c: "",
    storage_temp_verified: false,
    transport_quotes: CANDIDATE_MARKETS.map((m) => ({
      market_id: m.market_id,
      display_name: m.display_name,
      amount_rs: "",
      source: "unknown",
    })),
    handling_fees_known: false,
    handling_fees_rs: "",
    loading_unloading_rs: "",
    market_fee_rs: "",
    commission_pct: "",
    other_known_costs_rs: "",
    unknown_costs: ["commission", "market_fee"],
  };
}
