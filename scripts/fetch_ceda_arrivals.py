"""Fetch historical Kolar & Chickkaballapura Tomato arrival quantities via CEDA REST API."""

from __future__ import annotations

import datetime as dt
import os
import time
from pathlib import Path

import pandas as pd
import requests
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = PROJECT_ROOT / "data" / "raw" / "ceda_arrivals"
OUT_PARQUET = PROJECT_ROOT / "data" / "processed" / "market_arrivals_ceda.parquet"
OUT_CSV = PROJECT_ROOT / "data" / "processed" / "market_arrivals_ceda.csv"

CEDA_BASE = "https://api.ceda.ashoka.edu.in/v1/agmarknet"
COMMODITY_TOMATO_ID = 78
STATE_KARNATAKA_ID = 29

# Verified via POST /v1/agmarknet/markets (indicator="quantity")
DISTRICT_MARKETS: dict[int, dict[str, object]] = {
    581: {
        "district_name": "Kolar",
        "markets": {
            120: ("Kolar", "KOLAR_APMC"),
            514: ("Malur", "MALUR_APMC"),
            515: ("Srinivasapur", "SRINIVASAPUR_APMC"),
            516: ("Gowribidanoor", "GOWRIBIDANOOR_APMC"),
            771: ("Chintamani", "CHINTAMANI_APMC"),
            772: ("Bangarpet", "BANGARPET_APMC"),
            1767: ("Mulabagilu", "MULBAGAL_APMC"),
        },
    },
    582: {
        "district_name": "Chikkaballapura",
        "markets": {
            770: ("Chickkaballapura", "CHICKKABALLAPURA_APMC"),
        },
    },
}


def _post_with_retry(
    url: str,
    headers: dict[str, str],
    payload: dict[str, object],
    *,
    timeout: int = 45,
) -> dict[str, object] | None:
    delay = 3.0
    for attempt in range(5):
        resp = requests.post(url, headers=headers, json=payload, timeout=timeout)
        if resp.status_code == 200:
            return resp.json()
        if resp.status_code == 429:
            retry_hdr = resp.headers.get("Retry-After")
            wait_s = 190.0
            try:
                body = resp.json()
                if isinstance(body, dict) and "retryAfter" in body:
                    wait_s = max(10.0, float(body["retryAfter"]) / 1000.0 + 5.0)
            except Exception:
                pass
            if retry_hdr and retry_hdr.isdigit():
                wait_s = max(wait_s, float(retry_hdr) + 5.0)
            print(f"  429 rate limited; waiting {wait_s:.0f}s for window reset...")
            time.sleep(wait_s)
            continue
        if resp.status_code >= 500:
            print(f"  HTTP {resp.status_code} ({resp.text[:120]}); retrying in {delay:.0f}s...")
            time.sleep(delay)
            delay *= 2
            continue
        # e.g. 404 / 400 No data
        print(f"  HTTP {resp.status_code}: {resp.text[:160]}")
        return None
    return None


def _normalize_cached_df(df: pd.DataFrame) -> pd.DataFrame:
    """Normalize either CEDA API CSVs or CEDA web-export CSVs to canonical arrivals schema."""
    allowed_markets: dict[int, tuple[int, str, str, str]] = {}
    for dist_id, meta in DISTRICT_MARKETS.items():
        dname = str(meta["district_name"])
        for mid, (mname, canon) in meta["markets"].items():  # type: ignore[attr-defined]
            allowed_markets[int(mid)] = (dist_id, dname, mname, canon)

    if {"t", "market_id", "qty"}.issubset(df.columns):
        work = df.copy()
        work["ceda_market_id"] = pd.to_numeric(work["market_id"], errors="coerce")
        work = work[work["ceda_market_id"].isin(allowed_markets.keys())].copy()
        if work.empty:
            return pd.DataFrame()
        work["ceda_market_id"] = work["ceda_market_id"].astype(int)
        work["report_date"] = pd.to_datetime(work["t"]).dt.date.astype(str)
        work["arrivals_quantity"] = pd.to_numeric(work["qty"], errors="coerce")
        work = work.dropna(subset=["arrivals_quantity"]).copy()
        work["ceda_district_id"] = work["ceda_market_id"].map(lambda m: allowed_markets[m][0])
        work["district_name"] = work["ceda_market_id"].map(lambda m: allowed_markets[m][1])
        work["market_name"] = work["ceda_market_id"].map(lambda m: allowed_markets[m][2])
        work["canonical_market_id"] = work["ceda_market_id"].map(lambda m: allowed_markets[m][3])
        work["arrivals_unit"] = "Tonnes"
        work["source_name"] = "CEDA / AGMARKNET"
        return (
            work.groupby(
                [
                    "report_date",
                    "ceda_district_id",
                    "district_name",
                    "ceda_market_id",
                    "market_name",
                    "canonical_market_id",
                    "arrivals_unit",
                    "source_name",
                ],
                as_index=False,
            )["arrivals_quantity"]
            .sum()
        )

    return df


def fetch_all_years(start_year: int = 2002, end_year: int = 2025) -> pd.DataFrame:
    load_dotenv(PROJECT_ROOT / ".env")
    api_key = os.getenv("CEDA_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("CEDA_API_KEY missing in .env")

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    all_frames: list[pd.DataFrame] = []

    today = dt.date(2026, 12, 11)
    for year in range(start_year, end_year + 1):
        start_d = dt.date(year, 1, 1) if year > 2002 else dt.date(2002, 3, 14)
        end_d = min(dt.date(year, 12, 31), today)
        if start_d > end_d:
            continue

        year_csv = RAW_DIR / f"kolar_tomato_arrivals_{year}.csv"
        if year_csv.is_file() and year < 2026:
            cached = _normalize_cached_df(pd.read_csv(year_csv))
            if not cached.empty:
                all_frames.append(cached)
            print(f"{year}: loaded cached {len(cached)} rows")
            continue

        year_rows: list[dict[str, object]] = []
        for dist_id, meta in DISTRICT_MARKETS.items():
            markets_map: dict[int, tuple[str, str]] = meta["markets"]  # type: ignore[assignment]
            payload = {
                "commodity_id": COMMODITY_TOMATO_ID,
                "state_id": STATE_KARNATAKA_ID,
                "district_id": [dist_id],
                "market_id": list(markets_map.keys()),
                "from_date": start_d.isoformat(),
                "to_date": end_d.isoformat(),
            }
            res = _post_with_retry(f"{CEDA_BASE}/quantities", headers, payload)
            data = (res or {}).get("output", {}).get("data", []) if res else []
            for item in data:
                mid = int(item["market_id"])
                mname, canon = markets_map.get(mid, (str(mid), str(mid)))
                year_rows.append(
                    {
                        "report_date": str(item["date"])[:10],
                        "ceda_district_id": dist_id,
                        "district_name": str(meta["district_name"]),
                        "ceda_market_id": mid,
                        "market_name": mname,
                        "canonical_market_id": canon,
                        "arrivals_quantity": float(item["quantity"]),
                        "arrivals_unit": "Tonnes",
                        "source_name": "CEDA / AGMARKNET",
                    }
                )
            time.sleep(5.0)

        year_df = pd.DataFrame(year_rows)
        if not year_df.empty:
            year_df.to_csv(year_csv, index=False)
            all_frames.append(year_df)
        print(f"{year} ({start_d}..{end_d}): fetched {len(year_df)} rows")

    if not all_frames:
        return pd.DataFrame()

    combined = pd.concat(all_frames, ignore_index=True)
    combined["report_date"] = pd.to_datetime(combined["report_date"]).dt.date
    combined = (
        combined.drop_duplicates(subset=["report_date", "ceda_market_id"])
        .sort_values(["report_date", "market_name"])
        .reset_index(drop=True)
    )
    OUT_PARQUET.parent.mkdir(parents=True, exist_ok=True)
    combined.to_parquet(OUT_PARQUET, index=False)
    combined.to_csv(OUT_CSV, index=False)
    print(
        f"Saved {len(combined):,} rows ({combined['report_date'].min()} -> "
        f"{combined['report_date'].max()}) to {OUT_PARQUET.name}"
    )
    return combined


if __name__ == "__main__":
    fetch_all_years()
