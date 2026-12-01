"""Repository for loading canonical market price observations."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import pandas as pd

KILOGRAMS_PER_QUINTAL = 100.0


def _parse_quality_flags(raw_value: object) -> list[str]:
    if raw_value is None or (isinstance(raw_value, float) and pd.isna(raw_value)):
        return []
    if isinstance(raw_value, list):
        return [str(x) for x in raw_value]
    text = str(raw_value).strip()
    if not text:
        return []
    try:
        parsed = json.loads(text)
        if isinstance(parsed, list):
            return [str(x) for x in parsed]
    except json.JSONDecodeError:
        pass
    return [text]


class MarketPriceRepository:
    """Loads canonical market prices from Parquet (with CSV fallback if needed)."""

    def __init__(self, data_path: Path) -> None:
        self.data_path = data_path

    def load_dataframe(self) -> pd.DataFrame:
        """Load and normalize types on the canonical market-price dataframe."""
        df = self._read_source_file(self.data_path)
        if df.empty:
            return df

        out = df.copy()
        out["report_date"] = pd.to_datetime(out["report_date"], errors="coerce").dt.date

        for col in ("state", "district", "commodity", "market", "market_raw", "market_id", "price_unit"):
            if col in out.columns:
                out[col] = out[col].astype(str).str.strip()

        for col in ("variety", "grade"):
            if col in out.columns:
                out[col] = out[col].where(out[col].notna(), None)
                out[col] = out[col].apply(lambda v: str(v).strip() if v is not None else None)

        for col in ("min_price_rs_qtl", "modal_price_rs_qtl", "max_price_rs_qtl"):
            out[col] = pd.to_numeric(out[col], errors="coerce").astype(float)

        # Ensure unrounded Rs/kg columns exist and match Rs/Quintal / 100.
        for qtl_col, kg_col in (
            ("min_price_rs_qtl", "min_price_rs_per_kg"),
            ("modal_price_rs_qtl", "modal_price_rs_per_kg"),
            ("max_price_rs_qtl", "max_price_rs_per_kg"),
        ):
            if kg_col in out.columns:
                out[kg_col] = pd.to_numeric(out[kg_col], errors="coerce").astype(float)
            else:
                out[kg_col] = out[qtl_col] / KILOGRAMS_PER_QUINTAL

        if "is_valid" in out.columns:
            out["is_valid"] = out["is_valid"].astype(bool)
        else:
            out["is_valid"] = True

        if "quality_flags" in out.columns:
            out["quality_flags_list"] = out["quality_flags"].apply(_parse_quality_flags)
        else:
            out["quality_flags_list"] = [[] for _ in range(len(out))]

        if "source_row_id" in out.columns:
            out["source_row_id"] = pd.to_numeric(out["source_row_id"], errors="coerce")

        return out

    @staticmethod
    def _read_source_file(path: Path) -> pd.DataFrame:
        if path.suffix.lower() == ".csv":
            if not path.is_file():
                raise FileNotFoundError(f"Canonical CSV dataset not found: {path}")
            return pd.read_csv(path)

        if path.suffix.lower() == ".parquet":
            if path.is_file():
                try:
                    return pd.read_parquet(path)
                except ImportError:
                    csv_fallback = path.with_suffix(".csv")
                    if csv_fallback.is_file():
                        return pd.read_csv(csv_fallback)
                    raise
            csv_fallback = path.with_suffix(".csv")
            if csv_fallback.is_file():
                return pd.read_csv(csv_fallback)
            raise FileNotFoundError(f"Canonical dataset not found at {path} or {csv_fallback}")

        raise ValueError(f"Unsupported dataset format: {path.suffix}")


@lru_cache(maxsize=4)
def _load_cached_dataframe(resolved_path: str) -> pd.DataFrame:
    return MarketPriceRepository(Path(resolved_path)).load_dataframe()


def get_market_prices_df(data_path: Path) -> pd.DataFrame:
    """Return cached canonical market-price dataframe for a given path."""
    return _load_cached_dataframe(str(data_path.resolve()))


def clear_repository_cache() -> None:
    """Clear cached dataframes (useful in tests)."""
    _load_cached_dataframe.cache_clear()
