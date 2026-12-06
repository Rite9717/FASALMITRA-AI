# FasalMitra AI — Frontend (Person B)

Mobile-first, low-literacy UI for the Kolar Tomato pilot.

## Directory Layout
- `src/pages/` — Screens: Intake → Market Comparison → Calculation Breakdown → Recommendation
- `src/components/` — Reusable UI blocks (large tap targets, price/freshness cards, cost inputs, warnings)
- `src/services/` — HTTP clients calling the FastAPI backend (`GET /api/v1/markets`, `GET /api/v1/prices`, etc.)
- `src/i18n/` — Language dictionaries (`en`, `kn`, `hi`)
- `src/data/` — Clearly labelled synthetic/demo farmer cases (never mixed with real API responses)

## Rules
1. Never hardcode market prices, forecasts, or net-realisation math in the frontend.
2. Always display `latest_report_date`, `price_unit` / `display_unit`, and `source.source_name` from the API.
3. Never label delayed/daily AGMARKNET prices as "live".
4. Keep Lyzr / BHASHINI keys in `.env` (never commit secrets).
