# FasalMitra AI — Data Sources & Provenance

## 1. Primary Market-Price Source (OGD / AGMARKNET)
- **Catalogue:** Government of India Open Government Data (OGD) Platform — *Current daily price of various commodities from various markets (Mandi)* (`https://data.gov.in/catalog/current-daily-price-various-commodities-various-markets-mandi`)
- **Contributed by:** Directorate of Marketing & Inspection (DMI), Ministry of Agriculture and Farmers Welfare (via AGMARKNET).
- **Downloaded Snapshot:** `data/raw/35985678-0d79-46b4-9ed6-6f13308a1d24_32d39daf857dbdd040e2aac9438f333d.xlsx` (`37,511` rows, `Tomato`, `Kolar`, `Karnataka`, `2002-03-14` to `2026-11-26`).
- **Source Unit:** `Rs/Quintal` (`1 quintal = 100 kg`).
- **API Access Check (Day 1–2):** Programmatic calls via `agmarknet` SDK (`https://api.agmarknet.gov.in/v1/daily-price-arrival/report`) failed with `400 TOKEN_OR_CAPTCHA_REQUIRED`; per Section 13 fallback, the official downloaded snapshot is preserved unchanged in `data/raw/` and processed via `scripts/ingest_prices.py`.
- **Arrivals / Traded Quantity:** Absent from the downloaded export; preserved as `null` and excluded from model features.

## 2. Secondary Cross-Check & Reference Sources
- **e-NAM Live Price / Trade Details (`https://enam.gov.in/dashboard/live_price`, `https://enam.gov.in/dashboard/trade-data`):**
  - Programmatic AJAX endpoints returned `500` / HTML pages; per Section 13, used only for manual browser cross-checking and **not** a core MVP dependency.
- **Historical Weather (`Open-Meteo Archive API`, `https://archive-api.open-meteo.com/v1/archive`):**
  - Daily weather (`2002-01-05` to `2026-11-26`, `9,092` days × `9` unique coordinate pairs) saved in `data/raw/weather/*.json` and joined for `At`, `At-1`, `At-2`, and `At-3` in `data/processed/market_prices_with_weather.parquet`.
- **Market Coordinates (`data/reference/market_coordinates.csv`):**
  - Maps the `18` raw market spellings to `9` unique `(latitude, longitude)` locations.
- **Lyzr Studio (Agentic AI):**
  - Configured via `.env` (`LYZR_API_KEY`, `LYZR_AGENT_ID`, `LYZR_API_URL`) outside Git.
