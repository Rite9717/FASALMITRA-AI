# FasalMitra AI — Kolar Tomato Market & Post-Harvest Decision Assistant

**FasalMitra AI** is a full-stack agricultural decision-support system for tomato farmers in **Kolar district, Karnataka**. Instead of chasing the highest headline mandi price, it compares nearby markets on **true net realisation** (`gross revenue minus transport, handling, fees, commissions, and holding risk`), combines dated **AGMARKNET** market prices with **live Open-Meteo weather forecasts** and a **tomato ripening ML classifier**, and supports **English, Kannada (`ಕನ್ನಡ`), and Hindi (`हिंदी`)** across both a guided web UI and a **live Lyzr + LiveKit voice agent**.

> **Core Safety Principle:** FasalMitra advises — the farmer decides. Unknown costs are never silently assumed to be `₹0`, dated price snapshots are never falsely presented as live quotes, and no sale, booking, loan, or payment is ever executed automatically.

---

## How the Project Works (End-to-End Flow)

```mermaid
flowchart LR
    W["Welcome Screen<br/>(EN / ಕನ್ನಡ / हिंदी)"] --> V["Voice Agent Flow<br/>(LiveKit WebRTC / Browser Mic / Chips)"]
    W --> S1["Step 1: Crop & Cost Intake<br/>(Variety, Grade, Qty, Maturity, Storage, Quotes)"]
    V -->|"POST /api/v1/voice-webhook<br/>GET /api/v1/voice-latest"| S2
    S1 --> S2["Step 2: Nearby Mandis & Trends<br/>(AGMARKNET Prices, Aliases, D+1 Forecast Band)"]
    S2 --> S3["Step 3: Net Return Calculator<br/>(Deductions, Feasibility & Cost Completeness)"]
    S3 --> S4["Step 4: Final Advice & Action<br/>(Sell Now vs Wait, Ripening ML, Lyzr Chat, Demo Quotes)"]
```

### 1. Entry Paths: Welcome Screen & Multilingual Voice Agent
- **Welcome Landing Page ([`WelcomePage.jsx`](frontend/src/pages/WelcomePage.jsx)):** Farmers choose between talking to the **Voice Agent** or filling crop details manually via the 4-step form, with instant language switching across **English**, **Kannada**, and **Hindi**.
- **In-App Voice & Lyzr Studio Integration ([`VoiceAgentPage.jsx`](frontend/src/pages/VoiceAgentPage.jsx)):**
  - **Live Lyzr WebRTC Audio:** Connects directly inside the browser using `livekit-client` via backend proxy routes (`POST /api/v1/voice-livekit/start` and `/end`), keeping `LYZR_API_KEY` server-side while streaming real-time audio and transcripts from the deployed Lyzr Voice Agent (`AssemblyAI STT -> GPT-4o Mini -> ElevenLabs Multilingual v2`).
  - **Offline Browser Voice + Quick Chips:** Guides the farmer through 6 everyday questions (mandi, local/hybrid grade, kg/quintals/crates, ripeness stage, cash urgency/storage, and transport cost) using Web Speech API (`SpeechRecognition` / `speechSynthesis`) plus tap chips and text input.
  - **Two-Way Session Sync (`GET /api/v1/voice-latest`):** Whenever a Lyzr Voice call invokes `GET /api/v1/voice-advice`, `POST /api/v1/voice-webhook`, or an OpenAPI tool call to `POST /api/v1/recommendation`, the backend caches the normalized lot parameters so clicking **Sync Latest Lyzr Call Into App** immediately pre-fills Steps 1–4.

### 2. Canonical Market Data, Freshness & Alias Resolution
- **Ingestion Pipeline ([`scripts/ingest_prices.py`](scripts/ingest_prices.py)):** Normalizes raw Government of India OGD / AGMARKNET Excel exports into [`data/processed/market_prices.parquet`](data/processed/market_prices.parquet) (**`37,511` valid rows**, `2002-03-14` to `2026-11-26`), preserving exact `Rs/Quintal -> Rs/kg` (`÷ 100`, unrounded in backend math) and full row provenance (`source_name`, `report_date`, `source_file`, `source_row_id`).
- **Canonical Market Grouping ([`backend/app/services/aliases.py`](backend/app/services/aliases.py)):** Maps historical spelling variants (e.g., `Kolar` ↔ `KOLAR_APMC`, `Mulabagilu` ↔ `MULBAGAL_APMC`) via [`data/reference/market_aliases.csv`](data/reference/market_aliases.csv) so 7 / 14 / 30-observation historical trends (`GET /api/v1/trends`) remain continuous without losing auditability.
- **Strict Freshness Labelling ([`backend/app/services/freshness.py`](backend/app/services/freshness.py)):** Computes calendar-day age relative to `report_date`:
  - `recent`: `0–2` days
  - `delayed`: `3–7` days
  - `stale`: `> 7` days (never labelled `"live"`)

### 3. D+1 Price Forecasting & "Do No Harm" Baseline Gate
- **Causal Feature Engineering ([`backend/app/ml/features.py`](backend/app/ml/features.py)):** Generates 49 strictly causal features (`<= t`) per `market × variety × grade` series: exact calendar lags (`1, 2, 3, 7, 14` days), 3/7/14/30/90-day rolling stats, intra-day spread, regime ratios, seasonality, and 30-day reporting density.
- **Chronological Backtesting & Baseline Gate ([`scripts/train_forecast.py`](scripts/train_forecast.py), [`models/model_card.json`](models/model_card.json)):**
  - Split: `train` (`21,750` rows, `2002-03-14`–`2020-11-13`), `val` (`4,658` rows, `2020-11-14`–`2023-04-06`), `test` (`4,666` rows, `2023-04-07`–`2026-11-25`).
  - Held-out Test MAE (`Rs/kg`): `baseline_last_observation = 1.8447` (`WAPE = 11.6%`, `sMAPE = 11.4%`), `baseline_trailing_median_3 = 2.1897`, `baseline_trailing_median_7 = 2.7815`, `candidate_ml (hgbr_delta_mae_v2) = 1.8451`; empirical 80% interval coverage `79.34%`. The v2 candidate predicts the *change* from today's price (v1 predicted the level and was biased by −1.06 Rs/kg), and must now beat the best baseline by ≥ 1% MAE to ship, so the gate still selects `baseline_only`. [`scripts/eval_price_feature_ablation.py`](scripts/eval_price_feature_ablation.py) shows CEDA arrivals and weather features do not improve on persistence.
  - Because daily spot prices closely follow a short-term random walk, the inference service ([`backend/app/services/forecast_service.py`](backend/app/services/forecast_service.py)) enforces a baseline gate (`selected_status: "baseline_only"`), shipping `baseline_last_observation` with an 80% empirical prediction band (`prediction_p10` to `prediction_p90`) and explicit freshness/coverage warnings rather than overfit point estimates.

### 4. Deterministic Net Realisation Optimiser
Implemented in [`backend/app/services/optimiser.py`](backend/app/services/optimiser.py):
- **Revenue & Deductions:**
  - `gross_value_rs = saleable_quantity_kg × expected_modal_price_rs_per_kg`
  - `known_deductions_total_rs = transport + loading_unloading + market_fee + commission (fixed or % of gross) + storage + other_known_costs`
  - `net_realisation_rs = gross_value_rs - known_deductions_total_rs`
  - `net_realisation_per_kg = net_realisation_rs / original_quantity_kg` (uses harvested weight in the denominator so holding weight loss lowers per-kg net return fairly).
- **Guardrails:** Missing critical costs (`transport`, `commission`, `market_fee`, or `storage` when waiting) mark `cost_completeness = "incomplete"` instead of substituting `₹0`. Waiting 1 day is automatically flagged infeasible if `cash_urgency == "today"`, `target_sale_date > sell_by_date`, or `storage_available == False`.

### 5. NHB Perishability Rules + Live Weather Ripening ML Model
- **NHB Rule Engine ([`backend/app/services/perishability.py`](backend/app/services/perishability.py)):** Evaluates `mature_green`, `turning`, `firm_ripe`, `overripe`, `unknown`, handling state (`normal`, `bruised`, `wet`), and verified cooling temperatures against National Horticulture Board (NHB) storage guidelines without inventing fake rot percentages.
- **ML Ripening & Live Weather Classifier ([`scripts/train_ripening_model.py`](scripts/train_ripening_model.py), [`backend/app/services/ripening_model.py`](backend/app/services/ripening_model.py), [`backend/app/services/weather_live.py`](backend/app/services/weather_live.py)):**
  - Random Forest classifier (`rf_ripening_nhb_weather_v2`) calibrated against NHB biological thermal/moisture/handling thresholds (including the **chilling-injury lower bound**) over historical Kolar Open-Meteo weather aggregated over the whole holding window (`2002–2026`: `19,617` pre-2023 train rows, `3,989` `2023+` test rows). Held-out accuracy `0.9967` / macro-F1 `0.9951` measure **agreement with the rule-based surrogate labels, not real-world accuracy**.
  - At inference time (`GET`/`POST /api/v1/ripening-risk` and Step 4 UI), fetches **live 4-day Kolar weather forecasts (`D+0` to `D+3`) from Open-Meteo** (`temperature_2m_max`, `temperature_2m_min`, `temperature_2m_mean`, `relative_humidity_2m_mean`, `precipitation_sum`) — falling back cleanly to historical Kolar medians if offline — and outputs `OK_TO_WAIT`, `WAIT_WITH_CAUTION`, or `SELL_TODAY`, probabilities, spoken explanation, and follow-up questions when lot state is missing.

### 6. Consent-Gated Service Directory & Lyzr Manager Q&A
- **Manager Chat Q&A (`POST /api/v1/agent/chat`):** Calls Lyzr's inference endpoint (`https://agent-prod.studio.lyzr.ai/v3/inference/chat/`) via [`LyzrAgentClient`](backend/app/agents/lyzr_client.py) with deterministic recommendation context, falling back to grounded local summaries if unconfigured or offline.
- **Demo Transport / Storage / FPO Directory (`GET /api/v1/service-options`, `POST /api/v1/quote-requests`):** Serves entries from [`data/reference/service_registry.csv`](data/reference/service_registry.csv) (`synthetic_demo_only` / `demo_placeholder`), enforces explicit `farmer_consent = true` (`400` otherwise), redacts unshared farmer phone numbers, appends audit records locally, and always returns `status: "demo_request_not_sent"`.

---

## API Reference

All routes except `/health` are mounted under `/api/v1` (see [`docs/api_contract.md`](docs/api_contract.md) and live Swagger UI at `http://localhost:8000/docs`):

| Method | Path | Purpose |
| :--- | :--- | :--- |
| `GET` | `/health` | Service status & canonical dataset row count |
| `GET` | `/api/v1/markets` | List Kolar markets with latest dated price & freshness badge |
| `GET` | `/api/v1/prices` | Historical & latest price rows filtered by market/variety/grade/date |
| `GET` | `/api/v1/trends` | 7 / 14 / 30-observation trend summary across canonical market aliases |
| `POST` | `/api/v1/forecast` | Gated `D+1` modal price estimate + 80% interval (`p10`/`p50`/`p90`) |
| `POST` | `/api/v1/optimise` | Deterministic net realisation breakdown & constraint-aware ranking |
| `POST` | `/api/v1/perishability` | NHB rule-based post-harvest holding risk assessment |
| `GET` / `POST` | `/api/v1/ripening-risk` | Live Open-Meteo weather + `rf_ripening_nhb_weather_v2` wait risk (`D+0..D+3`) |
| `POST` | `/api/v1/recommendation` | Full decision bundle (forecasts, net math, perishability, ripening ML, evidence) |
| `GET` | `/api/v1/voice-advice` | Flat-query decision + ripening tool endpoint for Voice AI calls |
| `POST` | `/api/v1/voice-webhook` | Structured voice webhook returning normalised request + localised reply |
| `GET` | `/api/v1/voice-latest` | Latest captured voice session parameters for two-way frontend sync |
| `POST` | `/api/v1/voice-livekit/start` & `/end` | Server-side proxy for Lyzr LiveKit WebRTC voice sessions |
| `POST` | `/api/v1/agent/chat` | Follow-up farmer Q&A backed by Lyzr Manager Agent + local fallback |
| `GET` | `/api/v1/service-options` | Filterable demo transport, storage, and FPO contacts |
| `POST` | `/api/v1/quote-requests` | Consent-gated (`farmer_consent=true`) simulated enquiry logger |

---

## Project Structure

```text
FASALMITRA-AI/
├── README.md
├── .env.example                    # Copy to .env (never commit .env)
├── pyproject.toml
├── backend/
│   ├── requirements.txt
│   └── app/
│       ├── main.py                 # FastAPI app, CORS & /health
│       ├── core/config.py          # .env settings & freshness thresholds
│       ├── api/v1/                 # markets, prices, trends, optimise, forecast,
│       │                           # perishability, ripening, recommendation, quote_requests
│       ├── schemas/                # Pydantic v2 request/response contracts
│       ├── services/               # aliases, freshness, market_service, trends, optimiser,
│       │                           # forecast_service, perishability, weather_live,
│       │                           # ripening_model, recommendation, service_registry
│       ├── repositories/           # Cached Parquet/CSV data access
│       ├── ml/features.py          # Causal lag/rolling/seasonality feature builder
│       └── agents/                 # LyzrAgentClient & grounded system prompts
├── frontend/
│   ├── package.json                # React 19, Vite 6, livekit-client
│   └── src/
│       ├── App.jsx                 # Welcome -> Voice / Manual 4-step router
│       ├── pages/                  # WelcomePage, VoiceAgentPage, IntakePage,
│       │                           # MarketComparisonPage, NetCalculationPage, RecommendationPage
│       ├── components/             # MarketCard, PriceHistoryChart, CostFieldGroup, WarningBanner, etc.
│       ├── services/api.js         # Typed fetch helpers for all backend routes
│       ├── i18n/translations.js    # English, Kannada, Hindi dictionaries
│       ├── data/sampleFarmerCase.js# Clearly labelled 20-quintal Kolar demo scenario
│       └── styles/app.css          # Kolar Tomato Harvest theme
├── data/
│   ├── raw/                        # Immutable raw AGMARKNET, Open-Meteo & CEDA files
│   ├── interim/                    # Audit summaries & local demo quote logs (gitignored)
│   ├── processed/                  # Canonical prices, weather lags & CEDA arrivals tables
│   └── reference/                  # market_aliases.csv, market_coordinates.csv, service_registry.csv
├── models/                         # forecast_model.joblib, model_card.json,
│                                   # ripening_risk_model.joblib, ripening_model_card.json
├── scripts/                        # ingest_prices.py, ingest_weather_lags.py, train_forecast.py,
│                                   # train_ripening_model.py, fetch_ceda_arrivals.py, etc.
├── docs/                           # api_contract.md, demo_script.md, data_sources.md,
│                                   # data_audit_day2.md, model_card.md, demo_assets/
└── tests/                          # 52 unit & API tests across 10 test modules
```

---

## Setup & Running Locally

### 1. Environment & Python Setup
```bash
python3 -m venv venv
source venv/bin/activate
pip install -r backend/requirements.txt
cp .env.example .env
```

Key `.env` variables:
- `LYZR_API_KEY`, `LYZR_AGENT_ID`, `LYZR_API_URL` — Enables live **Ask FasalMitra AI** replies and **in-app LiveKit WebRTC voice calling** (`POST /api/v1/voice-livekit/start`). Leave blank for offline deterministic fallback.
- `CEDA_API_KEY` — Optional key used by [`scripts/fetch_ceda_arrivals.py`](scripts/fetch_ceda_arrivals.py) to fetch historical arrival quantities.
- `FRESHNESS_RECENT_MAX_DAYS=2`, `FRESHNESS_STALE_AFTER_DAYS=7` — Freshness threshold defaults.

### 2. Data & Model Pipelines (Optional — Prebuilt Artifacts Included)
```bash
# Regenerate canonical price table from raw AGMARKNET Excel
./venv/bin/python scripts/ingest_prices.py

# Re-train baseline-gated D+1 price forecast bundle
./venv/bin/python scripts/train_forecast.py

# Re-train tomato ripening & live weather classifier
./venv/bin/python scripts/train_ripening_model.py
```

### 3. Start Backend & Frontend
Run in two terminals from the repository root:

```bash
# Terminal 1: FastAPI API (http://localhost:8000, docs at /docs)
source venv/bin/activate
uvicorn backend.app.main:app --reload --port 8000
```

```bash
# Terminal 2: React Frontend (http://localhost:5173)
npm install --prefix frontend
npm run dev --prefix frontend
```

*(Optional for external Lyzr Studio voice calls: expose port `8000` over HTTPS with `ngrok http 8000` and point your Lyzr OpenAPI custom tools to the forwarding URL; see [`docs/demo_script.md`](docs/demo_script.md).)*

### 4. Verify Tests & Production Build
```bash
# Run full backend unit & API test suite (52 tests)
./venv/bin/python -m pytest tests/ -v

# Build production frontend bundle
npm run build --prefix frontend
```

---

## Known Limitations & Guardrails

- **Historical Price Snapshot (`2002-03-14` to `2026-11-26`):** Official AGMARKNET/e-NAM live endpoints are restricted by tokens/CAPTCHAs or server timeouts ([`docs/data_sources.md`](docs/data_sources.md)), so prices reflect the dated canonical snapshot rather than live intraday quotes.
- **Surrogate Ripening Labels:** `rf_ripening_nhb_weather_v2` is calibrated against published NHB post-harvest temperature, humidity, and handling thresholds over historical Kolar weather rather than empirical lab decay trials; its probabilities are uncalibrated and live weather changes only ~3% of predictions (see `weather_sensitivity` in the model card) ([`models/ripening_model_card.json`](models/ripening_model_card.json)).
- **Prototype Service Directory:** Contacts in [`data/reference/service_registry.csv`](data/reference/service_registry.csv) are flagged `synthetic_demo_only` / `demo_placeholder`; all quote submissions return `status: "demo_request_not_sent"`.
