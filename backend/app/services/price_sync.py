"""Automatic AGMARKNET / OGD daily market-price sync service for FasalMitra AI.

Fetches incremental daily Tomato market records for Kolar from the official
data.gov.in Open Government Data (OGD) APIs, normalizes them into the canonical
24-column schema used by `market_prices.parquet`, deduplicates against existing
records, writes atomically, and clears the repository cache.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import threading
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pandas as pd
import requests

from backend.app.core.config import Settings
from backend.app.repositories.market_repository import clear_repository_cache

IST = ZoneInfo("Asia/Kolkata")
KILOGRAMS_PER_QUINTAL = 100.0
OGD_BASE_URL = "https://api.data.gov.in/resource"
OGD_HISTORY_RESOURCE_ID = "35985678-0d79-46b4-9ed6-6f13308a1d24"
OGD_CURRENT_RESOURCE_ID = "9ef84268-d588-465a-a308-a864a43d0070"

# Official data.gov.in public demo API key (10 rows/page; personal key overrides via DATA_GOV_API_KEY)
DEFAULT_OGD_API_KEY = "579b464db66ec23bdd000001cdd3946e44ce4aad7209ff7b23ac571b"
OGD_USER_AGENT = "FasalMitra-AI/1.0"
SOURCE_NAME = "data.gov.in / AGMARKNET (OGD API)"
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

CANONICAL_COLUMNS = [
    "source_name",
    "source_fetched_at",
    "source_file",
    "source_row_id",
    "report_date",
    "state",
    "district",
    "commodity",
    "market_raw",
    "market",
    "market_id",
    "variety",
    "grade",
    "price_unit",
    "min_price_rs_qtl",
    "modal_price_rs_qtl",
    "max_price_rs_qtl",
    "min_price_rs_per_kg",
    "modal_price_rs_per_kg",
    "max_price_rs_per_kg",
    "arrivals_quantity",
    "arrivals_unit",
    "is_valid",
    "quality_flags",
]

_SYNC_LOCK = threading.Lock()
_LAST_SYNC_STATUS: dict[str, Any] = {
    "status": "idle",
    "syncing": False,
    "last_attempt_at": None,
    "last_success_at": None,
    "last_error": None,
    "added_rows": 0,
    "fetched_rows": 0,
    "dates_checked": 0,
    "latest_report_date_before": None,
    "latest_report_date_after": None,
}
_LAST_ATTEMPT_MONOTONIC: float | None = None


@dataclass(frozen=True)
class PriceSyncResult:
    """Summary returned by a market-price sync attempt."""

    status: str
    added_rows: int
    fetched_rows: int
    dates_checked: int
    latest_report_date_before: str | None
    latest_report_date_after: str | None
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def get_sync_status() -> dict[str, Any]:
    """Return a snapshot of the most recent price sync status."""
    return dict(_LAST_SYNC_STATUS)


def make_market_id(market_name: str) -> str:
    """Build a stable uppercase identifier from a raw market name."""
    cleaned = re.sub(r"[^A-Za-z0-9]+", "_", market_name.strip()).strip("_")
    return cleaned.upper()


def _resolve_api_key(settings_key: str | None) -> str:
    key = (settings_key or "").strip()
    return key if key else DEFAULT_OGD_API_KEY


def _fetch_ogd_page(
    resource_id: str,
    params: dict[str, Any],
    *,
    timeout_s: float = 12.0,
    retries: int = 2,
) -> dict[str, Any]:
    """Request one OGD API page with explicit UA and Connection: close to prevent stalls."""
    url = f"{OGD_BASE_URL}/{resource_id}"
    headers = {
        "User-Agent": OGD_USER_AGENT,
        "Connection": "close",
        "Accept": "application/json",
    }
    last_exc: Exception | None = None
    for attempt in range(retries + 1):
        try:
            resp = requests.get(url, headers=headers, params=params, timeout=timeout_s)
            resp.raise_for_status()
            return resp.json()
        except Exception as exc:
            last_exc = exc
            if attempt < retries:
                time.sleep(0.4 * (attempt + 1))
    assert last_exc is not None
    raise last_exc


def _fetch_all_pages(
    resource_id: str,
    base_params: dict[str, Any],
    *,
    page_limit: int = 100,
    max_pages: int = 10,
    timeout_s: float = 12.0,
) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    offset = 0
    for _ in range(max_pages):
        params = {**base_params, "limit": page_limit, "offset": offset}
        payload = _fetch_ogd_page(resource_id, params, timeout_s=timeout_s)
        batch = payload.get("records") or []
        if not batch:
            break
        records.extend(batch)
        total = int(payload.get("total") or len(records))
        offset += len(batch)
        if offset >= total:
            break
    return records


def fetch_ogd_history_for_date(
    target_date: dt.date,
    *,
    commodity: str,
    district: str,
    state: str = "Karnataka",
    api_key: str = DEFAULT_OGD_API_KEY,
    timeout_s: float = 12.0,
) -> list[dict[str, Any]]:
    """Fetch variety-wise daily prices for one arrival date from OGD 35985678."""
    return _fetch_all_pages(
        OGD_HISTORY_RESOURCE_ID,
        {
            "api-key": api_key,
            "format": "json",
            "filters[State]": state,
            "filters[District]": district,
            "filters[Commodity]": commodity,
            "filters[Arrival_Date]": target_date.strftime("%d/%m/%Y"),
        },
        timeout_s=timeout_s,
    )


def fetch_ogd_current_day(
    *,
    commodity: str,
    district: str,
    state: str = "Karnataka",
    api_key: str = DEFAULT_OGD_API_KEY,
    timeout_s: float = 12.0,
) -> list[dict[str, Any]]:
    """Fetch current-day live mandi prices from OGD 9ef84268."""
    return _fetch_all_pages(
        OGD_CURRENT_RESOURCE_ID,
        {
            "api-key": api_key,
            "format": "json",
            "filters[state]": state,
            "filters[district]": district,
            "filters[commodity]": commodity,
        },
        timeout_s=timeout_s,
    )


def _parse_ogd_date(raw_value: object) -> dt.date | None:
    if raw_value is None:
        return None
    text = str(raw_value).strip()
    if not text:
        return None
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"):
        try:
            return dt.datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def records_to_canonical_df(
    records: list[dict[str, Any]],
    *,
    source_file: str,
    source_fetched_at: str,
    source_name: str = SOURCE_NAME,
    start_row_id: int = 1,
) -> pd.DataFrame:
    """Convert raw OGD API JSON records into the canonical 24-column dataframe."""
    if not records:
        return pd.DataFrame(columns=CANONICAL_COLUMNS)

    rows: list[dict[str, Any]] = []
    for offset, rec in enumerate(records):
        lower = {str(k).strip().lower(): v for k, v in rec.items()}
        parsed_date = _parse_ogd_date(lower.get("arrival_date"))
        state = str(lower.get("state") or "").strip()
        district = str(lower.get("district") or "").strip()
        commodity = str(lower.get("commodity") or "").strip()
        market_raw = str(lower.get("market") or "").strip()
        variety_val = lower.get("variety")
        grade_val = lower.get("grade")
        variety = str(variety_val).strip() if variety_val is not None and str(variety_val).strip() else None
        grade = str(grade_val).strip() if grade_val is not None and str(grade_val).strip() else None

        min_p = pd.to_numeric(lower.get("min_price"), errors="coerce")
        mod_p = pd.to_numeric(lower.get("modal_price"), errors="coerce")
        max_p = pd.to_numeric(lower.get("max_price"), errors="coerce")

        flags: list[str] = []
        fatal = False
        if parsed_date is None:
            flags.append("missing_date")
            fatal = True
        if pd.isna(min_p) or pd.isna(mod_p) or pd.isna(max_p):
            flags.append("missing_price")
            fatal = True
        else:
            min_f, mod_f, max_f = float(min_p), float(mod_p), float(max_p)
            if min_f < 0 or mod_f < 0 or max_f < 0:
                flags.append("negative_price")
                fatal = True
            if min_f > mod_f:
                flags.append("min_gt_modal")
                fatal = True
            if mod_f > max_f:
                flags.append("modal_gt_max")
                fatal = True
            if min_f > max_f:
                flags.append("min_gt_max")
                fatal = True

        min_val = float(min_p) if not pd.isna(min_p) else float("nan")
        mod_val = float(mod_p) if not pd.isna(mod_p) else float("nan")
        max_val = float(max_p) if not pd.isna(max_p) else float("nan")

        rows.append(
            {
                "source_name": source_name,
                "source_fetched_at": source_fetched_at,
                "source_file": source_file,
                "source_row_id": start_row_id + offset,
                "report_date": pd.Timestamp(parsed_date) if parsed_date else pd.NaT,
                "state": state,
                "district": district,
                "commodity": commodity,
                "market_raw": market_raw,
                "market": market_raw,
                "market_id": make_market_id(market_raw),
                "variety": variety,
                "grade": grade,
                "price_unit": SOURCE_PRICE_UNIT,
                "min_price_rs_qtl": min_val,
                "modal_price_rs_qtl": mod_val,
                "max_price_rs_qtl": max_val,
                "min_price_rs_per_kg": min_val / KILOGRAMS_PER_QUINTAL,
                "modal_price_rs_per_kg": mod_val / KILOGRAMS_PER_QUINTAL,
                "max_price_rs_per_kg": max_val / KILOGRAMS_PER_QUINTAL,
                "arrivals_quantity": float("nan"),
                "arrivals_unit": None,
                "is_valid": not fatal,
                "quality_flags": json.dumps(flags),
            }
        )

    df = pd.DataFrame(rows, columns=CANONICAL_COLUMNS)
    df["report_date"] = pd.to_datetime(df["report_date"], errors="coerce").astype("datetime64[ms]")
    return df


def _read_existing_canonical(data_path: Path) -> pd.DataFrame:
    if data_path.suffix.lower() == ".parquet" and data_path.is_file():
        return pd.read_parquet(data_path)
    if data_path.suffix.lower() == ".csv" and data_path.is_file():
        return pd.read_csv(data_path)
    csv_alt = data_path.with_suffix(".csv")
    if csv_alt.is_file():
        return pd.read_csv(csv_alt)
    return pd.DataFrame(columns=CANONICAL_COLUMNS)


def _max_valid_report_date(df: pd.DataFrame) -> dt.date | None:
    if df.empty or "report_date" not in df.columns:
        return None
    dates = pd.to_datetime(df["report_date"], errors="coerce").dt.date
    if "is_valid" in df.columns:
        dates = dates[df["is_valid"].astype(bool)]
    valid_dates = dates.dropna()
    if valid_dates.empty:
        return None
    return max(valid_dates)


def _atomic_write_outputs(df: pd.DataFrame, data_path: Path) -> None:
    data_path.parent.mkdir(parents=True, exist_ok=True)
    out = df.copy()
    out["report_date"] = pd.to_datetime(out["report_date"], errors="coerce").astype("datetime64[ms]")

    if data_path.suffix.lower() == ".parquet":
        tmp_pq = data_path.with_name(f".{data_path.name}.tmp")
        out.to_parquet(tmp_pq, index=False)
        os.replace(tmp_pq, data_path)

        csv_path = data_path.with_suffix(".csv")
        csv_df = out.copy()
        csv_df["report_date"] = csv_df["report_date"].dt.strftime("%Y-%m-%d")
        tmp_csv = csv_path.with_name(f".{csv_path.name}.tmp")
        csv_df.to_csv(tmp_csv, index=False)
        os.replace(tmp_csv, csv_path)
    else:
        csv_df = out.copy()
        csv_df["report_date"] = csv_df["report_date"].dt.strftime("%Y-%m-%d")
        tmp_csv = data_path.with_name(f".{data_path.name}.tmp")
        csv_df.to_csv(tmp_csv, index=False)
        os.replace(tmp_csv, data_path)


def merge_and_save_prices(
    data_path: Path,
    new_df: pd.DataFrame,
) -> tuple[int, dt.date | None, dt.date | None]:
    """Merge new canonical rows into existing dataset without overwriting audited rows."""
    existing = _read_existing_canonical(data_path)
    before_max = _max_valid_report_date(existing)

    if new_df.empty:
        return 0, before_max, before_max

    valid_new = new_df[new_df["is_valid"].astype(bool)].copy()
    if valid_new.empty:
        return 0, before_max, before_max

    if existing.empty:
        merged = valid_new.drop_duplicates(subset=DEDUP_KEY_COLS, keep="first").reset_index(drop=True)
        merged["source_row_id"] = range(2, 2 + len(merged))
        _atomic_write_outputs(merged, data_path)
        clear_repository_cache()
        after_max = _max_valid_report_date(merged)
        return len(merged), before_max, after_max

    work_existing = existing.copy()
    work_existing["report_date"] = pd.to_datetime(
        work_existing["report_date"], errors="coerce"
    ).astype("datetime64[ms]")

    max_row_id = pd.to_numeric(work_existing.get("source_row_id"), errors="coerce").max()
    next_row_id = int(max_row_id) + 1 if not pd.isna(max_row_id) else len(work_existing) + 2

    # Build normalized key tuples so existing rows always win over duplicates.
    def _key_frame(frame: pd.DataFrame) -> pd.Series:
        date_str = pd.to_datetime(frame["report_date"], errors="coerce").dt.strftime("%Y-%m-%d").fillna("")
        parts = [date_str]
        for col in ("state", "district", "market_raw", "commodity", "variety", "grade"):
            vals = frame[col].fillna("").astype(str).str.strip().str.lower()
            parts.append(vals)
        key_df = pd.concat(parts, axis=1)
        return key_df.apply(tuple, axis=1)

    existing_keys = set(_key_frame(work_existing).tolist())
    candidate_keys = _key_frame(valid_new)
    fresh_rows = valid_new[~candidate_keys.isin(existing_keys)].copy()
    fresh_rows = fresh_rows.drop_duplicates(subset=DEDUP_KEY_COLS, keep="first").reset_index(drop=True)

    if fresh_rows.empty:
        return 0, before_max, before_max

    fresh_rows["source_row_id"] = range(next_row_id, next_row_id + len(fresh_rows))

    # Align columns cleanly before concat.
    for col in CANONICAL_COLUMNS:
        if col not in work_existing.columns:
            work_existing[col] = None
    merged = pd.concat([work_existing[CANONICAL_COLUMNS], fresh_rows[CANONICAL_COLUMNS]], ignore_index=True)
    merged = merged.sort_values(
        by=["report_date", "market_id", "variety", "grade", "source_row_id"],
        na_position="last",
    ).reset_index(drop=True)

    _atomic_write_outputs(merged, data_path)
    clear_repository_cache()
    after_max = _max_valid_report_date(merged)
    return int(len(fresh_rows)), before_max, after_max


def sync_latest_market_prices(
    settings: Settings,
    *,
    force: bool = False,
    today: dt.date | None = None,
    lookback_days: int | None = None,
    max_days_back: int | None = None,
    request_pause_s: float = 0.15,
) -> PriceSyncResult:
    """Sync new Kolar Tomato prices from data.gov.in OGD APIs into canonical storage."""
    global _LAST_ATTEMPT_MONOTONIC

    now_mono = time.monotonic()
    cooldown_s = max(0, settings.price_sync_cooldown_minutes) * 60
    if (
        not force
        and _LAST_ATTEMPT_MONOTONIC is not None
        and (now_mono - _LAST_ATTEMPT_MONOTONIC) < cooldown_s
        and _LAST_SYNC_STATUS.get("last_error") is None
    ):
        return PriceSyncResult(
            status="skipped_cooldown",
            added_rows=0,
            fetched_rows=0,
            dates_checked=0,
            latest_report_date_before=_LAST_SYNC_STATUS.get("latest_report_date_before"),
            latest_report_date_after=_LAST_SYNC_STATUS.get("latest_report_date_after"),
        )

    if not _SYNC_LOCK.acquire(blocking=False):
        return PriceSyncResult(
            status="already_running",
            added_rows=0,
            fetched_rows=0,
            dates_checked=0,
            latest_report_date_before=_LAST_SYNC_STATUS.get("latest_report_date_before"),
            latest_report_date_after=_LAST_SYNC_STATUS.get("latest_report_date_after"),
        )

    try:
        ref_today = today or dt.datetime.now(tz=IST).date()
        now_iso = dt.datetime.now(tz=IST).isoformat(timespec="seconds")
        _LAST_ATTEMPT_MONOTONIC = time.monotonic()
        _LAST_SYNC_STATUS.update(
            {
                "status": "running",
                "syncing": True,
                "last_attempt_at": now_iso,
                "last_error": None,
            }
        )

        existing = _read_existing_canonical(settings.market_prices_path)
        before_max = _max_valid_report_date(existing)
        lb_days = settings.price_sync_lookback_days if lookback_days is None else lookback_days
        cap_days = settings.price_sync_max_days_back if max_days_back is None else max_days_back

        earliest_allowed = ref_today - dt.timedelta(days=max(1, cap_days))
        if before_max is not None:
            start_date = max(earliest_allowed, before_max - dt.timedelta(days=max(0, lb_days)))
        else:
            start_date = earliest_allowed

        api_key = _resolve_api_key(settings.data_gov_api_key)
        all_frames: list[pd.DataFrame] = []
        dates_checked = 0
        fetched_rows = 0

        cursor = start_date
        while cursor <= ref_today:
            recs = fetch_ogd_history_for_date(
                cursor,
                commodity=settings.default_commodity,
                district=settings.default_district,
                api_key=api_key,
            )
            dates_checked += 1
            if recs:
                fetched_rows += len(recs)
                all_frames.append(
                    records_to_canonical_df(
                        recs,
                        source_file=f"ogd/{OGD_HISTORY_RESOURCE_ID}",
                        source_fetched_at=now_iso,
                    )
                )
            cursor += dt.timedelta(days=1)
            if cursor <= ref_today and request_pause_s > 0:
                time.sleep(request_pause_s)

        # Also pull today's live feed (9ef84268) in case today's reports aren't indexed in 35985678 yet.
        live_recs = fetch_ogd_current_day(
            commodity=settings.default_commodity,
            district=settings.default_district,
            api_key=api_key,
        )
        if live_recs:
            fetched_rows += len(live_recs)
            all_frames.append(
                records_to_canonical_df(
                    live_recs,
                    source_file=f"ogd/{OGD_CURRENT_RESOURCE_ID}",
                    source_fetched_at=now_iso,
                )
            )

        combined_new = (
            pd.concat(all_frames, ignore_index=True)
            if all_frames
            else pd.DataFrame(columns=CANONICAL_COLUMNS)
        )
        added_rows, before_d, after_d = merge_and_save_prices(
            settings.market_prices_path, combined_new
        )
        before_str = before_d.isoformat() if before_d else None
        after_str = after_d.isoformat() if after_d else None
        status_label = "updated" if added_rows > 0 else "up_to_date"

        _LAST_SYNC_STATUS.update(
            {
                "status": status_label,
                "syncing": False,
                "last_success_at": dt.datetime.now(tz=IST).isoformat(timespec="seconds"),
                "last_error": None,
                "added_rows": added_rows,
                "fetched_rows": fetched_rows,
                "dates_checked": dates_checked,
                "latest_report_date_before": before_str,
                "latest_report_date_after": after_str,
            }
        )
        return PriceSyncResult(
            status=status_label,
            added_rows=added_rows,
            fetched_rows=fetched_rows,
            dates_checked=dates_checked,
            latest_report_date_before=before_str,
            latest_report_date_after=after_str,
        )
    except Exception as exc:
        err_msg = str(exc)
        _LAST_SYNC_STATUS.update(
            {
                "status": "error",
                "syncing": False,
                "last_error": err_msg,
            }
        )
        return PriceSyncResult(
            status="error",
            added_rows=0,
            fetched_rows=0,
            dates_checked=0,
            latest_report_date_before=_LAST_SYNC_STATUS.get("latest_report_date_before"),
            latest_report_date_after=_LAST_SYNC_STATUS.get("latest_report_date_after"),
            error=err_msg,
        )
    finally:
        _SYNC_LOCK.release()


def start_background_price_sync(settings: Settings) -> threading.Thread:
    """Launch a daemon background thread to refresh market prices without blocking startup."""
    thread = threading.Thread(
        target=sync_latest_market_prices,
        kwargs={"settings": settings, "force": False},
        name="ogd-price-sync",
        daemon=True,
    )
    thread.start()
    return thread
