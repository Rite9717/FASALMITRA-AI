"""API tests for GET /health, GET /api/v1/markets, and GET /api/v1/prices."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import pandas as pd
from fastapi.testclient import TestClient

from backend.app.core.config import Settings, get_settings
from backend.app.main import create_app
from backend.app.repositories.market_repository import clear_repository_cache


def _build_sample_csv(path: Path) -> None:
    rows = [
        # KOLAR_APMC: recent Tomato (2026-11-30) and older Hybrid (2026-11-29) -> multiple varieties
        {
            "source_name": "data.gov.in / AGMARKNET",
            "source_fetched_at": "2026-12-01T09:00:00+05:30",
            "source_file": "test.xlsx",
            "source_row_id": 10,
            "report_date": "2026-11-30",
            "state": "Karnataka",
            "district": "Kolar",
            "commodity": "Tomato",
            "market_raw": "Kolar APMC",
            "market": "Kolar APMC",
            "market_id": "KOLAR_APMC",
            "variety": "Tomato",
            "grade": "Local",
            "price_unit": "Rs/Quintal",
            "min_price_rs_qtl": 955.0,
            "modal_price_rs_qtl": 1255.0,
            "max_price_rs_qtl": 1555.0,
            "min_price_rs_per_kg": 9.55,
            "modal_price_rs_per_kg": 12.55,
            "max_price_rs_per_kg": 15.55,
            "arrivals_quantity": None,
            "arrivals_unit": None,
            "is_valid": True,
            "quality_flags": json.dumps([]),
        },
        {
            "source_name": "data.gov.in / AGMARKNET",
            "source_fetched_at": "2026-12-01T09:00:00+05:30",
            "source_file": "test.xlsx",
            "source_row_id": 11,
            "report_date": "2026-11-29",
            "state": "Karnataka",
            "district": "Kolar",
            "commodity": "Tomato",
            "market_raw": "Kolar APMC",
            "market": "Kolar APMC",
            "market_id": "KOLAR_APMC",
            "variety": "Hybrid",
            "grade": "Local",
            "price_unit": "Rs/Quintal",
            "min_price_rs_qtl": 1000.0,
            "modal_price_rs_qtl": 1333.0,
            "max_price_rs_qtl": 1600.0,
            "min_price_rs_per_kg": 10.0,
            "modal_price_rs_per_kg": 13.33,
            "max_price_rs_per_kg": 16.0,
            "arrivals_quantity": None,
            "arrivals_unit": None,
            "is_valid": True,
            "quality_flags": json.dumps([]),
        },
        # BANGARPET_APMC: delayed (5 days old relative to 2026-12-01)
        {
            "source_name": "data.gov.in / AGMARKNET",
            "source_fetched_at": "2026-12-01T09:00:00+05:30",
            "source_file": "test.xlsx",
            "source_row_id": 12,
            "report_date": "2026-11-26",
            "state": "Karnataka",
            "district": "Kolar",
            "commodity": "Tomato",
            "market_raw": "Bangarpet APMC",
            "market": "Bangarpet APMC",
            "market_id": "BANGARPET_APMC",
            "variety": "Tomato",
            "grade": "Local",
            "price_unit": "Rs/Quintal",
            "min_price_rs_qtl": 800.0,
            "modal_price_rs_qtl": 1100.0,
            "max_price_rs_qtl": 1400.0,
            "min_price_rs_per_kg": 8.0,
            "modal_price_rs_per_kg": 11.0,
            "max_price_rs_per_kg": 14.0,
            "arrivals_quantity": None,
            "arrivals_unit": None,
            "is_valid": True,
            "quality_flags": json.dumps([]),
        },
        # MALUR_APMC: stale record (20 days old relative to 2026-12-01)
        {
            "source_name": "data.gov.in / AGMARKNET",
            "source_fetched_at": "2026-12-01T09:00:00+05:30",
            "source_file": "test.xlsx",
            "source_row_id": 13,
            "report_date": "2026-11-11",
            "state": "Karnataka",
            "district": "Kolar",
            "commodity": "Tomato",
            "market_raw": "Malur APMC",
            "market": "Malur APMC",
            "market_id": "MALUR_APMC",
            "variety": "Tomato",
            "grade": "Local",
            "price_unit": "Rs/Quintal",
            "min_price_rs_qtl": 700.0,
            "modal_price_rs_qtl": 1000.0,
            "max_price_rs_qtl": 1200.0,
            "min_price_rs_per_kg": 7.0,
            "modal_price_rs_per_kg": 10.0,
            "max_price_rs_per_kg": 12.0,
            "arrivals_quantity": None,
            "arrivals_unit": None,
            "is_valid": True,
            "quality_flags": json.dumps([]),
        },
    ]
    pd.DataFrame(rows).to_csv(path, index=False)


class MarketsAndPricesAPITests(unittest.TestCase):
    def setUp(self) -> None:
        clear_repository_cache()
        self.temp_dir = tempfile.TemporaryDirectory()
        self.csv_path = Path(self.temp_dir.name) / "market_prices.csv"
        _build_sample_csv(self.csv_path)

        test_settings = Settings(
            app_env="test",
            market_prices_path=self.csv_path,
            freshness_recent_max_days=2,
            freshness_stale_after_days=7,
        )
        self.app = create_app()
        self.app.dependency_overrides[get_settings] = lambda: test_settings
        self.client = TestClient(self.app)

    def tearDown(self) -> None:
        self.app.dependency_overrides.clear()
        clear_repository_cache()
        self.temp_dir.cleanup()

    def test_health_reports_loaded_data(self) -> None:
        resp = self.client.get("/health")
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["status"], "ok")
        self.assertTrue(body["data_loaded"])
        self.assertEqual(body["record_count"], 4)

    def test_markets_returns_units_unrounded_prices_and_freshness(self) -> None:
        resp = self.client.get(
            "/api/v1/markets",
            params={"commodity": "Tomato", "district": "Kolar", "as_of_date": "2026-12-01"},
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["count"], 3)

        by_id = {m["market_id"]: m for m in body["markets"]}
        kolar = by_id["KOLAR_APMC"]
        self.assertEqual(kolar["price_unit"], "Rs/Quintal")
        self.assertEqual(kolar["display_unit"], "Rs/kg")
        self.assertEqual(kolar["latest_modal_price_rs_qtl"], 1255.0)
        self.assertAlmostEqual(kolar["latest_modal_price_rs_per_kg"], 12.55, places=6)
        self.assertEqual(kolar["source"]["source_name"], "data.gov.in / AGMARKNET")
        self.assertEqual(kolar["freshness"]["status"], "recent")
        self.assertFalse(kolar["freshness"]["is_live"])
        self.assertIn("latest report date: 2026-11-30", kolar["freshness"]["display_label"])
        self.assertTrue(kolar["multiple_varieties"])

        bangarpet = by_id["BANGARPET_APMC"]
        self.assertEqual(bangarpet["freshness"]["status"], "delayed")
        self.assertFalse(bangarpet["freshness"]["is_stale"])
        self.assertFalse(bangarpet["freshness"]["is_live"])

        malur = by_id["MALUR_APMC"]
        self.assertEqual(malur["freshness"]["status"], "stale")
        self.assertTrue(malur["freshness"]["is_stale"])
        self.assertIn("stale", malur["freshness"]["display_label"])

    def test_prices_no_market_returns_404(self) -> None:
        resp = self.client.get(
            "/api/v1/prices",
            params={"market_id": "NON_EXISTENT_APMC", "as_of_date": "2026-12-01"},
        )
        self.assertEqual(resp.status_code, 404)
        detail = resp.json()["detail"]
        self.assertEqual(detail["error"], "market_not_found")
        self.assertIn("KOLAR_APMC", detail["available_markets"])

    def test_markets_no_market_for_district_returns_empty_with_warning(self) -> None:
        resp = self.client.get(
            "/api/v1/markets",
            params={"commodity": "Tomato", "district": "UnknownDistrict"},
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["count"], 0)
        self.assertEqual(body["markets"], [])
        self.assertTrue(len(body["warnings"]) >= 1)

    def test_prices_no_record_in_date_range_returns_empty_with_warning(self) -> None:
        resp = self.client.get(
            "/api/v1/prices",
            params={
                "market_id": "KOLAR_APMC",
                "from_date": "2026-12-15",
                "to_date": "2026-12-20",
                "as_of_date": "2026-12-01",
            },
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["count"], 0)
        self.assertFalse(body["data_available"])
        self.assertEqual(body["observations"], [])
        self.assertTrue(any("No price records found" in w for w in body["warnings"]))

    def test_prices_stale_record_flags_stale_and_avoids_live_label(self) -> None:
        resp = self.client.get(
            "/api/v1/prices",
            params={
                "market_id": "MALUR_APMC",
                "as_of_date": "2026-12-01",
                "stale_after_days": 7,
            },
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertTrue(body["data_available"])
        self.assertEqual(body["count"], 1)
        self.assertEqual(body["freshness"]["status"], "stale")
        self.assertTrue(body["freshness"]["is_stale"])
        self.assertFalse(body["freshness"]["is_live"])
        self.assertEqual(body["freshness"]["age_days"], 20)
        self.assertIn("latest report date: 2026-11-11", body["freshness"]["display_label"])
        self.assertTrue(any("not live prices" in w for w in body["warnings"]))

    def test_prices_unknown_variety_returns_no_data_and_lists_available(self) -> None:
        resp = self.client.get(
            "/api/v1/prices",
            params={
                "market_id": "KOLAR_APMC",
                "variety": "PurpleHeirloom",
                "as_of_date": "2026-12-01",
            },
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["count"], 0)
        self.assertFalse(body["data_available"])
        self.assertEqual(body["available_varieties"], ["Hybrid", "Tomato"])
        self.assertTrue(any("Unknown or unavailable variety" in w for w in body["warnings"]))

    def test_prices_multiple_varieties_warns_and_preserves_exact_rs_per_kg(self) -> None:
        resp = self.client.get(
            "/api/v1/prices",
            params={"market_id": "KOLAR_APMC", "as_of_date": "2026-12-01"},
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["count"], 2)
        self.assertTrue(body["multiple_varieties"])
        self.assertEqual(body["varieties_present"], ["Hybrid", "Tomato"])
        self.assertTrue(any("Multiple varieties returned" in w for w in body["warnings"]))

        hybrid_obs = [o for o in body["observations"] if o["variety"] == "Hybrid"][0]
        self.assertEqual(hybrid_obs["modal_price_rs_qtl"], 1333.0)
        self.assertAlmostEqual(hybrid_obs["modal_price_rs_per_kg"], 13.33, places=6)
        self.assertEqual(hybrid_obs["price_unit"], "Rs/Quintal")
        self.assertEqual(hybrid_obs["display_unit"], "Rs/kg")

        # Explicit variety filter narrows to only that variety
        filtered = self.client.get(
            "/api/v1/prices",
            params={
                "market_id": "KOLAR_APMC",
                "variety": "Hybrid",
                "as_of_date": "2026-12-01",
            },
        )
        self.assertEqual(filtered.status_code, 200)
        fbody = filtered.json()
        self.assertEqual(fbody["count"], 1)
        self.assertFalse(fbody["multiple_varieties"])
        self.assertEqual(fbody["varieties_present"], ["Hybrid"])


class CanonicalDatasetSmokeTests(unittest.TestCase):
    def test_real_canonical_dataset_serves_kolar_markets(self) -> None:
        clear_repository_cache()
        app = create_app()
        client = TestClient(app)

        markets_resp = client.get(
            "/api/v1/markets",
            params={"commodity": "Tomato", "district": "Kolar", "as_of_date": "2026-12-01"},
        )
        self.assertEqual(markets_resp.status_code, 200)
        mbody = markets_resp.json()
        self.assertGreater(mbody["count"], 0)
        market_ids = {m["market_id"] for m in mbody["markets"]}
        for expected in ("KOLAR_APMC", "BANGARPET_APMC", "MULBAGAL_APMC", "SRINIVASAPUR_APMC"):
            self.assertIn(expected, market_ids)

        prices_resp = client.get(
            "/api/v1/prices",
            params={
                "market_id": "KOLAR_APMC",
                "as_of_date": "2026-12-01",
                "limit": 10,
            },
        )
        self.assertEqual(prices_resp.status_code, 200)
        pbody = prices_resp.json()
        self.assertTrue(pbody["data_available"])
        self.assertGreaterEqual(pbody["latest_report_date"], "2026-11-24")
        self.assertEqual(pbody["price_unit"], "Rs/Quintal")
        self.assertEqual(pbody["display_unit"], "Rs/kg")


if __name__ == "__main__":
    unittest.main()
