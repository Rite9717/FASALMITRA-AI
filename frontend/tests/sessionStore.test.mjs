import assert from "node:assert/strict";
import test from "node:test";
import {
  createEmptyFarmerCase,
  EMPTY_VOICE_SLOTS,
} from "../src/data/sampleFarmerCase.js";
import {
  clearAppSession,
  loadAppSession,
  saveAppSession,
  SESSION_STORAGE_KEY,
} from "../src/utils/sessionStore.js";

function makeMemoryStorage() {
  const store = new Map();
  return {
    getItem(key) {
      return store.has(key) ? store.get(key) : null;
    },
    setItem(key, val) {
      store.set(key, String(val));
    },
    removeItem(key) {
      store.delete(key);
    },
  };
}

const DEFAULTS_CONFIG = {
  lang: "en",
  step: "welcome",
  createEmptyCase: createEmptyFarmerCase,
  emptySlots: EMPTY_VOICE_SLOTS,
  emptyCaptured: {
    language: false,
    market_id: false,
    variety: false,
    grade: false,
    quantity_kg: false,
    maturity_stage: false,
    cash_urgency: false,
    storage_available: false,
    transport_cost_rs: false,
  },
  initialPromptMap: { en: "Ready", hi: "तैयार", kn: "ಸಿದ್ಧ" },
};

test("loadAppSession starts clean without demo data when storage is empty", () => {
  const storage = makeMemoryStorage();
  const state = loadAppSession(DEFAULTS_CONFIG, storage);

  assert.equal(state.lang, "en");
  assert.equal(state.step, "welcome");
  assert.equal(state.formState.isDemoData, false);
  assert.equal(state.formState.quantity_kg, null);
  assert.equal(state.confirmedCase, null);
  assert.deepEqual(state.stepUi.calculation.marketCosts, null);
});

test("saveAppSession and loadAppSession persist user edits, confirmedCase, voiceSession, and stepUi across reloads", () => {
  const storage = makeMemoryStorage();
  const form = createEmptyFarmerCase();
  form.quantityValue = "1500";
  form.quantity_kg = 1500;
  form.variety = "Hybrid";
  form.loading_unloading_rs = "300";
  form.other_known_costs_rs = "250";

  const payload = {
    lang: "hi",
    step: "calculation",
    formState: form,
    confirmedCase: {
      ...form,
      is_demo_data: false,
      quantity_kg: 1500,
    },
    latestRecommendation: { summary: "Sell today at Kolar APMC" },
    voiceSession: {
      ...DEFAULTS_CONFIG,
      slots: { ...EMPTY_VOICE_SLOTS, quantity_kg: 1500, transport_cost_rs: 1500 },
      captured: { ...DEFAULTS_CONFIG.emptyCaptured, quantity_kg: true, transport_cost_rs: true },
      callLang: "hi",
      backendSynced: true,
      syncedAdvice: null,
      baselineCapturedAt: "2026-12-17T21:00:00+05:30",
      messages: [{ role: "agent", text: "Ready" }, { role: "user", text: "1500 kg" }],
    },
    stepUi: {
      markets: { varietyFilter: "Hybrid", selectedMarketId: "BANGARPET_APMC" },
      calculation: {
        marketCosts: [
          {
            market_id: "KOLAR_APMC",
            transport_cost_rs: "1500",
            loading_unloading_rs: "300",
            other_known_costs_rs: "250",
            fees_unknown: false,
          },
        ],
      },
      recommendation: {
        waitDays: 2,
        handlingCond: "bruised",
        decisionNote: "Morning truck",
        farmerApproved: true,
      },
    },
  };

  assert.equal(saveAppSession(payload, storage), true);
  assert.ok(storage.getItem(SESSION_STORAGE_KEY));

  const restored = loadAppSession(DEFAULTS_CONFIG, storage);
  assert.equal(restored.lang, "hi");
  assert.equal(restored.step, "calculation");
  assert.equal(restored.formState.isDemoData, false);
  assert.equal(restored.confirmedCase.quantity_kg, 1500);
  assert.equal(restored.confirmedCase.is_demo_data, false);
  assert.equal(restored.stepUi.markets.selectedMarketId, "BANGARPET_APMC");
  assert.equal(restored.stepUi.calculation.marketCosts[0].transport_cost_rs, "1500");
  assert.equal(restored.stepUi.calculation.marketCosts[0].other_known_costs_rs, "250");
  assert.equal(restored.stepUi.recommendation.waitDays, 2);
  assert.equal(restored.voiceSession.baselineCapturedAt, "2026-12-17T21:00:00+05:30");
});

test("clearAppSession wipes persisted data and never falls back to demo data", () => {
  const storage = makeMemoryStorage();
  saveAppSession(
    {
      lang: "en",
      step: "recommendation",
      formState: { ...createEmptyFarmerCase(), isDemoData: true, quantityValue: "20", quantity_kg: 2000 },
      confirmedCase: { quantity_kg: 2000, is_demo_data: true },
      stepUi: { calculation: { marketCosts: [{ market_id: "KOLAR_APMC", transport_cost_rs: "250" }] } },
    },
    storage
  );

  assert.equal(clearAppSession(storage), true);
  assert.equal(storage.getItem(SESSION_STORAGE_KEY), null);

  const fresh = loadAppSession(DEFAULTS_CONFIG, storage);
  assert.equal(fresh.formState.isDemoData, false);
  assert.equal(fresh.confirmedCase, null);
  assert.equal(fresh.step, "welcome");
});

test("loadAppSession handles corrupt JSON safely", () => {
  const storage = makeMemoryStorage();
  storage.setItem(SESSION_STORAGE_KEY, "{not valid json");
  const restored = loadAppSession(DEFAULTS_CONFIG, storage);
  assert.equal(restored.confirmedCase, null);
  assert.equal(restored.formState.isDemoData, false);
});
