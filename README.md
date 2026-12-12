# FasalMitra AI (Kolar Tomato Pilot)

Decision-support assistant that compares nearby tomato markets using dated AGMARKNET observations, farmer-specific costs, and rule-based perishability risk flags.

## Project Structure & Ownership

```text
FASALMITRA-AI/
├── README.md
├── .env.example                 # Copy to .env for local config (never commit .env)
├── .gitignore
├── pyproject.toml
├── backend/                     # Person A (API, services, ML) + Person B (agents/)
│   ├── requirements.txt
│   └── app/
│       ├── main.py              # FastAPI entrypoint & /health
│       ├── core/config.py       # Env settings & freshness thresholds
│       ├── api/v1/              # HTTP endpoints (markets, prices, ...)
│       ├── schemas/             # Pydantic request/response contracts
│       ├── services/            # Freshness, market, cost, perishability logic
│       ├── repositories/        # Parquet/CSV canonical data access
│       └── agents/              # Person B: Lyzr client, prompts, output validation
├── frontend/                    # Person B: mobile-first React/Vite UI
│   └── src/
│       ├── pages/               # Intake, comparison, calculation, recommendation
│       ├── components/          # Reusable UI cards, inputs, warning banners
│       ├── services/            # Backend API client
│       ├── i18n/                # EN / KN / HI dictionaries
│       └── data/                # Clearly marked demo scenarios
├── data/
│   ├── raw/                     # Immutable raw downloads (do not edit/save outputs here)
│   ├── interim/                 # Quality reports and intermediate exports
│   ├── processed/               # Canonical tables from scripts/ingest_prices.py
│   └── reference/               # Coordinates, market aliases, contacts, crop rules
├── docs/
│   ├── api_contract.md          # Shared Person A <-> Person B API contract
│   ├── field_research/          # Anonymised interview notes (no PII/secrets)
│   └── demo_assets/             # Wireframes, screenshots, demo scripts
├── notebooks/                   # Exploratory & audit Jupyter notebooks
├── models/                      # Versioned forecast artifacts & metrics JSON
├── scripts/                     # Reproducible CLI pipelines (ingest_prices.py, etc.)
└── tests/                       # Unit & API tests (pytest / unittest)
```

## Quick Start (Backend & Data)

```bash
# 1. Regenerate canonical dataset from raw AGMARKNET Excel
./venv/bin/python scripts/ingest_prices.py

# 2. Run API + ingestion + data check tests
pytest -v

# 3. Start FastAPI server
uvicorn backend.app.main:app --reload --port 8000

# 4. Start React Frontend (in a second terminal)
npm run dev --prefix frontend
```

## Demo & Documentation

- API contract: `docs/api_contract.md`
- Hackathon demo script & offline fallback: `docs/demo_script.md`
- Lyzr OpenAPI voice tool setup: `docs/lyzr_voice_openapi_schema.json` & `docs/lyzr_voice_agent_setup.md`
