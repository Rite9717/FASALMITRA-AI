"""Unit tests for canonical price ingestion and date/unit normalization."""

from __future__ import annotations

import datetime as dt
import json
import unittest

import pandas as pd

from scripts.ingest_prices import (
    make_market_id,
    normalize_market_prices,
    parse_agmarknet_excel_date,
)


class ParseExcelDateTests(unittest.TestCase):
    def test_unswaps_excel_datetime_when_day_le_12(self) -> None:
        # Original string '12/11/2026' (12 Nov 2026) became datetime(2026, 12, 11) in US locale.
        excel_dt = dt.datetime(2026, 12, 11, 0, 0)
        self.assertEqual(parse_agmarknet_excel_date(excel_dt), dt.date(2026, 11, 12))

    def test_parses_ddmmyyyy_string_when_day_gt_12(self) -> None:
        self.assertEqual(parse_agmarknet_excel_date("24/11/2026"), dt.date(2026, 11, 24))

    def test_returns_none_for_missing_or_invalid_date(self) -> None:
        self.assertIsNone(parse_agmarknet_excel_date(None))
        self.assertIsNone(parse_agmarknet_excel_date("not-a-date"))


class NormalizeMarketPricesTests(unittest.TestCase):
    def test_exact_unrounded_conversion_and_validation_flags(self) -> None:
        raw = pd.DataFrame(
            [
                {
                    "Arrival_Date": "19/11/2026",
                    "Commodity": "Tomato",
                    "Commodity_Code": 78,
                    "District": "Kolar",
                    "Grade": "Local",
                    "Market": "Kolar APMC",
                    "Min_Price": 1111,
                    "Modal_Price": 1255,
                    "Max_Price": 1445,
                    "State": "Karnataka",
                    "Variety": "Tomato",
                },
                {
                    "Arrival_Date": "19/11/2026",
                    "Commodity": "Tomato",
                    "Commodity_Code": 78,
                    "District": "Kolar",
                    "Grade": "Local",
                    "Market": "Kolar APMC",
                    "Min_Price": 1111,
                    "Modal_Price": 1299,
                    "Max_Price": 1445,
                    "State": "Karnataka",
                    "Variety": "Tomato",
                },
                {
                    "Arrival_Date": None,
                    "Commodity": "Tomato",
                    "Commodity_Code": 78,
                    "District": "Kolar",
                    "Grade": "FAQ",
                    "Market": "Bangarpet APMC",
                    "Min_Price": 1500,
                    "Modal_Price": 1200,
                    "Max_Price": 1000,
                    "State": "Karnataka",
                    "Variety": "Tomato",
                },
            ]
        )

        norm = normalize_market_prices(
            raw,
            source_file="sample.xlsx",
            source_fetched_at="2026-11-27T23:20:53+05:30",
        )

        self.assertEqual(make_market_id("Kolar APMC"), "KOLAR_APMC")
        self.assertAlmostEqual(norm.loc[0, "min_price_rs_per_kg"], 11.11, places=6)
        self.assertAlmostEqual(norm.loc[0, "modal_price_rs_per_kg"], 12.55, places=6)
        self.assertAlmostEqual(norm.loc[0, "max_price_rs_per_kg"], 14.45, places=6)
        self.assertEqual(norm.loc[0, "price_unit"], "Rs/Quintal")
        self.assertTrue(bool(norm.loc[0, "is_valid"]))

        flags_0 = json.loads(norm.loc[0, "quality_flags"])
        self.assertIn("duplicate_key", flags_0)
        self.assertIn("duplicate_market_date", flags_0)

        self.assertFalse(bool(norm.loc[2, "is_valid"]))
        flags_2 = json.loads(norm.loc[2, "quality_flags"])
        self.assertIn("missing_date", flags_2)
        self.assertIn("min_gt_modal", flags_2)
        self.assertIn("modal_gt_max", flags_2)
        self.assertIn("min_gt_max", flags_2)


if __name__ == "__main__":
    unittest.main()
