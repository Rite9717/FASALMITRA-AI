"""Tests for ripening model v2: chilling-injury bound, holding-window weather, train/serve parity."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

import train_ripening_model as trm  # noqa: E402

from backend.app.schemas.ripening import RipeningRiskRequest  # noqa: E402
from backend.app.services import ripening_model  # noqa: E402
from backend.app.services.weather_live import holding_window_weather  # noqa: E402


def _day(date: str, temp: float, rh: float, rain: float) -> dict[str, object]:
    return {
        "date": date,
        "temp_mean_c": temp,
        "temp_max_c": temp + 4,
        "temp_min_c": temp - 4,
        "humidity_pct": rh,
        "precip_mm": rain,
    }


def _label(stage: str, temp: float, wait: int) -> str:
    return trm._nhb_calibrator_label(
        maturity_stage=stage,
        wait_days=wait,
        storage_available=1,
        storage_temp_c=temp,
        handling_condition="normal",
        ambient_temp_c=23.5,
        ambient_humidity_pct=70.0,
        precip_mm=0.0,
    )


class ChillingInjuryLabelTests(unittest.TestCase):
    def test_cold_storage_below_nhb_minimum_is_not_low_risk(self) -> None:
        # Old labeler returned "low" for all of these.
        self.assertEqual(_label("mature_green", 6.0, 2), "high")
        self.assertEqual(_label("mature_green", 6.0, 1), "medium")
        self.assertEqual(_label("turning", 4.0, 3), "high")

    def test_in_range_storage_is_still_low_risk(self) -> None:
        self.assertEqual(_label("mature_green", 14.0, 2), "low")
        self.assertEqual(_label("turning", 11.0, 1), "low")

    def test_thresholds_match_rule_engine(self) -> None:
        from backend.app.services.perishability import NHB_TOMATO_GUIDANCE

        for stage, meta in NHB_TOMATO_GUIDANCE.items():
            self.assertEqual(trm.MIN_SAFE_TEMP_C[stage], float(meta["temp_min_c"]))
            self.assertEqual(trm.IDEAL_MAX_TEMP_C[stage], float(meta["temp_max_c"]))
            self.assertEqual(ripening_model.MIN_SAFE_TEMP_C[stage], float(meta["temp_min_c"]))


class HoldingWindowTests(unittest.TestCase):
    def test_window_aggregates_all_held_days(self) -> None:
        days = [_day("d0", 20, 60, 0), _day("d1", 26, 80, 9), _day("d2", 30, 70, 1), _day("d3", 40, 10, 0)]
        wx = holding_window_weather(days, 2)
        self.assertAlmostEqual(wx["ambient_temp_c"], (20 + 26 + 30) / 3)
        self.assertAlmostEqual(wx["ambient_humidity_pct"], (60 + 80 + 70) / 3)
        self.assertEqual(wx["precip_mm"], 9.0)  # wettest day, D+3 excluded

    def test_wait_zero_uses_today_and_wait_is_clamped(self) -> None:
        days = [_day("d0", 21, 50, 2), _day("d1", 25, 70, 0)]
        self.assertEqual(holding_window_weather(days, 0)["ambient_temp_c"], 21.0)
        self.assertAlmostEqual(holding_window_weather(days, 3)["ambient_temp_c"], 23.0)


class TrainingTableTests(unittest.TestCase):
    def test_table_uses_window_weather_and_covers_cold_region(self) -> None:
        dates = pd.date_range("2022-01-01", periods=40, freq="D")
        raw = pd.DataFrame(
            {
                "report_date": dates,
                # temperature rises 1 C per day so window averages are distinguishable from day-0
                "At_temp": np.arange(40, dtype=float) + 15.0,
                "At_humidity": 70.0,
                "At_rainfall": 0.0,
            }
        )
        table = trm.build_training_table(raw, seed=1)
        self.assertTrue((table["temp_below_min_deg"] > 0).any(), "cold-damage region must be sampled")
        self.assertIn("temp_below_min_deg", table.columns)
        held = table[table["wait_days"] >= 2]
        ambient = held[held["storage_available"] == 0]
        # Ambient temp over a >=2-day window is the mean of consecutive days, i.e. never an integer
        # day-0 value + 0.0 offset: confirm values include half-degree/third-degree averages.
        self.assertTrue(((ambient["ambient_temp_c"] % 1).round(2) != 0).any())


class InferenceTests(unittest.TestCase):
    def _run(self, **kwargs):  # type: ignore[no-untyped-def]
        days = [_day(f"2026-12-1{i}", 24.0, 70.0, 0.0) for i in range(4)]
        with patch.object(ripening_model, "fetch_kolar_weather_horizon", return_value=("open_meteo_live", days)):
            return ripening_model.predict_ripening_wait_risk(RipeningRiskRequest(**kwargs))

    def test_too_cold_storage_flags_chilling_and_is_not_ok_to_wait(self) -> None:
        res = self._run(
            maturity_stage="mature_green",
            wait_days=2,
            storage_available=True,
            storage_temp_c=5.0,
            storage_temp_verified=True,
        )
        self.assertNotEqual(res.verdict, "OK_TO_WAIT")
        self.assertTrue(any("chilling" in r.lower() for r in res.reasons))
        self.assertEqual(res.model_version, trm.MODEL_VERSION)

    def test_in_range_storage_still_ok_to_wait(self) -> None:
        res = self._run(
            maturity_stage="mature_green",
            wait_days=2,
            storage_available=True,
            storage_temp_c=14.0,
            storage_temp_verified=True,
        )
        self.assertEqual(res.verdict, "OK_TO_WAIT")
        self.assertFalse(any("chilling" in r.lower() for r in res.reasons))


if __name__ == "__main__":
    unittest.main()
