"""Fetch Open-Meteo historical weather and build At, At-1, At-2, At-3 lag columns.

Matches the workflow from notebooks/04_ingest_weather.ipynb:
1. Fetches daily weather once per unique (latitude, longitude) location into
   data/raw/weather/*.json using Open-Meteo Archive API.
2. Attaches arrival-date weather (At) and sequentially attaches 1 day before (At-1),
   2 days before (At-2), and 3 days before (At-3) arrival/report date onto every
   record in data/processed/market_prices.parquet.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import time
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import requests

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PRICES_PATH = PROJECT_ROOT / "data" / "processed" / "market_prices.parquet"
DEFAULT_COORDS_PATH = PROJECT_ROOT / "data" / "reference" / "market_coordinates.csv"
DEFAULT_RAW_WEATHER_DIR = PROJECT_ROOT / "data" / "raw" / "weather"
DEFAULT_WEATHER_OUT_PATH = PROJECT_ROOT / "data" / "processed" / "market_weather.parquet"
DEFAULT_MERGED_OUT_PATH = (
    PROJECT_ROOT / "data" / "processed" / "market_prices_with_weather.parquet"
)

OPEN_METEO_ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
IST = ZoneInfo("Asia/Kolkata")
WEATHER_SOURCE_NAME = "Open-Meteo Archive API"

# Exact 6 daily metrics from notebooks/04_ingest_weather.ipynb (consistent across all 9 locations).
WEATHER_METRICS: dict[str, str] = {
    "temperature_2m_mean": "temp",
    "dew_point_2m_mean": "dew_point",
    "relative_humidity_2m_mean": "humidity",
    "precipitation_sum": "rainfall",
    "shortwave_radiation_sum": "solar_radiation",
    "wind_speed_10m_mean": "wind_speed",
}

# Sequential order: At-1 first, then At-2, then At-3 (plus At arrival date).
LAG_STAGES: tuple[tuple[str, int, str], ...] = (
    ("At", 0, "arrival date"),
    ("At-1", 1, "1 day before arrival date"),
    ("At-2", 2, "2 days before arrival date"),
    ("At-3", 3, "3 days before arrival date"),
)


def _safe_filename(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9]+", "_", name.strip()).strip("_")
    return f"{cleaned}.json"


def _unique_locations(coords_df: pd.DataFrame) -> pd.DataFrame:
    """Return one representative label per unique (latitude, longitude) pair."""
    ordered = coords_df.sort_values("market")
    return ordered.drop_duplicates(subset=["latitude", "longitude"], keep="first").reset_index(
        drop=True
    )


def _has_all_metrics(json_path: Path) -> bool:
    if not json_path.is_file():
        return False
    try:
        payload = json.loads(json_path.read_text(encoding="utf-8"))
        daily = payload.get("daily", {})
        return "time" in daily and all(key in daily for key in WEATHER_METRICS)
    except (OSError, json.JSONDecodeError):
        return False


def _get_with_backoff(url: str, params: dict[str, object], timeout: int) -> requests.Response:
    delay = 5.0
    for attempt in range(5):
        response = requests.get(url, params=params, timeout=timeout)
        if response.status_code != 429:
            response.raise_for_status()
            return response
        retry_after = response.headers.get("Retry-After")
        wait_sec = float(retry_after) if retry_after and retry_after.isdigit() else delay
        print(f"Rate limited (429); retrying in {wait_sec:.1f}s (attempt {attempt + 1}/5)...")
        time.sleep(wait_sec)
        delay = min(delay * 2, 45.0)
    response.raise_for_status()
    return response


def fetch_raw_weather(
    *,
    prices_path: Path = DEFAULT_PRICES_PATH,
    coords_path: Path = DEFAULT_COORDS_PATH,
    raw_weather_dir: Path = DEFAULT_RAW_WEATHER_DIR,
    timeout: int = 120,
    force: bool = False,
) -> list[Path]:
    """Download Open-Meteo daily archive weather for all unique coordinates."""
    prices_df = pd.read_parquet(prices_path)
    coords_df = pd.read_csv(coords_path)
    locations = _unique_locations(coords_df)

    report_dates = pd.to_datetime(prices_df["report_date"], errors="coerce").dropna()
    min_needed = (report_dates.min() - pd.Timedelta(days=3)).date()
    start_date = min(min_needed, dt.date(2002, 1, 5))
    end_date = report_dates.max().date()

    raw_weather_dir.mkdir(parents=True, exist_ok=True)
    saved_paths: list[Path] = []
    daily_param = ",".join(WEATHER_METRICS.keys())

    for idx, loc in locations.iterrows():
        lat = float(loc["latitude"])
        lon = float(loc["longitude"])
        market_label = str(loc["market"])
        target_name = _safe_filename(
            market_label.replace(" APMC", "")
            if market_label != "Bhagepalli APMC"
            else market_label
        )
        out_path = raw_weather_dir / target_name

        if not force and _has_all_metrics(out_path):
            print(f"Using cached {out_path.name} (already contains all metrics)")
            saved_paths.append(out_path)
            continue

        if idx > 0:
            time.sleep(2.0)

        response = _get_with_backoff(
            OPEN_METEO_ARCHIVE_URL,
            params={
                "latitude": lat,
                "longitude": lon,
                "start_date": start_date.isoformat(),
                "end_date": end_date.isoformat(),
                "daily": daily_param,
                "timezone": "Asia/Kolkata",
                "temperature_unit": "celsius",
                "wind_speed_unit": "kmh",
                "precipitation_unit": "mm",
            },
            timeout=timeout,
        )
        payload = response.json()
        if payload.get("error"):
            raise RuntimeError(f"Open-Meteo API error for {market_label}: {payload.get('reason')}")

        payload["query_latitude"] = lat
        payload["query_longitude"] = lon
        payload["query_location_label"] = market_label
        payload["weather_source"] = WEATHER_SOURCE_NAME
        payload["weather_fetched_at"] = dt.datetime.now(tz=IST).isoformat(timespec="seconds")

        out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        saved_paths.append(out_path)
        print(
            f"Fetched {market_label} ({lat}, {lon}) -> {out_path.name} "
            f"[{len(payload['daily']['time'])} days]"
        )

    return saved_paths


def _build_filename_coord_lookup(coords_df: pd.DataFrame) -> dict[str, tuple[float, float]]:
    lookup: dict[str, tuple[float, float]] = {}
    for _, row in coords_df.iterrows():
        market_name = str(row["market"])
        lat = round(float(row["latitude"]), 5)
        lon = round(float(row["longitude"]), 5)
        lookup[_safe_filename(market_name)] = (lat, lon)
        lookup[_safe_filename(market_name.replace(" APMC", ""))] = (lat, lon)
    return lookup


def load_daily_weather_from_raw(
    raw_weather_dir: Path = DEFAULT_RAW_WEATHER_DIR,
    coords_df: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Parse raw Open-Meteo JSON snapshots into a normalized daily weather table."""
    json_files = sorted(raw_weather_dir.glob("*.json"))
    if not json_files:
        raise FileNotFoundError(f"No raw weather JSON files found in {raw_weather_dir}")

    coord_lookup = _build_filename_coord_lookup(coords_df) if coords_df is not None else {}

    frames: list[pd.DataFrame] = []
    for file_path in json_files:
        payload = json.loads(file_path.read_text(encoding="utf-8"))
        daily = payload.get("daily", {})
        if "time" not in daily:
            continue

        frame = pd.DataFrame({"weather_date": pd.to_datetime(daily["time"], errors="coerce")})
        for api_col, short_col in WEATHER_METRICS.items():
            if api_col in daily:
                frame[short_col] = pd.to_numeric(daily[api_col], errors="coerce").astype(float)
            else:
                frame[short_col] = float("nan")

        if "query_latitude" in payload and "query_longitude" in payload:
            lat = round(float(payload["query_latitude"]), 5)
            lon = round(float(payload["query_longitude"]), 5)
        elif file_path.name in coord_lookup:
            lat, lon = coord_lookup[file_path.name]
        else:
            lat = round(float(payload["latitude"]), 5)
            lon = round(float(payload["longitude"]), 5)

        fetched_at = payload.get("weather_fetched_at") or dt.datetime.fromtimestamp(
            file_path.stat().st_mtime, tz=IST
        ).isoformat(timespec="seconds")

        frame["latitude"] = lat
        frame["longitude"] = lon
        frame["weather_source"] = payload.get("weather_source", WEATHER_SOURCE_NAME)
        frame["weather_fetched_at"] = fetched_at
        frames.append(frame)

    combined = pd.concat(frames, ignore_index=True)
    combined = combined.drop_duplicates(subset=["latitude", "longitude", "weather_date"])
    return combined.sort_values(["latitude", "longitude", "weather_date"]).reset_index(drop=True)


def attach_weather_lags(
    prices_df: pd.DataFrame,
    coords_df: pd.DataFrame,
    weather_df: pd.DataFrame,
    *,
    verbose: bool = False,
) -> pd.DataFrame:
    """Attach At, then sequentially At-1, At-2, and At-3 weather metrics to every record."""
    prices = prices_df.copy()
    prices["report_date"] = pd.to_datetime(prices["report_date"], errors="coerce")

    coords = coords_df.copy()
    coords["latitude"] = coords["latitude"].round(5)
    coords["longitude"] = coords["longitude"].round(5)

    market_col = "market_raw" if "market_raw" in prices.columns else "market"
    merged = prices.merge(
        coords[["market", "latitude", "longitude"]],
        left_on=market_col,
        right_on="market",
        how="left",
        suffixes=("", "_coord"),
        validate="many_to_one",
    )
    if "market_coord" in merged.columns:
        merged = merged.drop(columns=["market_coord"])

    unmatched = merged.loc[merged["latitude"].isna(), market_col].unique().tolist()
    if unmatched:
        raise ValueError(f"Markets missing coordinates: {unmatched}")

    weather = weather_df.copy()
    weather["weather_date"] = pd.to_datetime(weather["weather_date"], errors="coerce")
    weather["latitude"] = weather["latitude"].round(5)
    weather["longitude"] = weather["longitude"].round(5)

    metric_cols = list(WEATHER_METRICS.values())

    for prefix, lag_days, label in LAG_STAGES:
        join_key = f"_target_date_{prefix}"
        merged[join_key] = merged["report_date"] - pd.to_timedelta(lag_days, unit="D")

        rename_map = {col: f"{prefix}_{col}" for col in metric_cols}
        lag_weather = weather[["latitude", "longitude", "weather_date", *metric_cols]].rename(
            columns=rename_map
        )

        merged = merged.merge(
            lag_weather,
            left_on=["latitude", "longitude", join_key],
            right_on=["latitude", "longitude", "weather_date"],
            how="left",
            validate="many_to_one",
        )
        merged = merged.drop(columns=[join_key, "weather_date"])

        if verbose:
            missing = int(merged[f"{prefix}_temp"].isna().sum())
            print(f"Completed stage {prefix} ({label}): {len(merged) - missing:,}/{len(merged):,} matched, {missing} missing")

    if "weather_source" in weather.columns:
        meta = weather[
            ["latitude", "longitude", "weather_date", "weather_source", "weather_fetched_at"]
        ]
        merged = merged.merge(
            meta,
            left_on=["latitude", "longitude", "report_date"],
            right_on=["latitude", "longitude", "weather_date"],
            how="left",
            validate="many_to_one",
        ).drop(columns=["weather_date"])

    return merged


def build_weather_datasets(
    *,
    prices_path: Path = DEFAULT_PRICES_PATH,
    coords_path: Path = DEFAULT_COORDS_PATH,
    raw_weather_dir: Path = DEFAULT_RAW_WEATHER_DIR,
    weather_out_path: Path = DEFAULT_WEATHER_OUT_PATH,
    merged_out_path: Path = DEFAULT_MERGED_OUT_PATH,
    verbose: bool = True,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Build market_weather.parquet and market_prices_with_weather.parquet/.csv."""
    prices_df = pd.read_parquet(prices_path)
    coords_df = pd.read_csv(coords_path)
    weather_df = load_daily_weather_from_raw(raw_weather_dir, coords_df=coords_df)

    weather_out_path.parent.mkdir(parents=True, exist_ok=True)
    weather_df.to_parquet(weather_out_path, index=False)

    merged_df = attach_weather_lags(prices_df, coords_df, weather_df, verbose=verbose)
    if len(merged_df) != len(prices_df):
        raise AssertionError(
            f"Row count mismatch after weather join: {len(merged_df)} != {len(prices_df)}"
        )

    merged_out_path.parent.mkdir(parents=True, exist_ok=True)
    merged_df.to_parquet(merged_out_path, index=False)

    csv_df = merged_df.copy()
    csv_df["report_date"] = pd.to_datetime(csv_df["report_date"]).dt.strftime("%Y-%m-%d")
    csv_df.to_csv(merged_out_path.with_suffix(".csv"), index=False)
    return weather_df, merged_df


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Fetch Open-Meteo daily weather and attach At, At-1, At-2, At-3 columns."
    )
    parser.add_argument(
        "--fetch",
        action="store_true",
        help="Download missing daily weather JSONs from Open-Meteo Archive API.",
    )
    parser.add_argument(
        "--build",
        action="store_true",
        help="Build lagged weather parquet/CSV from saved raw weather JSONs.",
    )
    args = parser.parse_args()

    run_fetch = args.fetch or (not args.fetch and not args.build)
    run_build = args.build or (not args.fetch and not args.build)

    if run_fetch:
        fetch_raw_weather()
    if run_build:
        weather_df, merged_df = build_weather_datasets(verbose=True)
        print(f"Saved daily weather table: {DEFAULT_WEATHER_OUT_PATH} ({len(weather_df):,} rows)")
        print(
            f"Saved merged dataset: {DEFAULT_MERGED_OUT_PATH} "
            f"({merged_df.shape[0]:,} rows x {merged_df.shape[1]} cols)"
        )


if __name__ == "__main__":
    main()
