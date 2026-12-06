const API_BASE = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");

async function fetchJson(path, params = {}) {
  const url = new URL(`${API_BASE}${path}`, window.location.origin);
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== "") {
      url.searchParams.set(key, String(value));
    }
  });

  const response = await fetch(url.toString(), {
    headers: { Accept: "application/json" },
  });

  if (!response.ok) {
    let detail = `Request failed (${response.status})`;
    try {
      const errBody = await response.json();
      detail = errBody?.detail?.message || errBody?.detail || detail;
    } catch {
      // Keep generic HTTP error message if body is not JSON.
    }
    throw new Error(detail);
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
  return fetchJson("/api/v1/markets", {
    commodity,
    district,
    variety: variety && variety !== "All" ? variety : undefined,
    as_of_date: asOfDate,
    stale_after_days: staleAfterDays,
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
  return fetchJson("/api/v1/prices", {
    market_id: marketId,
    commodity,
    district,
    variety: variety && variety !== "All" ? variety : undefined,
    grade: grade && grade !== "All" ? grade : undefined,
    from_date: fromDate,
    to_date: toDate,
    as_of_date: asOfDate,
    limit,
  });
}
