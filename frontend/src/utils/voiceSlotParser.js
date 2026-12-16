const MARKET_PATTERNS = [
  { id: "BANGARPET_APMC", patterns: ["bangar", "बंगार", "ಬಂಗಾರ"] },
  { id: "SRINIVASAPUR_APMC", patterns: ["srinivas", "श्रीनिवास", "ಶ್ರೀನಿವಾಸ"] },
  { id: "MULBAGAL_APMC", patterns: ["mulbag", "mulabag", "मुलबाग", "ಮುಳಬಾಗಿ", "ಮುಲಬಾಗಿ"] },
  { id: "MALUR_APMC", patterns: ["malur", "मालूर", "ಮಾಲೂರು"] },
  { id: "CHINTAMANI_APMC", patterns: ["chintamani", "चिंतामणि", "ಚಿಂತಾಮಣಿ"] },
  { id: "CHICKKABALLAPURA_APMC", patterns: ["chikkaball", "chickkaball", "चिकबल्लापुर", "ಚಿಕ್ಕಬಳ್ಳಾಪುರ"] },
  { id: "GOWRIBIDANOOR_APMC", patterns: ["gowribidan", "गौरीबिदनूर", "ಗೌರಿಬಿದನೂರು"] },
  { id: "BHAGEPALLI_APMC", patterns: ["bhagepalli", "bagepalli", "बागेपल्ली", "ಭಾಗೇಪಲ್ಲಿ"] },
  { id: "KOLAR_APMC", patterns: ["kolar", "कोलार", "ಕೋಲಾರ"] },
];

const NUMBER_WORDS = {
  // Hindi
  एक: 1,
  दो: 2,
  तीन: 3,
  चार: 4,
  पांच: 5,
  पाँच: 5,
  छह: 6,
  सात: 7,
  आठ: 8,
  नौ: 9,
  दस: 10,
  पंद्रह: 15,
  बीस: 20,
  पच्चीस: 25,
  तीस: 30,
  चालीस: 40,
  पचास: 50,
  साठ: 60,
  सत्तर: 70,
  अस्सी: 80,
  नब्बे: 90,
  सौ: 100,
  हजार: 1000,
  हज़ार: 1000,
  // English
  one: 1,
  two: 2,
  three: 3,
  four: 4,
  five: 5,
  six: 6,
  seven: 7,
  eight: 8,
  nine: 9,
  ten: 10,
  eleven: 11,
  twelve: 12,
  thirteen: 13,
  fourteen: 14,
  fifteen: 15,
  sixteen: 16,
  seventeen: 17,
  eighteen: 18,
  nineteen: 19,
  twenty: 20,
  thirty: 30,
  forty: 40,
  fifty: 50,
  sixty: 60,
  seventy: 70,
  eighty: 80,
  ninety: 90,
  hundred: 100,
  thousand: 1000,
};

function parseLooseNumber(text) {
  const digitMatch = text.replace(/,/g, "").match(/(\d+(?:\.\d+)?)/);
  if (digitMatch) {
    return Number(digitMatch[1]);
  }
  const tokens = text
    .toLowerCase()
    .replace(/[-]/g, " ")
    .trim()
    .split(/\s+/);
  let total = 0;
  let current = 0;
  let matched = false;
  for (const rawTok of tokens) {
    const tok = rawTok.replace(/[.,!?]/g, "");
    const val = NUMBER_WORDS[tok];
    if (!val) continue;
    matched = true;
    if (val === 100 || val === 1000) {
      current = (current || 1) * val;
      if (val === 1000) {
        total += current;
        current = 0;
      }
    } else {
      current += val;
    }
  }
  const result = total + current;
  return matched && result > 0 ? result : null;
}

function extractUnitAnchoredNumber(text, unitRegexBefore, unitRegexAfter) {
  const clean = text.replace(/,/g, "");
  if (unitRegexAfter) {
    const afterMatch = clean.match(unitRegexAfter);
    if (afterMatch && afterMatch[1]) {
      const n = parseLooseNumber(afterMatch[1]);
      if (n !== null) return n;
    }
  }
  if (unitRegexBefore) {
    const beforeMatch = clean.match(unitRegexBefore);
    if (beforeMatch && beforeMatch[1]) {
      const n = parseLooseNumber(beforeMatch[1]);
      if (n !== null) return n;
    }
  }
  return null;
}

function detectAgentTopic(agentText) {
  const lower = (agentText || "").toLowerCase();
  if (!lower) return null;
  if (
    lower.includes("which language") ||
    lower.includes("किस भाषा") ||
    lower.includes("ಯಾವ ಭಾಷೆ")
  ) {
    return "language";
  }
  if (
    lower.includes("which mandi") ||
    lower.includes("किस मंडी") ||
    lower.includes("कौन सी मंडी") ||
    lower.includes("ಯಾವ ಮಂಡಿ")
  ) {
    return "market";
  }
  if (
    lower.includes("local or hybrid") ||
    lower.includes("desi") ||
    lower.includes("स्थानीय") ||
    lower.includes("हाइब्रिड") ||
    lower.includes("ಲೋಕಲ್")
  ) {
    return "variety";
  }
  if (lower.includes("grade") || lower.includes("ग्रेड") || lower.includes("ಗುಣಮಟ್ಟ")) {
    return "grade";
  }
  if (
    lower.includes("kilogram") ||
    lower.includes("crates") ||
    lower.includes("कितने किलो") ||
    lower.includes("कितने टमाटर") ||
    lower.includes("ಎಷ್ಟು ಕೆ.ಜಿ")
  ) {
    return "quantity";
  }
  if (
    lower.includes("how ripe") ||
    lower.includes("mature green") ||
    lower.includes("कितने पके") ||
    lower.includes("स्थिति") ||
    lower.includes("ಎಷ್ಟು ಹಣ್ಣಾಗಿದೆ")
  ) {
    return "maturity";
  }
  if (
    lower.includes("storage") ||
    lower.includes("shaded") ||
    lower.includes("ठंडी") ||
    lower.includes("छाँव") ||
    lower.includes("रखने") ||
    lower.includes("ಸಂಗ್ರಹಣೆ") ||
    lower.includes("ನೆರಳಿನ")
  ) {
    return "storage";
  }
  if (
    lower.includes("transport") ||
    lower.includes("lorry") ||
    lower.includes("tempo") ||
    lower.includes("vehicle") ||
    lower.includes("fare") ||
    lower.includes("cartage") ||
    lower.includes("shipping") ||
    lower.includes("delivery cost") ||
    lower.includes("travel cost") ||
    lower.includes("गाड़ी") ||
    lower.includes("टेम्पो") ||
    lower.includes("परिवहन") ||
    lower.includes("भाड़ा") ||
    lower.includes("किराया") ||
    lower.includes("खर्च") ||
    lower.includes("ಬಾಡಿಗೆ") ||
    lower.includes("ವೆಚ್ಚ") ||
    lower.includes("ಸಾಗಣೆ")
  ) {
    return "transport";
  }
  if (
    lower.includes("wait") ||
    lower.includes("today") ||
    lower.includes("आज") ||
    lower.includes("इंतज़ार") ||
    lower.includes("रुक") ||
    lower.includes("ಕಾಯ")
  ) {
    return "urgency";
  }
  return null;
}

export function extractLiveSlotsFromTranscript(messages, baseSlots, initialLang = "en") {
  const slots = { ...baseSlots };
  const captured = {
    language: false,
    market_id: false,
    variety: false,
    grade: false,
    quantity_kg: false,
    maturity_stage: false,
    cash_urgency: false,
    storage_available: false,
    transport_cost_rs: false,
  };
  let detectedLang = initialLang;
  let activeTopic = null;

  for (const msg of messages || []) {
    const text = (msg?.text || "").trim();
    if (!text) continue;
    const lower = text.toLowerCase();

    if (msg.role === "agent") {
      const topic = detectAgentTopic(text);
      if (topic) activeTopic = topic;
      continue;
    }

    if (msg.role !== "user") continue;

    // 1. Language detection
    if (lower.includes("hindi") || lower.includes("हिंदी") || lower.includes("हिन्दी") || /[\u0900-\u097F]/.test(text)) {
      detectedLang = "hi";
      captured.language = true;
    } else if (lower.includes("kannad") || lower.includes("ಕನ್ನಡ") || /[\u0C80-\u0CFF]/.test(text)) {
      detectedLang = "kn";
      captured.language = true;
    } else if (lower.includes("english") || activeTopic === "language") {
      if (lower.includes("telugu") || lower.includes("तेलुगु")) {
        detectedLang = "te";
      } else if (lower.includes("tamil") || lower.includes("तमिल")) {
        detectedLang = "ta";
      } else if (lower.includes("english") || lower.includes("अंग्रेजी") || lower.includes("अंग्रेज़ी")) {
        detectedLang = "en";
      }
      captured.language = true;
    }

    // 2. Market detection
    for (const m of MARKET_PATTERNS) {
      if (m.patterns.some((p) => lower.includes(p))) {
        slots.market_id = m.id;
        captured.market_id = true;
        break;
      }
    }

    // 3. Variety & Grade
    if (lower.includes("hybrid") || lower.includes("हाइब्रिड") || lower.includes("ಹೈಬ್ರಿಡ್")) {
      slots.variety = "Hybrid";
      captured.variety = true;
    } else if (lower.includes("local") || lower.includes("desi") || lower.includes("देसी") || lower.includes("लोकल") || lower.includes("स्थानीय") || lower.includes("ದೇಸಿ") || lower.includes("ಲೋಕಲ್")) {
      slots.variety = "Tomato";
      captured.variety = true;
      if (activeTopic === "grade" || !captured.grade) {
        slots.grade = "Local";
        captured.grade = true;
      }
    }
    if (lower.includes("faq")) {
      slots.grade = "FAQ";
      captured.grade = true;
    } else if (lower.includes("medium") || lower.includes("मीडियम") || lower.includes("ಮಧ್ಯಮ")) {
      slots.grade = "Medium";
      captured.grade = true;
    } else if (lower.includes("large") || lower.includes("बड़ा") || lower.includes("ದೊಡ್ಡ")) {
      slots.grade = "Large";
      captured.grade = true;
    } else if (lower.includes("small") || lower.includes("छोट") || lower.includes("ಸಣ್ಣ")) {
      slots.grade = "Small";
      captured.grade = true;
    }

    // 4. Maturity stage
    if (lower.includes("mature green") || lower.includes("green") || lower.includes("कच्च") || lower.includes("हर") || lower.includes("ಹಸಿರು")) {
      slots.maturity_stage = "mature_green";
      captured.maturity_stage = true;
    } else if (lower.includes("turning") || lower.includes("पलट") || lower.includes("हल्का लाल") || lower.includes("ತಿಳಿ")) {
      slots.maturity_stage = "turning";
      captured.maturity_stage = true;
    } else if (lower.includes("overripe") || lower.includes("over ripe") || lower.includes("नरम") || lower.includes("ज़्यादा पका") || lower.includes("अधिक पक") || lower.includes("ಹೆಚ್ಚು ಹಣ್ಣು")) {
      slots.maturity_stage = "overripe";
      captured.maturity_stage = true;
    } else if (lower.includes("firm") || lower.includes("मजबूत") || lower.includes("सख्त") || lower.includes("पके") || lower.includes("ಗಟ್ಟಿ")) {
      slots.maturity_stage = "firm_ripe";
      captured.maturity_stage = true;
    }

    // 5. Quantity vs Transport numeric extraction (supports multi-number sentences)
    const hasQtyUnit =
      lower.includes("kg") ||
      lower.includes("kilo") ||
      lower.includes("किलो") ||
      lower.includes("ಕೆ.ಜಿ") ||
      lower.includes("quintal") ||
      lower.includes("qtl") ||
      lower.includes("क्विंटल") ||
      lower.includes("ಕ್ವಿಂಟಾಲ್") ||
      lower.includes("crate") ||
      lower.includes("क्रेट") ||
      lower.includes("ಕ್ರೇಟ್") ||
      lower.includes("ton") ||
      lower.includes("टन");
    const hasTransportUnit =
      lower.includes("rupee") ||
      lower.includes("rs") ||
      lower.includes("₹") ||
      lower.includes("रुप") ||
      lower.includes("भाड़") ||
      lower.includes("किराया") ||
      lower.includes("खर्च") ||
      lower.includes("transport") ||
      lower.includes("lorry") ||
      lower.includes("tempo") ||
      lower.includes("fare") ||
      lower.includes("गाड़ी");

    const num = parseLooseNumber(text);
    const anchoredQtyNum = hasQtyUnit
      ? extractUnitAnchoredNumber(
          text,
          null,
          /(\d+(?:\.\d+)?)\s*(?:kgs?|kilos?|kilograms?|quintals?|qtls?|crates?|tons?|किलो|क्विंटल|क्रेट|टन|ಕೆ\.ಜಿ|ಕ್ವಿಂಟಾಲ್|ಕ್ರೇಟ್)/i
        ) ?? num
      : null;

    if (hasQtyUnit || (activeTopic === "quantity" && num !== null && !hasTransportUnit)) {
      const qtyVal = anchoredQtyNum ?? num;
      if (qtyVal !== null && qtyVal > 0) {
        let kg = qtyVal;
        if (lower.includes("quintal") || lower.includes("qtl") || lower.includes("क्विंटल") || lower.includes("ಕ್ವಿಂಟಾಲ್")) {
          kg = qtyVal * 100;
        } else if (lower.includes("crate") || lower.includes("क्रेट") || lower.includes("ಕ್ರೇಟ್")) {
          kg = qtyVal * 25;
        } else if (lower.includes("ton") || lower.includes("टन")) {
          kg = qtyVal * 1000;
        }
        slots.quantity_kg = Math.round(kg);
        captured.quantity_kg = true;
      }
    }

    const anchoredTransportNum = hasTransportUnit
      ? extractUnitAnchoredNumber(
          text,
          /(?:transport|lorry|tempo|fare|cost|rs\.?|₹|rupees?|परिवहन|खर्च|किराया|भाड़ा)[^\d]{0,24}(\d+(?:\.\d+)?)/i,
          /(\d+(?:\.\d+)?)\s*(?:rs\.?|₹|rupees?|रुपये|रुपए|रुप|ರೂಪಾಯಿ)/i
        ) ?? (!hasQtyUnit ? num : null)
      : null;

    if (
      activeTopic === "transport" &&
      (lower.includes("unknown") || lower.includes("नहीं पता") || lower.includes("पता नहीं") || lower.includes("ತಿಳಿದಿಲ್ಲ"))
    ) {
      slots.transport_cost_rs = null;
      captured.transport_cost_rs = true;
    } else if (hasTransportUnit || (activeTopic === "transport" && num !== null && !hasQtyUnit)) {
      const tVal = anchoredTransportNum ?? (!hasQtyUnit ? num : null);
      if (tVal !== null && tVal >= 0) {
        slots.transport_cost_rs = Math.round(tVal);
        captured.transport_cost_rs = true;
      }
    }

    // 6. Storage availability
    if (activeTopic === "storage" || lower.includes("storage") || lower.includes("cold") || lower.includes("ठंड") || lower.includes("छाँव") || lower.includes("रखने")) {
      if (lower.includes("no") || lower.includes("नहीं") || lower.includes("ಇಲ್ಲ")) {
        slots.storage_available = false;
        captured.storage_available = true;
      } else if (lower.includes("yes") || lower.includes("हाँ") || lower.includes("है") || lower.includes("ಹೌದು") || lower.includes("ಇದೆ")) {
        slots.storage_available = true;
        captured.storage_available = true;
      }
    }

    // 7. Cash urgency
    if (activeTopic === "urgency" || lower.includes("आज ही") || lower.includes("sell today") || lower.includes("कल तक") || lower.includes("परसों")) {
      if (lower.includes("today") || lower.includes("आज") || lower.includes("ಇಂದೇ") || lower.includes("ಇಂದು")) {
        slots.cash_urgency = "today";
        captured.cash_urgency = true;
      } else if (lower.includes("flex") || lower.includes("परसों") || lower.includes("2 day") || lower.includes("दो दिन")) {
        slots.cash_urgency = "flexible";
        captured.cash_urgency = true;
      } else if (lower.includes("tomorrow") || lower.includes("कल") || lower.includes("इंतज़ार") || lower.includes("wait") || lower.includes("ನಾಳೆ")) {
        slots.cash_urgency = "tomorrow";
        captured.cash_urgency = true;
      }
    }
  }

  return { slots, captured, detectedLang };
}
