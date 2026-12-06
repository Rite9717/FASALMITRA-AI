"""Generate Day 1 first-pass data audit JSON (`data/interim/data_audit_day1.json`)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.ingest_prices import parse_agmarknet_excel_date

RAW_FILE = (
    PROJECT_ROOT
    / "data"
    / "raw"
    / "35985678-0d79-46b4-9ed6-6f13308a1d24_32d39daf857dbdd040e2aac9438f333d.xlsx"
)
OUT_FILE = PROJECT_ROOT / "data" / "interim" / "data_audit_day1.json"


def generate_day1_audit() -> dict[str, object]:
    raw_df = pd.read_excel(RAW_FILE)
    parsed_dates = pd.to_datetime(
        raw_df["Arrival_Date"].apply(parse_agmarknet_excel_date), errors="coerce"
    )
    tomato_kolar = raw_df[
        (raw_df["Commodity"].astype(str).str.strip().str.lower() == "tomato")
        & (raw_df["District"].astype(str).str.strip().str.lower() == "kolar")
    ]

    payload = {
        "raw_file": RAW_FILE.name,
        "file_size_bytes": RAW_FILE.stat().st_size,
        "format": "xlsx",
        "shape": {"rows": int(raw_df.shape[0]), "columns": int(raw_df.shape[1])},
        "headers": raw_df.columns.tolist(),
        "dtypes": {col: str(dtype) for col, dtype in raw_df.dtypes.items()},
        "missing_values": {col: int(cnt) for col, cnt in raw_df.isna().sum().items()},
        "price_unit_observed": "Rs/Quintal",
        "kolar_tomato_filter": {
            "filtered_rows": int(len(tomato_kolar)),
            "unique_markets": sorted(tomato_kolar["Market"].dropna().astype(str).unique().tolist()),
            "unique_market_count": int(tomato_kolar["Market"].nunique()),
            "unique_varieties": sorted(
                tomato_kolar["Variety"].dropna().astype(str).unique().tolist()
            ),
            "unique_grades": sorted(tomato_kolar["Grade"].dropna().astype(str).unique().tolist()),
            "distinct_report_dates": int(parsed_dates.nunique()),
            "earliest_report_date": parsed_dates.min().strftime("%Y-%m-%d"),
            "latest_report_date": parsed_dates.max().strftime("%Y-%m-%d"),
        },
        "observations": [
            "All 37,511 rows are Commodity=Tomato, District=Kolar, State=Karnataka.",
            "18 raw market strings exist (legacy names through late 2025 + APMC names from Nov 2025 onward).",
            "Arrival_Date had Excel US-locale dd/mm/yyyy date-swaps on 14,777 datetime cells (day<=12), corrected in ingest_prices.py.",
            "Arrivals quantity column is absent from the OGD/AGMARKNET price export.",
            "Agmarknet v1 daily-price-arrival API SDK returns 400 TOKEN_OR_CAPTCHA_REQUIRED; official downloaded Excel snapshot is the primary source.",
        ],
    }

    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


if __name__ == "__main__":
    result = generate_day1_audit()
    print(f"Saved {OUT_FILE}: {result['shape']['rows']:,} rows, {result['kolar_tomato_filter']['unique_market_count']} markets.")
