"""Tests for Day 5 market alias resolution and 7/14/30-observation trends."""

from __future__ import annotations

import datetime as dt
import unittest

import pandas as pd
from fastapi.testclient import TestClient

from backend.app.core.config import Settings, get_settings
from backend.app.main import create_app
from backend.app.repositories.market_repository import clear_repository_cache
from backend.app.services.aliases import resolve_canonical_market
from backend.app.services.trends import build_market_trends


class AliasAndTrendsTests(unittest.TestCase):
    def test_alias_resolution_maps_legacy_and_apmc_spellings(self) -> None:
        self.assertEqual(resolve_canonical_market("Kolar"), ("KOLAR_APMC", "Kolar APMC"))
        self.assertEqual(resolve_canonical_market("Kolar APMC"), ("KOLAR_APMC", "Kolar APMC"))
        self.assertEqual(
            resolve_canonical_market("Mulabagilu"), ("MULBAGAL_APMC", "Mulbagal APMC")
        )
        self.assertEqual(
            resolve_canonical_market("Mulbagal APMC"), ("MULBAGAL_APMC", "Mulbagal APMC")
        )

    def test_observation_windows_label_irregular_cadence_and_group_aliases(self) -> None:
        rows = []
        # 5 legacy 'Mulabagilu' rows + 5 'Mulbagal APMC' rows with 2-day gaps (irregular!)
        for idx in range(10):
            d = dt.date(2026, 11, 1) + dt.timedelta(days=idx * 2)
            mid = "MULABAGILU" if idx < 5 else "MULBAGAL_APMC"
            mname = "Mulabagilu" if idx < 5 else "Mulbagal APMC"
            price_qtl = 1000.0 + idx * 100.0
            rows.append(
                {
                    "report_date": d,
                    "state": "Karnataka",
                    "district": "Kolar",
                    "commodity": "Tomato",
                    "market_raw": mname,
                    "market": mname,
                    "market_id": mid,
                    "variety": "Tomato",
                    "grade": "Local",
                    "price_unit": "Rs/Quintal",
                    "min_price_rs_qtl": price_qtl - 200,
                    "modal_price_rs_qtl": price_qtl,
                    "max_price_rs_qtl": price_qtl + 200,
                    "min_price_rs_per_kg": (price_qtl - 200) / 100.0,
                    "modal_price_rs_per_kg": price_qtl / 100.0,
                    "max_price_rs_per_kg": (price_qtl + 200) / 100.0,
                    "source_name": "data.gov.in / AGMARKNET",
                    "source_file": "test.xlsx",
                    "source_fetched_at": "2026-12-01T00:00:00+05:30",
                    "source_row_id": idx + 1,
                }
            )
        df = pd.DataFrame(rows)
        settings = Settings(app_env="test", freshness_stale_after_days=7)
        resp = build_market_trends(
            df,
            settings,
            variety="Tomato",
            grade="Local",
            include_aliases=True,
            as_of_date=dt.date(2026, 11, 20),
        )
        self.assertEqual(resp.count, 1)
        trend = resp.trends[0]
        self.assertEqual(trend.canonical_market_id, "MULBAGAL_APMC")
        self.assertEqual(trend.source_market_ids, ["MULABAGILU", "MULBAGAL_APMC"])
        self.assertEqual(trend.total_observations, 10)
        self.assertEqual([w.window_observations for w in trend.windows], [7, 14, 30])
        self.assertEqual(trend.windows[0].actual_observations, 7)
        self.assertTrue(trend.windows[0].is_irregular_cadence)
        self.assertIn("observations", trend.windows[0].window_label)

    def test_trends_endpoint_serves_real_dataset(self) -> None:
        clear_repository_cache()
        app = create_app()
        client = TestClient(app)
        resp = client.get(
            "/api/v1/trends",
            params={"variety": "Tomato", "grade": "Local", "as_of_date": "2026-12-01"},
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertGreater(body["count"], 0)
        canon_ids = {t["canonical_market_id"] for t in body["trends"]}
        self.assertIn("KOLAR_APMC", canon_ids)
        self.assertIn("BANGARPET_APMC", canon_ids)
        self.assertIn("MULBAGAL_APMC", canon_ids)
        self.assertIn("SRINIVASAPUR_APMC", canon_ids)


if __name__ == "__main__":
    unittest.main()
