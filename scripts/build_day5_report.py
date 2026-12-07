"""Generate Day 5 reproducible data-quality and market-trend report."""

from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.core.config import get_settings
from backend.app.repositories.market_repository import get_market_prices_df
from backend.app.services.trends import build_market_trends


def generate_day5_quality_report(
    *,
    as_of_date: dt.date | None = None,
    stale_after_days: int | None = None,
) -> dict[str, object]:
    settings = get_settings()
    df = get_market_prices_df(settings.market_prices_path)

    ref_date = as_of_date or pd.to_datetime(df["report_date"]).max().date()
    trends_resp = build_market_trends(
        df,
        settings,
        variety="Tomato",
        grade=None,
        include_aliases=True,
        as_of_date=ref_date,
        stale_after_days=stale_after_days,
    )

    out_dir = PROJECT_ROOT / "data" / "interim"
    out_dir.mkdir(parents=True, exist_ok=True)

    json_path = out_dir / "day5_data_quality_report.json"
    csv_path = out_dir / "day5_market_trends.csv"

    payload = trends_resp.model_dump(mode="json")
    json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    flat_rows = []
    for t in trends_resp.trends:
        row = {
            "canonical_market_id": t.canonical_market_id,
            "display_name": t.display_name,
            "is_pilot_candidate": t.is_pilot_candidate,
            "variety": t.variety,
            "grade": t.grade,
            "latest_report_date": t.latest_report_date.isoformat(),
            "latest_modal_rs_per_kg": t.latest_modal_price_rs_per_kg,
            "latest_modal_rs_qtl": t.latest_modal_price_rs_qtl,
            "total_observations": t.total_observations,
            "adjacent_day_share_pct": t.adjacent_day_share_pct,
            "freshness_status": t.freshness.status,
            "age_days": t.freshness.age_days,
            "source_market_ids": ",".join(t.source_market_ids),
        }
        for w in t.windows:
            n = w.window_observations
            row[f"obs{n}_median_kg"] = round(w.median_rs_per_kg, 2)
            row[f"obs{n}_min_kg"] = round(w.min_rs_per_kg, 2)
            row[f"obs{n}_max_kg"] = round(w.max_rs_per_kg, 2)
            row[f"obs{n}_span_days"] = w.calendar_span_days
        flat_rows.append(row)

    pd.DataFrame(flat_rows).to_csv(csv_path, index=False)
    return payload


if __name__ == "__main__":
    rep = generate_day5_quality_report()
    print(f"Saved Day 5 quality report: {rep['count']} series as of {rep['as_of_date']}.")
