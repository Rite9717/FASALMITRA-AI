"""Market alias resolution backed by data/reference/market_aliases.csv."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_ALIAS_PATH = PROJECT_ROOT / "data" / "reference" / "market_aliases.csv"


@dataclass(frozen=True)
class AliasMapping:
    raw_market_name: str
    raw_market_id: str
    canonical_market_id: str
    canonical_display_name: str
    district: str
    alias_source: str
    is_pilot_candidate: bool


@lru_cache(maxsize=4)
def load_market_aliases(alias_path: Path = DEFAULT_ALIAS_PATH) -> list[AliasMapping]:
    if not alias_path.is_file():
        return []
    df = pd.read_csv(alias_path)
    records: list[AliasMapping] = []
    for _, row in df.iterrows():
        records.append(
            AliasMapping(
                raw_market_name=str(row["raw_market_name"]).strip(),
                raw_market_id=str(row["raw_market_id"]).strip().upper(),
                canonical_market_id=str(row["canonical_market_id"]).strip().upper(),
                canonical_display_name=str(row["canonical_display_name"]).strip(),
                district=str(row["district"]).strip(),
                alias_source=str(row["alias_source"]).strip(),
                is_pilot_candidate=bool(row["is_pilot_candidate"]),
            )
        )
    return records


def build_raw_to_canonical_map(
    alias_path: Path = DEFAULT_ALIAS_PATH,
) -> dict[str, AliasMapping]:
    mapping: dict[str, AliasMapping] = {}
    for rec in load_market_aliases(alias_path):
        mapping[rec.raw_market_id.lower()] = rec
        mapping[rec.raw_market_name.lower()] = rec
    return mapping


def resolve_canonical_market(
    raw_market_or_id: str,
    *,
    alias_path: Path = DEFAULT_ALIAS_PATH,
) -> tuple[str, str]:
    """Return (canonical_market_id, canonical_display_name) for a market or alias."""
    key = raw_market_or_id.strip().lower()
    mapping = build_raw_to_canonical_map(alias_path)
    if key in mapping:
        rec = mapping[key]
        return rec.canonical_market_id, rec.canonical_display_name
    cleaned = raw_market_or_id.strip().upper().replace(" ", "_")
    return cleaned, raw_market_or_id.strip()
