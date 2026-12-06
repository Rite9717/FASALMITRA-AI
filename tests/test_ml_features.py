"""Unit tests for causal ML feature engineering (Items 1-3) and zero-leakage guarantees."""

from __future__ import annotations

import math
import unittest

import pandas as pd

from backend.app.ml.features import build_feature_dataset, derive_market_group


def _make_row(
    report_date: str,
    *,
    market_id: str = "KOLAR_APMC",
    variety: str = "Tomato",
    grade: str = "Local",
    min_kg: float = 10.0,
    modal_kg: float = 12.0,
    max_kg: float = 14.0,
    source_row_id: int = 1,
) -> dict[str, object]:
    return {
        "report_date": report_date,
        "market_id": market_id,
        "variety": variety,
        "grade": grade,
        "min_price_rs_per_kg": min_kg,
        "modal_price_rs_per_kg": modal_kg,
        "max_price_rs_per_kg": max_kg,
        "source_row_id": source_row_id,
    }


class FeatureEngineeringTests(unittest.TestCase):
    def test_exact_calendar_lags_and_missing_gap_handling(self) -> None:
        # Dates: Nov 1, Nov 2, (gap Nov 3), Nov 4, Nov 5
        df = pd.DataFrame(
            [
                _make_row("2026-11-01", modal_kg=10.0),
                _make_row("2026-11-02", modal_kg=12.0),
                _make_row("2026-11-04", modal_kg=15.0),
                _make_row("2026-11-05", modal_kg=18.0),
            ]
        )
        feat = build_feature_dataset(df)

        # Nov 2 has exact t-1 (Nov 1 = 10.0) and exact t+1? No (Nov 3 missing) -> target_y NaN!
        nov2 = feat[feat["report_date"] == "2026-11-02"].iloc[0]
        self.assertTrue(bool(nov2["has_lag_1"]))
        self.assertAlmostEqual(nov2["modal_t_minus_1"], 10.0)
        self.assertEqual(nov2["days_since_prev_report"], 1.0)
        self.assertFalse(bool(nov2["has_target_t_plus_1"]))
        self.assertTrue(pd.isna(nov2["target_y"]))

        # Nov 4 has NO exact t-1 (Nov 3 missing -> has_lag_1=False), HAS exact t-2 (Nov 2=12.0),
        # days_since_prev_report=2, and HAS exact t+1 (Nov 5=18.0)!
        nov4 = feat[feat["report_date"] == "2026-11-04"].iloc[0]
        self.assertFalse(bool(nov4["has_lag_1"]))
        self.assertTrue(pd.isna(nov4["modal_t_minus_1"]))
        self.assertTrue(bool(nov4["has_lag_2"]))
        self.assertAlmostEqual(nov4["modal_t_minus_2"], 12.0)
        self.assertEqual(nov4["days_since_prev_report"], 2.0)
        self.assertAlmostEqual(nov4["price_change_1obs"], 3.0)
        self.assertTrue(bool(nov4["has_target_t_plus_1"]))
        self.assertAlmostEqual(nov4["target_y"], 18.0)

    def test_no_future_leakage_when_t_plus_1_changes(self) -> None:
        base = pd.DataFrame(
            [
                _make_row("2026-11-10", modal_kg=10.0),
                _make_row("2026-11-11", modal_kg=12.0),
                _make_row("2026-11-12", modal_kg=14.0),
                _make_row("2026-11-13", modal_kg=20.0),
            ]
        )
        perturbed = base.copy()
        perturbed.loc[3, "modal_price_rs_per_kg"] = 999.0  # Massive shock on Nov 13 (t+1 for Nov 12)

        feat_base = build_feature_dataset(base)
        feat_pert = build_feature_dataset(perturbed)

        row_base = feat_base[feat_base["report_date"] == "2026-11-12"].iloc[0]
        row_pert = feat_pert[feat_pert["report_date"] == "2026-11-12"].iloc[0]

        feature_cols = [
            c
            for c in feat_base.columns
            if c not in {"target_y", "has_target_t_plus_1"}
        ]
        for col in feature_cols:
            v1, v2 = row_base[col], row_pert[col]
            if pd.isna(v1) and pd.isna(v2):
                continue
            self.assertEqual(v1, v2, msg=f"Feature {col} leaked future t+1 value!")

        self.assertAlmostEqual(row_base["target_y"], 20.0)
        self.assertAlmostEqual(row_pert["target_y"], 999.0)

    def test_series_isolation_seasonality_and_regime_ratios(self) -> None:
        df = pd.DataFrame(
            [
                _make_row("2026-06-30", market_id="KOLAR_APMC", variety="Tomato", modal_kg=10.0),
                _make_row("2026-07-01", market_id="KOLAR_APMC", variety="Tomato", modal_kg=20.0),
                # Different variety on same market/date must NOT bleed into Tomato series
                _make_row("2026-07-01", market_id="KOLAR_APMC", variety="Hybrid", modal_kg=50.0),
            ]
        )
        feat = build_feature_dataset(df)

        tomato_jul1 = feat[
            (feat["variety"] == "Tomato") & (feat["report_date"] == "2026-07-01")
        ].iloc[0]
        self.assertAlmostEqual(tomato_jul1["rolling_mean_3"], 15.0)
        self.assertAlmostEqual(tomato_jul1["rolling_mean_30"], 15.0)
        self.assertAlmostEqual(tomato_jul1["regime_ratio_30"], 20.0 / 15.0)
        self.assertEqual(tomato_jul1["target_month"], 7)
        self.assertAlmostEqual(
            tomato_jul1["target_month_sin"], math.sin(2.0 * math.pi * 7 / 12.0), places=6
        )
        self.assertEqual(derive_market_group("MULABAGILU_APMC"), "MULBAGAL")
        self.assertEqual(derive_market_group("KOLAR_APMC"), "KOLAR")

    def test_conflicting_duplicate_dates_are_flagged_and_not_averaged(self) -> None:
        df = pd.DataFrame(
            [
                _make_row("2026-07-31", modal_kg=9.0, source_row_id=1),
                _make_row("2026-08-01", modal_kg=10.0, source_row_id=2),
                _make_row("2026-08-01", modal_kg=11.3, source_row_id=3),
            ]
        )
        feat = build_feature_dataset(df)
        self.assertEqual(len(feat), 2)

        jul31 = feat[feat["report_date"] == "2026-07-31"].iloc[0]
        aug01 = feat[feat["report_date"] == "2026-08-01"].iloc[0]
        self.assertTrue(bool(aug01["has_duplicate_key_conflict"]))
        # Conflicting duplicate date is excluded from target_y instead of averaging blindly.
        self.assertFalse(bool(jul31["has_target_t_plus_1"]))
        self.assertTrue(pd.isna(jul31["target_y"]))


if __name__ == "__main__":
    unittest.main()
