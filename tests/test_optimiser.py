"""Unit and API tests for Day 6 net-realisation calculator and POST /api/v1/optimise."""

from __future__ import annotations

import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path

import pandas as pd
from fastapi.testclient import TestClient

from backend.app.core.config import Settings, get_settings
from backend.app.main import create_app
from backend.app.repositories.market_repository import clear_repository_cache
from backend.app.services.optimiser import (
    calculate_net_realisation,
    quintals_to_kg,
    rs_per_quintal_to_rs_per_kg,
)


class NetRealisationUnitTests(unittest.TestCase):
    def test_qtl_and_quintals_conversion_and_percentage_commission(self) -> None:
        qty_kg = quintals_to_kg(20)  # 2,000 kg
        price_kg = rs_per_quintal_to_rs_per_kg(1465)  # 14.65 Rs/kg (unrounded)
        self.assertEqual(qty_kg, 2000.0)
        self.assertAlmostEqual(price_kg, 14.65, places=6)

        # gross = 2000 * 14.65 = 29,300
        # commission = 50 + 0.05 * 29,300 = 50 + 1,465 = 1,515
        # total deductions = 250 + 200 + 150 + 1515 = 2,115
        # net = 27,185 -> per kg = 13.5925 -> 13.59
        b = calculate_net_realisation(
            original_quantity_kg=qty_kg,
            expected_modal_price_rs_qtl=1465,
            transport_cost_rs=250,
            loading_unloading_rs=200,
            market_fee_rs=150,
            fixed_commission_rs=50,
            commission_rate=0.05,
        )
        self.assertEqual(b.gross_value_rs, 29300.0)
        self.assertEqual(b.commission_rs, 1515.0)
        self.assertEqual(b.known_deductions_total_rs, 2115.0)
        self.assertEqual(b.net_realisation_rs, 27185.0)
        self.assertEqual(b.net_realisation_per_kg, 13.59)
        self.assertEqual(b.cost_completeness, "complete")
        self.assertFalse(b.is_incomplete_estimate)

    def test_zero_costs_is_complete_while_missing_costs_flags_incomplete(self) -> None:
        zero_b = calculate_net_realisation(
            original_quantity_kg=1000,
            expected_modal_price_rs_per_kg=12.0,
            transport_cost_rs=0.0,
            loading_unloading_rs=0.0,
            market_fee_rs=0.0,
            fixed_commission_rs=0.0,
        )
        self.assertEqual(zero_b.net_realisation_rs, 12000.0)
        self.assertEqual(zero_b.cost_completeness, "complete")
        self.assertEqual(zero_b.unknown_costs, [])

        missing_b = calculate_net_realisation(
            original_quantity_kg=1000,
            expected_modal_price_rs_per_kg=12.0,
            transport_cost_rs=250.0,
            loading_unloading_rs=None,
            market_fee_rs=None,
            fixed_commission_rs=None,
            commission_rate=None,
        )
        self.assertEqual(missing_b.cost_completeness, "incomplete")
        self.assertTrue(missing_b.is_incomplete_estimate)
        self.assertIn("commission", missing_b.unknown_costs)
        self.assertIn("market_fee", missing_b.unknown_costs)
        self.assertIsNone(missing_b.commission_rs)
        self.assertIsNone(missing_b.market_fee_rs)

    def test_denominator_uses_original_quantity_and_handles_cost_range_and_roundoff(self) -> None:
        # 1333 Rs/qtl = 13.33 Rs/kg; 900 kg saleable out of 1000 kg harvested
        # gross = 900 * 13.33 = 11,997.00
        # transport range 300..500 -> midpoint 400, market_fee=100, loading=50, commission=0
        # net midpoint = 11,997 - 550 = 11,447 -> per kg harvested = 11.447 -> 11.45
        b = calculate_net_realisation(
            original_quantity_kg=1000,
            saleable_quantity_kg=900,
            expected_modal_price_rs_qtl=1333,
            transport_cost_low_rs=300,
            transport_cost_high_rs=500,
            loading_unloading_rs=50,
            market_fee_rs=100,
            fixed_commission_rs=0,
        )
        self.assertEqual(b.saleable_quantity_kg, 900.0)
        self.assertEqual(b.gross_value_rs, 11997.0)
        self.assertEqual(b.net_realisation_rs, 11447.0)
        self.assertEqual(b.net_realisation_per_kg, 11.45)
        self.assertEqual(b.net_realisation_optimistic_rs, 11547.0)
        self.assertEqual(b.net_realisation_conservative_rs, 11347.0)

    def test_negative_inputs_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            calculate_net_realisation(
                original_quantity_kg=-100,
                expected_modal_price_rs_per_kg=10.0,
            )
        with self.assertRaises(ValueError):
            calculate_net_realisation(
                original_quantity_kg=100,
                expected_modal_price_rs_per_kg=-5.0,
            )
        with self.assertRaises(ValueError):
            calculate_net_realisation(
                original_quantity_kg=100,
                expected_modal_price_rs_per_kg=10.0,
                transport_cost_rs=-50.0,
            )
        with self.assertRaises(ValueError):
            calculate_net_realisation(
                original_quantity_kg=100,
                expected_modal_price_rs_per_kg=10.0,
                commission_rate=1.5,
            )


class OptimiseAPITests(unittest.TestCase):
    def setUp(self) -> None:
        clear_repository_cache()
        self.temp_dir = tempfile.TemporaryDirectory()
        self.csv_path = Path(self.temp_dir.name) / "market_prices.csv"
        rows = [
            # Market A has higher quoted price (15.0/kg) vs Market B (14.5/kg)
            {
                "source_name": "data.gov.in / AGMARKNET",
                "source_fetched_at": "2026-12-01T09:00:00+05:30",
                "source_file": "test.xlsx",
                "source_row_id": 1,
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
                "min_price_rs_qtl": 1200.0,
                "modal_price_rs_qtl": 1500.0,
                "max_price_rs_qtl": 1800.0,
                "min_price_rs_per_kg": 12.0,
                "modal_price_rs_per_kg": 15.0,
                "max_price_rs_per_kg": 18.0,
                "arrivals_quantity": None,
                "arrivals_unit": None,
                "is_valid": True,
                "quality_flags": json.dumps([]),
            },
            {
                "source_name": "data.gov.in / AGMARKNET",
                "source_fetched_at": "2026-12-01T09:00:00+05:30",
                "source_file": "test.xlsx",
                "source_row_id": 2,
                "report_date": "2026-11-24",
                "state": "Karnataka",
                "district": "Kolar",
                "commodity": "Tomato",
                "market_raw": "Kolar APMC",
                "market": "Kolar APMC",
                "market_id": "KOLAR_APMC",
                "variety": "Tomato",
                "grade": "Local",
                "price_unit": "Rs/Quintal",
                "min_price_rs_qtl": 1200.0,
                "modal_price_rs_qtl": 1450.0,
                "max_price_rs_qtl": 1700.0,
                "min_price_rs_per_kg": 12.0,
                "modal_price_rs_per_kg": 14.5,
                "max_price_rs_per_kg": 17.0,
                "arrivals_quantity": None,
                "arrivals_unit": None,
                "is_valid": True,
                "quality_flags": json.dumps([]),
            },
        ]
        pd.DataFrame(rows).to_csv(self.csv_path, index=False)

        test_settings = Settings(app_env="test", market_prices_path=self.csv_path)
        self.app = create_app()
        self.app.dependency_overrides[get_settings] = lambda: test_settings
        self.client = TestClient(self.app)

    def tearDown(self) -> None:
        self.app.dependency_overrides.clear()
        clear_repository_cache()
        self.temp_dir.cleanup()

    def test_t1_highest_price_is_not_highest_net_and_wait_blocked_without_storage(self) -> None:
        # 2000 kg:
        # Bangarpet = 15.0/kg -> gross 30,000 - transport 2,500 - fee 300 - comm 1,500 = 25,700
        # Kolar = 14.5/kg -> gross 29,000 - transport 250 - fee 290 - comm 0 = 28,460 (WINS!)
        payload = {
            "request_id": "test_t1",
            "commodity": "Tomato",
            "district": "Kolar",
            "variety": "Tomato",
            "grade": "Local",
            "quantity_kg": 2000,
            "harvest_date": "2026-11-26",
            "sell_by_date": "2026-11-27",
            "cash_urgency": "today",
            "storage_available": False,
            "options": [
                {
                    "option_id": "bangarpet_now",
                    "market_id": "BANGARPET_APMC",
                    "action": "sell_now",
                    "target_sale_date": "2026-11-26",
                    "costs": {
                        "transport_cost_rs": 2500,
                        "transport_source": "farmer_quote",
                        "loading_unloading_rs": 0,
                        "market_fee_rs": 300,
                        "commission_rate": 0.05,
                    },
                },
                {
                    "option_id": "kolar_now",
                    "market_id": "KOLAR_APMC",
                    "action": "sell_now",
                    "target_sale_date": "2026-11-26",
                    "costs": {
                        "transport_cost_rs": 250,
                        "transport_source": "farmer_quote",
                        "loading_unloading_rs": 0,
                        "market_fee_rs": 290,
                        "fixed_commission_rs": 0,
                    },
                },
                {
                    "option_id": "kolar_wait",
                    "market_id": "KOLAR_APMC",
                    "action": "wait_1_day",
                    "target_sale_date": "2026-11-27",
                    "expected_modal_price_rs_per_kg": 18.0,
                    "costs": {
                        "transport_cost_rs": 250,
                        "transport_source": "farmer_quote",
                        "loading_unloading_rs": 0,
                        "market_fee_rs": 290,
                        "fixed_commission_rs": 0,
                        "storage_cost_rs": 100,
                    },
                },
            ],
        }
        resp = self.client.post("/api/v1/optimise", json=payload)
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["best_feasible_option_id"], "kolar_now")
        self.assertEqual(body["options"][0]["option_id"], "kolar_now")
        self.assertEqual(body["options"][0]["breakdown"]["net_realisation_rs"], 28460.0)
        self.assertEqual(body["options"][1]["option_id"], "bangarpet_now")
        self.assertEqual(body["options"][1]["breakdown"]["net_realisation_rs"], 25700.0)
        # Wait option infeasible due to no storage + urgent cash today
        wait_opt = body["options"][2]
        self.assertEqual(wait_opt["option_id"], "kolar_wait")
        self.assertFalse(wait_opt["feasible"])
        self.assertGreaterEqual(len(wait_opt["infeasible_reasons"]), 2)

    def test_rejects_negative_cost_with_422(self) -> None:
        resp = self.client.post(
            "/api/v1/optimise",
            json={
                "quantity_kg": 1000,
                "options": [
                    {
                        "market_id": "KOLAR_APMC",
                        "costs": {"transport_cost_rs": -10},
                    }
                ],
            },
        )
        self.assertEqual(resp.status_code, 422)


if __name__ == "__main__":
    unittest.main()
