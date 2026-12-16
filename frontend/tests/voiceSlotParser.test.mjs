import assert from "node:assert/strict";
import test from "node:test";
import { extractLiveSlotsFromTranscript } from "../src/utils/voiceSlotParser.js";

test("extracts mandi, variety, hindi number qty, maturity, storage, urgency, and transport live", () => {
  const base = {
    market_id: "KOLAR_APMC",
    variety: "Tomato",
    grade: "Local",
    quantity_kg: 2000,
    maturity_stage: "firm_ripe",
    cash_urgency: "tomorrow",
    storage_available: false,
    transport_cost_rs: null,
  };

  const messages = [
    { role: "agent", text: "Namaskara! Which language are you comfortable speaking in?" },
    { role: "user", text: "हिंदी" },
    { role: "agent", text: "आप किस मंडी में टमाटर बेचेंगे?" },
    { role: "user", text: "Bangarpet mandi" },
    { role: "agent", text: "क्या आपके टमाटर स्थानीय हैं या हाइब्रिड?" },
    { role: "user", text: "टमाटर हाइब्रिड हैं" },
    { role: "agent", text: "आपके पास बेचने के लिए लगभग कितने किलो टमाटर हैं?" },
    { role: "user", text: "दो हजार किलो" },
    { role: "agent", text: "टमाटर कितने पके हैं?" },
    { role: "user", text: "मजबूत पके हैं" },
    { role: "agent", text: "क्या आपके पास रात भर ठंडी या छाँव वाली जगह है?" },
    { role: "user", text: "नहीं" },
    { role: "agent", text: "क्या आपको आज ही बेचना है या कल तक इंतज़ार कर सकते हैं?" },
    { role: "user", text: "मुझे आज ही टमाटर बेचना है" },
    { role: "agent", text: "आपका परिवहन खर्च लगभग कितना है?" },
    { role: "user", text: "परिवहन खर्च लगभग एक हजार रुपये है" },
  ];

  const { slots, captured, detectedLang } = extractLiveSlotsFromTranscript(messages, base, "en");
  assert.equal(detectedLang, "hi");
  assert.equal(slots.market_id, "BANGARPET_APMC");
  assert.equal(slots.variety, "Hybrid");
  assert.equal(slots.quantity_kg, 2000);
  assert.equal(slots.maturity_stage, "firm_ripe");
  assert.equal(slots.storage_available, false);
  assert.equal(slots.cash_urgency, "today");
  assert.equal(slots.transport_cost_rs, 1000);

  assert.equal(captured.market_id, true);
  assert.equal(captured.variety, true);
  assert.equal(captured.quantity_kg, true);
  assert.equal(captured.storage_available, true);
  assert.equal(captured.cash_urgency, true);
  assert.equal(captured.transport_cost_rs, true);
});

test("extracts 1500 kg and 1500 rupees transport cleanly even from empty base or single sentence", () => {
  const emptyBase = {
    market_id: null,
    variety: null,
    grade: null,
    quantity_kg: null,
    maturity_stage: null,
    cash_urgency: null,
    storage_available: null,
    transport_cost_rs: null,
  };

  const multiTurn = [
    { role: "agent", text: "Which mandi near Kolar are you planning to visit?" },
    { role: "user", text: "Kolar" },
    { role: "agent", text: "How many kilograms of tomatoes do you have to sell?" },
    { role: "user", text: "I have 1500 kgs of tomato available to sell" },
    { role: "agent", text: "What will your lorry fare be?" },
    { role: "user", text: "transport cost of around 1500 rupees" },
  ];
  const res1 = extractLiveSlotsFromTranscript(multiTurn, emptyBase, "en");
  assert.equal(res1.slots.market_id, "KOLAR_APMC");
  assert.equal(res1.slots.quantity_kg, 1500);
  assert.equal(res1.slots.transport_cost_rs, 1500);
  assert.equal(res1.captured.quantity_kg, true);
  assert.equal(res1.captured.transport_cost_rs, true);

  const singleTurn = [
    { role: "user", text: "1500 kg of tomato at Bangarpet and transport cost around 1500 rupees" },
  ];
  const res2 = extractLiveSlotsFromTranscript(singleTurn, emptyBase, "en");
  assert.equal(res2.slots.market_id, "BANGARPET_APMC");
  assert.equal(res2.slots.quantity_kg, 1500);
  assert.equal(res2.slots.transport_cost_rs, 1500);
});
