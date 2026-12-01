"""Shared schema models for provenance and freshness metadata."""

from __future__ import annotations

import datetime as dt
from typing import Literal

from pydantic import BaseModel, Field


class SourceMetadata(BaseModel):
    """Lineage metadata tracing a record back to its raw source."""

    source_name: str
    source_file: str
    source_fetched_at: str
    source_row_id: int | None = None


class FreshnessInfo(BaseModel):
    """Freshness assessment derived from report_date and configurable thresholds."""

    status: Literal["recent", "delayed", "stale", "unknown"]
    is_live: bool = Field(
        default=False,
        description="Daily AGMARKNET reports are dated observations, never live quotes.",
    )
    is_stale: bool
    age_days: int | None
    latest_report_date: dt.date | None
    as_of_date: dt.date
    recent_max_days: int
    stale_after_days: int
    display_label: str
