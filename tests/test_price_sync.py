"""Tests for automatic OGD daily market-price sync service and endpoint."""

from __future__ import annotations

import datetime as dt
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd
from fastapi.testclient import TestClient

from backend.app.core.config import Settings, get_settings
from backend.app.main import create_app
from backend.app.repositories.market_repository import (
    clear_repository_cache,
    get_market_prices_df,
)
from backend.app.services import price_sync


class PriceSyncTests(unittest.TestCase):
    def setUp(self) -> None:
        clear_repository_cache()
        price_sync._LAST_ATTEMPT_MONOTONIC = None
        price_sync._LAST_SYNC_STATUS.update(
            {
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
        )

    def tearDown(self) -> None:
        clear_repository_cache()

    def test_records_to_canonical_df_handles_history_and_current_schemas(self) -> None:
        records = [
            {
                "Arrival_Date": "09/12/2026",
                "State": "Karnataka",
                "District": "Kolar",
                "Market": "Kolar APMC",
                "Commodity": "Tomato",
                "Variety": "Tomato",
                "Grade": "Local",
                "Min_Price": 300,
                "Modal_Price": 930,
                "Max_Price": 1860,
            },
            {
                "arrival_date": "13/12/2026",
                "state": "Karnataka",
                "district": "Kolar",
                "market": "Bangarpet APMC",
                "commodity": "Tomato",
                "variety": "Hybrid",
                "grade": "Local",
                "min_price": "1000",
                "modal_price": "1500",
                "max_price": "2000",
            },
            {
                "arrival_date": "13/12/2026",
                "state": "Karnataka",
                "district": "Kolar",
                "market": "Mulbagal APMC",
                "commodity": "Tomato",
                "variety": "Tomato",
                "grade": "Local",
                "min_price": 2000,
                "modal_price": 1000,
                "max_price": 2500,
            },
        ]
        df = price_sync.records_to_canonical_df(
            records,
            source_file="ogd/test",
            source_fetched_at="2026-12-13T16:00:00+05:30",
        )
        self.assertEqual(len(df), 3)
        self.assertEqual(df.iloc[0]["market_id"], "KOLAR_APMC")
        self.assertAlmostEqual(float(df.iloc[0]["modal_price_rs_per_kg"]), 9.30)
        self.assertTrue(bool(df.iloc[0]["is_valid"]))

        self.assertEqual(df.iloc[1]["market_id"], "BANGARPET_APMC")
        self.assertAlmostEqual(float(df.iloc[1]["modal_price_rs_per_kg"]), 15.0)
        self.assertTrue(bool(df.iloc[1]["is_valid"]))

        self.assertFalse(bool(df.iloc[2]["is_valid"]))
        self.assertIn("min_gt_modal", str(df.iloc[2]["quality_flags"]))

    def test_merge_and_save_prices_deduplicates_and_reloads_cache(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            parquet_path = Path(tmp) / "market_prices.parquet"
            initial = price_sync.records_to_canonical_df(
                [
                    {
                        "Arrival_Date": "26/11/2026",
                        "State": "Karnataka",
                        "District": "Kolar",
                        "Market": "Bangarpet APMC",
                        "Commodity": "Tomato",
                        "Variety": "Tomato",
                        "Grade": "Local",
                        "Min_Price": 1000,
                        "Modal_Price": 1500,
                        "Max_Price": 2000,
                    }
                ],
                source_file="seed.xlsx",
                source_fetched_at="2026-11-27T10:00:00+05:30",
                source_name="data.gov.in / AGMARKNET",
            )
            added1, before1, after1 = price_sync.merge_and_save_prices(parquet_path, initial)
            self.assertEqual(added1, 1)
            self.assertIsNone(before1)
            self.assertEqual(after1, dt.date(2026, 11, 26))

            # Prime repository cache
            cached_df = get_market_prices_df(parquet_path)
            self.assertEqual(len(cached_df), 1)

            # Merge 1 duplicate + 1 new date
            incoming = price_sync.records_to_canonical_df(
                [
                    {
                        "Arrival_Date": "26/11/2026",
                        "State": "Karnataka",
                        "District": "Kolar",
                        "Market": "Bangarpet APMC",
                        "Commodity": "Tomato",
                        "Variety": "Tomato",
                        "Grade": "Local",
                        "Min_Price": 9999,
                        "Modal_Price": 9999,
                        "Max_Price": 9999,
                    },
                    {
                        "Arrival_Date": "09/12/2026",
                        "State": "Karnataka",
                        "District": "Kolar",
                        "Market": "Kolar APMC",
                        "Commodity": "Tomato",
                        "Variety": "Tomato",
                        "Grade": "Local",
                        "Min_Price": 300,
                        "Modal_Price": 930,
                        "Max_Price": 1860,
                    },
                ],
                source_file="ogd/3598",
                source_fetched_at="2026-12-13T16:00:00+05:30",
            )
            added2, before2, after2 = price_sync.merge_and_save_prices(parquet_path, incoming)
            self.assertEqual(added2, 1)
            self.assertEqual(before2, dt.date(2026, 11, 26))
            self.assertEqual(after2, dt.date(2026, 12, 9))

            reloaded = get_market_prices_df(parquet_path)
            self.assertEqual(len(reloaded), 2)
            # Audited row kept intact (15.0 Rs/kg, not overwritten by 99.99)
            row_nov = reloaded[reloaded["report_date"] == dt.date(2026, 11, 26)].iloc[0]
            self.assertAlmostEqual(float(row_nov["modal_price_rs_per_kg"]), 15.0)
            self.assertEqual(row_nov["source_name"], "data.gov.in / AGMARKNET")
            self.assertTrue(parquet_path.with_suffix(".csv").is_file())

    def test_sync_endpoint_and_error_resilience(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            parquet_path = Path(tmp) / "market_prices.parquet"
            today_ist = dt.datetime.now(tz=price_sync.IST).date()
            seed_date = today_ist - dt.timedelta(days=2)
            target_add_date = today_ist - dt.timedelta(days=1)
            seed = price_sync.records_to_canonical_df(
                [
                    {
                        "Arrival_Date": seed_date.strftime("%d/%m/%Y"),
                        "State": "Karnataka",
                        "District": "Kolar",
                        "Market": "Kolar APMC",
                        "Commodity": "Tomato",
                        "Variety": "Tomato",
                        "Grade": "Local",
                        "Min_Price": 500,
                        "Modal_Price": 1000,
                        "Max_Price": 1400,
                    }
                ],
                source_file="seed.xlsx",
                source_fetched_at="2026-12-10T18:00:00+05:30",
            )
            price_sync.merge_and_save_prices(parquet_path, seed)

            test_settings = Settings(
                app_env="test",
                market_prices_path=parquet_path,
                auto_price_sync_on_startup=False,
                price_sync_lookback_days=1,
                price_sync_max_days_back=5,
            )
            app = create_app()
            app.dependency_overrides[get_settings] = lambda: test_settings
            client = TestClient(app)

            with (
                patch.object(
                    price_sync,
                    "fetch_ogd_history_for_date",
                    side_effect=lambda target_date, **_: (
                        [
                            {
                                "Arrival_Date": target_date.strftime("%d/%m/%Y"),
                                "State": "Karnataka",
                                "District": "Kolar",
                                "Market": "Bangarpet APMC",
                                "Commodity": "Tomato",
                                "Variety": "Tomato",
                                "Grade": "Local",
                                "Min_Price": 1000,
                                "Modal_Price": 1500,
                                "Max_Price": 1800,
                            }
                        ]
                        if target_date == target_add_date
                        else []
                    ),
                ),
                patch.object(price_sync, "fetch_ogd_current_day", return_value=[]),
            ):
                resp = client.post("/api/v1/markets/sync?force=true")
                self.assertEqual(resp.status_code, 200)
                body = resp.json()
                self.assertEqual(body["status"], "updated")
                self.assertEqual(body["added_rows"], 1)
                self.assertEqual(body["latest_report_date_after"], target_add_date.isoformat())

                health = client.get("/health").json()
                self.assertEqual(health["record_count"], 2)
                self.assertEqual(health["latest_report_date"], target_add_date.isoformat())

            # Failure should never crash or corrupt local data
            with patch.object(
                price_sync, "fetch_ogd_history_for_date", side_effect=RuntimeError("network down")
            ):
                err_resp = client.post("/api/v1/markets/sync?force=true")
                self.assertEqual(err_resp.status_code, 200)
                err_body = err_resp.json()
                self.assertEqual(err_body["status"], "error")
                self.assertIn("network down", err_body["error"])
                self.assertEqual(len(get_market_prices_df(parquet_path)), 2)


if __name__ == "__main__":
    unittest.main()
