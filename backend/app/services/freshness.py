"""Freshness calculation utilities for dated market observations."""

from __future__ import annotations

import datetime as dt

from backend.app.schemas.common import FreshnessInfo


def calculate_freshness(
    report_date: dt.date | None,
    *,
    as_of_date: dt.date,
    recent_max_days: int = 2,
    stale_after_days: int = 7,
) -> FreshnessInfo:
    """Assess data freshness using report_date and configurable thresholds.

    Daily AGMARKNET/OGD reports are dated observations, never live quotes.
    """
    if report_date is None:
        return FreshnessInfo(
            status="unknown",
            is_live=False,
            is_stale=True,
            age_days=None,
            latest_report_date=None,
            as_of_date=as_of_date,
            recent_max_days=recent_max_days,
            stale_after_days=stale_after_days,
            display_label="latest report date: unknown",
        )

    age_days = (as_of_date - report_date).days
    iso_date = report_date.isoformat()

    if age_days <= recent_max_days:
        status = "recent"
        is_stale = False
        if age_days <= 0:
            display_label = f"latest report date: {iso_date}"
        else:
            unit = "day" if age_days == 1 else "days"
            display_label = f"latest report date: {iso_date} ({age_days} {unit} old)"
    elif age_days <= stale_after_days:
        status = "delayed"
        is_stale = False
        display_label = f"latest report date: {iso_date} ({age_days} days old)"
    else:
        status = "stale"
        is_stale = True
        display_label = f"latest report date: {iso_date} ({age_days} days old — stale)"

    return FreshnessInfo(
        status=status,
        is_live=False,
        is_stale=is_stale,
        age_days=age_days,
        latest_report_date=report_date,
        as_of_date=as_of_date,
        recent_max_days=recent_max_days,
        stale_after_days=stale_after_days,
        display_label=display_label,
    )
