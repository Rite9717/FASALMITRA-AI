const API_BASE = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");

async function requestJson(path, { method = "GET", params = {}, body } = {}) {
  const url = new URL(`${API_BASE}${path}`, window.location.origin);
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== "") {
      url.searchParams.set(key, String(value));
    }
  });

  const response = await fetch(url.toString(), {
    method,
    headers: {
      Accept: "application/json",
      ...(body !== undefined ? { "Content-Type": "application/json" } : {}),
    },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });

  if (!response.ok) {
    let detail = `Request failed (${response.status})`;
    try {
      const errBody = await response.json();
      detail = errBody?.detail?.message || errBody?.detail || detail;
    } catch {
      // Keep generic HTTP error message if body is not JSON.
    }
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  return response.json();
}

export function fetchMarkets({
  commodity = "Tomato",
  district = "Kolar",
  variety,
  asOfDate,
  staleAfterDays,
} = {}) {
  return requestJson("/api/v1/markets", {
    params: {
      commodity,
      district,
      variety: variety && variety !== "All" ? variety : undefined,
      as_of_date: asOfDate,
      stale_after_days: staleAfterDays,
    },
  });
}

export function fetchMarketPrices({
  marketId,
  commodity = "Tomato",
  district = "Kolar",
  variety,
  grade,
  fromDate,
  toDate,
  asOfDate,
  limit = 60,
} = {}) {
  return requestJson("/api/v1/prices", {
    params: {
      market_id: marketId,
      commodity,
      district,
      variety: variety && variety !== "All" ? variety : undefined,
      grade: grade && grade !== "All" ? grade : undefined,
      from_date: fromDate,
      to_date: toDate,
      as_of_date: asOfDate,
      limit,
    },
  });
}

export function fetchTrends({
  commodity = "Tomato",
  district = "Kolar",
  variety = "Tomato",
  grade,
  includeAliases = true,
  asOfDate,
  staleAfterDays,
} = {}) {
  return requestJson("/api/v1/trends", {
    params: {
      commodity,
      district,
      variety: variety && variety !== "All" ? variety : "Tomato",
      grade: grade && grade !== "All" ? grade : undefined,
      include_aliases: includeAliases,
      as_of_date: asOfDate,
      stale_after_days: staleAfterDays,
    },
  });
}

export function postOptimise(payload) {
  return requestJson("/api/v1/optimise", {
    method: "POST",
    body: payload,
  });
}

export function postForecast({
  marketId,
  commodity = "Tomato",
  district = "Kolar",
  variety = "Tomato",
  grade,
  asOfDate,
} = {}) {
  return requestJson("/api/v1/forecast", {
    method: "POST",
    body: {
      market_id: marketId,
      commodity,
      district,
      variety: variety && variety !== "All" ? variety : "Tomato",
      grade: grade && grade !== "All" ? grade : undefined,
      as_of_date: asOfDate,
      horizon: 1,
    },
  });
}

export function postPerishability(payload) {
  return requestJson("/api/v1/perishability", {
    method: "POST",
    body: payload,
  });
}

export function postRecommendation(payload) {
  return requestJson("/api/v1/recommendation", {
    method: "POST",
    body: payload,
  });
}

export function postAgentChat(payload) {
  return requestJson("/api/v1/agent/chat", {
    method: "POST",
    body: payload,
  });
}

export function fetchServiceOptions({ serviceType, area } = {}) {
  return requestJson("/api/v1/service-options", {
    params: { service_type: serviceType, area },
  });
}

export function postQuoteRequest(payload) {
  return requestJson("/api/v1/quote-requests", {
    method: "POST",
    body: payload,
  });
}

export function postVoiceWebhook(payload) {
  return requestJson("/api/v1/voice-webhook", {
    method: "POST",
    body: payload,
  });
}

export function fetchLatestVoiceSession() {
  return requestJson("/api/v1/voice-latest");
}

export function startLyzrVoiceSession(payload = {}) {
  return requestJson("/api/v1/voice-livekit/start", {
    method: "POST",
    body: payload,
  });
}

export function endLyzrVoiceSession(roomName) {
  return requestJson("/api/v1/voice-livekit/end", {
    method: "POST",
    body: { roomName },
  });
}

export function postRipeningRisk(payload) {
  return requestJson("/api/v1/ripening-risk", {
    method: "POST",
    body: payload,
  });
}

export function syncMarkets({ force = false } = {}) {
  return requestJson("/api/v1/markets/sync", {
    method: "POST",
    params: { force },
  });
}

export function fetchSavedDecisions(limit = 50) {
  return requestJson("/api/v1/decisions", {
    params: { limit },
  });
}

export function saveDecision(payload) {
  return requestJson("/api/v1/decisions", {
    method: "POST",
    body: payload,
  });
}
