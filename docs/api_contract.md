# FasalMitra AI — API Contract

Shared backend/frontend contract between **Person A (Data, ML & Backend)** and **Person B (Agentic AI & Product)**.

## Implemented Endpoints (Day 4)

### `GET /health`
Verifies service status and whether the canonical dataset is loaded.

### `GET /api/v1/markets`
Lists markets with latest dated price observations, explicit units, freshness, and quality flags.

- **Query parameters**:
  - `commodity` (default: `Tomato`)
  - `district` (default: `Kolar`)
  - `variety` (optional, e.g. `Tomato`, `Hybrid`)
  - `report_date` (optional, `YYYY-MM-DD`)
  - `as_of_date` (optional, `YYYY-MM-DD`, defaults to today IST)
  - `stale_after_days` (optional integer, defaults to `FRESHNESS_STALE_AFTER_DAYS`)
- **Key response fields**:
  - `markets[]`: `market_id`, `display_name`, `latest_report_date`, `latest_variety`, `latest_grade`, `available_varieties`, `multiple_varieties`, `price_unit` (`Rs/Quintal`), `display_unit` (`Rs/kg`), `latest_*_price_rs_qtl`, `latest_*_price_rs_per_kg` (unrounded), `freshness` (`status`, `is_live: false`, `is_stale`, `age_days`, `display_label`), `source`, `data_quality`
  - `warnings[]`: surface comparability, unknown-variety, or staleness warnings in UI

### `GET /api/v1/prices`
Returns dated wholesale price observations for a specific market.

- **Query parameters**:
  - `market_id` (required, e.g. `KOLAR_APMC` or `Kolar APMC`)
  - `commodity` (default: `Tomato`)
  - `district` (default: `Kolar`)
  - `variety` (optional)
  - `grade` (optional)
  - `from_date`, `to_date` (optional `YYYY-MM-DD`)
  - `as_of_date`, `stale_after_days`, `limit` (default `100`)
- **Error & Edge-Case Behavior**:
  - Unknown `market_id` → `404` (`detail.error = "market_not_found"`, includes `available_markets`)
  - Inverted date range (`from_date > to_date`) → `400` (`detail.error = "invalid_date_range"`)
  - No records / unknown variety → `200` with `data_available: false`, `observations: []`, `available_varieties`, and `warnings`
  - Multiple varieties/grades → `multiple_varieties: true` / `multiple_grades: true` + explicit warning

## Shared Pydantic Schemas (`backend/app/schemas/`)
- `SourceMetadata`: `source_name`, `source_file`, `source_fetched_at`, `source_row_id`
- `FreshnessInfo`: `status` (`recent` | `delayed` | `stale` | `unknown`), `is_live` (`false`), `is_stale`, `age_days`, `latest_report_date`, `as_of_date`, `recent_max_days`, `stale_after_days`, `display_label`
- `MarketSummary` & `MarketsResponse` (`GET /api/v1/markets`)
- `PriceObservation` & `PricesResponse` (`GET /api/v1/prices`)

## Farmer Intake Payload Contract (Section 7.2)

Used by the frontend intake form (`POST /api/v1/optimise` & `POST /api/v1/recommendation` in Days 6–11):

```json
{
  "request_id": "req_demo_kolar_001",
  "district": "Kolar",
  "state": "Karnataka",
  "commodity": "Tomato",
  "variety": "Tomato",
  "grade": "Local",
  "quantity_kg": 2000,
  "maturity_stage": "firm_ripe",
  "harvest_date": "2026-12-03",
  "sell_by_date": "2026-12-04",
  "storage_available": false,
  "cash_needed_by": "2026-12-04",
  "transport_quotes": [
    {"market_id": "KOLAR_APMC", "amount_rs": 250, "source": "synthetic_demo_only"},
    {"market_id": "BANGARPET_APMC", "amount_rs": 650, "source": "synthetic_demo_only"}
  ],
  "unknown_costs": ["commission", "market_fee"]
}
```

### `GET /api/v1/trends` *(Day 5)*
Returns comparable `market × variety × grade` series with verified market alias grouping (`data/reference/market_aliases.csv`) and **7 / 14 / 30-observation** median/min/max trends (explicitly labelled `"observations"`, not `"days"`).

### `POST /api/v1/optimise` *(Day 6)*
Computes gross value, itemized deductions (transport, loading/unloading, market fee, fixed + `%` commission, storage), net realisation (₹ total and ₹/kg harvested using `original_quantity_kg` as denominator), cost completeness (`complete` vs `incomplete`), and constraint-aware option ranking.

### `POST /api/v1/forecast` *(Day 8)*
Returns a gated D+1 (`t+1` calendar day) modal price estimate (`Section 5.7` schema):
- `forecast_status`: `"accepted"` | `"experimental"` | `"baseline_only"` | `"unavailable"`
- Explicitly exposes `last_source_report_date`, `forecast_for_date`, `prediction_p50`, indicative `prediction_p10`/`prediction_p90`, `baseline_mae_rs_per_kg`, `model_mae_rs_per_kg`, `test_sample_count`, and wholesale price disclaimer.

### `POST /api/v1/perishability` *(Day 9)*
Rule-based post-harvest perishability & Wait-1-Day spoilage assessment grounded in NHB Tomato Post-Harvest storage guidance:
- Inputs: `commodity`, `variety`, `maturity_stage`, `harvest_date`, `sell_by_date`, `storage_available`, `storage_temp_c`, `storage_temp_verified`, `wait_days`.
- Returns `risk_band` (`low` | `medium` | `high`), `estimated_spoilage_loss_pct` (0 for `sell_now`), `safe_to_wait`, `recommendation_guidance`, and explicit NHB storage caveat.

### `POST /api/v1/recommendation` *(Days 10–11)*
End-to-end decision engine combining nearby markets, dated price observations, D+1 forecasts, perishability risk, and net realisation optimisation:
- Returns `recommended_option`, `alternatives`, `calculation_breakdown`, `perishability_wait_1_day`, `risks`, `unknowns` (never assumed zero), `evidence`, `approval_required: true`, and `farmer_next_action`.

### Voice & Lyzr Agent Endpoints *(Day 12)*
- `GET /api/v1/voice-advice`: Flat-query decision endpoint designed for Lyzr Voice Agent OpenAPI tool calling (`market_id`, `variety`, `grade`, `quantity_kg`, `maturity_stage`, `cash_urgency`, `storage_available`, `transport_cost_rs`, `language`).
- `POST /api/v1/voice-webhook`: Structured voice data collection webhook returning a concise multilingual `voice_reply`.
- `POST /api/v1/agent/chat`: In-app conversational Q&A backed by `LyzrAgentClient`, with grounded deterministic fallback when `LYZR_API_KEY` / `LYZR_AGENT_ID` are unset or unreachable.

### Service Registry & Consent-Gated Quotes *(Day 13)*
- `GET /api/v1/service-options`: Lists transport, storage, and FPO entries from `data/reference/service_registry.csv` (`synthetic_demo_only` / `demo_placeholder`), with optional `service_type` (`transport` | `storage` | `fpo`) and `area` filters.
- `POST /api/v1/quote-requests`: Requires `farmer_consent: true` (`400` otherwise) and `contact_id` (`404` if unknown). Redacts farmer phone unless `share_farmer_phone: true`, logs an audit record locally, and always returns `status: "demo_request_not_sent"` (`"Demo request — not sent"`).
