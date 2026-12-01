"""Canonical price ingestion pipeline for FasalMitra AI.

Reads the immutable raw AGMARKNET/OGD Excel export, corrects Excel's
US-locale dd/mm/yyyy date-swap artifact for day<=12 datetime cells,
computes canonical Rs/Quintal and unrounded Rs/kg columns, attaches
source provenance and validation flags, and writes Parquet + CSV outputs.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_RAW_FILE = (
    PROJECT_ROOT
    / "data"
    / "raw"
    / "35985678-0d79-46b4-9ed6-6f13308a1d24_32d39daf857dbdd040e2aac9438f333d.xlsx"
)
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "data" / "processed"

IST = ZoneInfo("Asia/Kolkata")
KILOGRAMS_PER_QUINTAL = 100.0
SOURCE_NAME = "data.gov.in / AGMARKNET"
SOURCE_PRICE_UNIT = "Rs/Quintal"
DEDUP_KEY_COLS = [
    "report_date",
    "state",
    "district",
    "market_raw",
    "commodity",
    "variety",
    "grade",
]


def make_market_id(market_name: str) -> str:
    """Build a stable uppercase identifier from a raw market name."""
    cleaned = re.sub(r"[^A-Za-z0-9]+", "_", market_name.strip()).strip("_")
    return cleaned.upper()


def parse_agmarknet_excel_date(
    value: object,
    *,
    swap_excel_ambiguous_dates: bool = True,
) -> dt.date | None:
    """Parse an Arrival_Date cell from the raw AGMARKNET Excel export.

    Excel stored dd/mm/yyyy dates with day <= 12 as datetime(year, day, month)
    due to US locale import, while day >= 13 stayed as 'dd/mm/YYYY' strings.
    When `swap_excel_ambiguous_dates` is True and `value` is a datetime/Timestamp
    with day <= 12, month and day are swapped back to recover the original date.
    """
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    if pd.isna(value):
        return None

    if isinstance(value, (pd.Timestamp, dt.datetime)):
        year, month, day = value.year, value.month, value.day
        if swap_excel_ambiguous_dates and day <= 12:
            return dt.date(year, day, month)
        return dt.date(year, month, day)

    if isinstance(value, dt.date):
        return value

    text = str(value).strip()
    if not text:
        return None

    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"):
        try:
            return dt.datetime.strptime(text, fmt).date()
        except ValueError:
            continue

    parsed = pd.to_datetime(text, dayfirst=True, errors="coerce")
    if pd.isna(parsed):
        return None
    return parsed.date()


def normalize_market_prices(
    raw_df: pd.DataFrame,
    *,
    source_file: str,
    source_fetched_at: str,
    source_name: str = SOURCE_NAME,
    price_unit: str = SOURCE_PRICE_UNIT,
    swap_excel_ambiguous_dates: bool = True,
) -> pd.DataFrame:
    """Transform raw AGMARKNET dataframe into the canonical market-price table."""
    df = raw_df.copy()
    df.columns = [str(col).strip().lower().replace(" ", "_") for col in df.columns]

    out = pd.DataFrame(index=df.index)
    out["source_name"] = source_name
    out["source_fetched_at"] = source_fetched_at
    out["source_file"] = source_file
    out["source_row_id"] = (df.index + 2).astype(int)

    parsed_dates = df["arrival_date"].apply(
        lambda val: parse_agmarknet_excel_date(
            val, swap_excel_ambiguous_dates=swap_excel_ambiguous_dates
        )
    )
    out["report_date"] = pd.to_datetime(parsed_dates, errors="coerce")

    for col in ("state", "district", "commodity"):
        out[col] = df[col].astype(str).str.strip()

    out["market_raw"] = df["market"].astype(str).str.strip()
    out["market"] = out["market_raw"]
    out["market_id"] = out["market_raw"].map(make_market_id)

    for col in ("variety", "grade"):
        if col in df.columns:
            out[col] = (
                df[col]
                .where(df[col].notna(), None)
                .apply(lambda v: str(v).strip() if v is not None else None)
            )
        else:
            out[col] = None

    out["price_unit"] = price_unit
    out["min_price_rs_qtl"] = pd.to_numeric(df["min_price"], errors="coerce").astype(float)
    out["modal_price_rs_qtl"] = pd.to_numeric(df["modal_price"], errors="coerce").astype(float)
    out["max_price_rs_qtl"] = pd.to_numeric(df["max_price"], errors="coerce").astype(float)

    # Exact division by 100 without rounding before downstream calculations.
    out["min_price_rs_per_kg"] = out["min_price_rs_qtl"] / KILOGRAMS_PER_QUINTAL
    out["modal_price_rs_per_kg"] = out["modal_price_rs_qtl"] / KILOGRAMS_PER_QUINTAL
    out["max_price_rs_per_kg"] = out["max_price_rs_qtl"] / KILOGRAMS_PER_QUINTAL

    out["arrivals_quantity"] = pd.Series([None] * len(out), dtype="float64")
    out["arrivals_unit"] = pd.Series([None] * len(out), dtype="object")

    known_unit = price_unit == SOURCE_PRICE_UNIT
    dup_key_mask = out.duplicated(subset=DEDUP_KEY_COLS, keep=False)
    dup_market_date_mask = out.duplicated(subset=["report_date", "market_raw"], keep=False)

    is_valid_list: list[bool] = []
    quality_flags_list: list[str] = []

    for idx in out.index:
        flags: list[str] = []
        fatal = False

        if pd.isna(out.at[idx, "report_date"]):
            flags.append("missing_date")
            fatal = True
        if not known_unit:
            flags.append("unknown_unit")
            fatal = True

        min_p = out.at[idx, "min_price_rs_qtl"]
        mod_p = out.at[idx, "modal_price_rs_qtl"]
        max_p = out.at[idx, "max_price_rs_qtl"]

        if pd.isna(min_p) or pd.isna(mod_p) or pd.isna(max_p):
            flags.append("missing_price")
            fatal = True
        else:
            if min_p < 0 or mod_p < 0 or max_p < 0:
                flags.append("negative_price")
                fatal = True
            if min_p > mod_p:
                flags.append("min_gt_modal")
                fatal = True
            if mod_p > max_p:
                flags.append("modal_gt_max")
                fatal = True
            if min_p > max_p:
                flags.append("min_gt_max")
                fatal = True

        if bool(dup_key_mask.at[idx]):
            flags.append("duplicate_key")
        if bool(dup_market_date_mask.at[idx]):
            flags.append("duplicate_market_date")

        is_valid_list.append(not fatal)
        quality_flags_list.append(json.dumps(flags))

    out["is_valid"] = is_valid_list
    out["quality_flags"] = quality_flags_list
    return out


def ingest_prices(
    raw_file: Path = DEFAULT_RAW_FILE,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
) -> pd.DataFrame:
    """Read raw Excel file, normalize, and write canonical Parquet and CSV."""
    if not raw_file.is_file():
        raise FileNotFoundError(f"Raw dataset not found: {raw_file}")

    fetched_ts = dt.datetime.fromtimestamp(raw_file.stat().st_mtime, tz=IST).isoformat(
        timespec="seconds"
    )
    raw_df = pd.read_excel(raw_file)
    canonical_df = normalize_market_prices(
        raw_df,
        source_file=raw_file.name,
        source_fetched_at=fetched_ts,
    )

    output_dir.mkdir(parents=True, exist_ok=True)
    parquet_path = output_dir / "market_prices.parquet"
    csv_path = output_dir / "market_prices.csv"

    canonical_df.to_parquet(parquet_path, index=False)

    csv_df = canonical_df.copy()
    csv_df["report_date"] = csv_df["report_date"].dt.strftime("%Y-%m-%d")
    csv_df.to_csv(csv_path, index=False)
    return canonical_df


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest raw AGMARKNET market prices.")
    parser.add_argument("--input", type=Path, default=DEFAULT_RAW_FILE)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    args = parser.parse_args()

    df = ingest_prices(raw_file=args.input, output_dir=args.output_dir)
    print(f"Saved {len(df):,} canonical records to {args.output_dir}")
    print(
        f"Date range: {df['report_date'].min().date()} to {df['report_date'].max().date()}"
    )
    print(f"Valid records: {int(df['is_valid'].sum()):,} / {len(df):,}")


if __name__ == "__main__":
    main()
