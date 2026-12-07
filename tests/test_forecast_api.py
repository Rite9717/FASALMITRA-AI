"""Tests for Day 7-8 baselines, model artifacts, and POST /api/v1/forecast gates."""

from __future__ import annotations

import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from fastapi.testclient import TestClient

from backend.app.core.config import Settings, get_settings
from backend.app.main import create_app
from backend.app.repositories.market_repository import clear_repository_cache
from backend.app.schemas.forecast import ForecastRequest
from backend.app.services.forecast_service import (
    clear_forecast_model_cache,
    predict_next_day_price,
)


def _build_dense_and_sparse_csv(path: Path) -> None:
    rows = []
    # KOLAR_APMC: 25 consecutive daily rows up to 2026-11-24
    for i in range(25):
        d = (dt.date(2026, 10, 31) + dt.timedelta(days=i)).isoformat()
        price_qtl = 1200.0 + (i % 5) * 50.0
        rows.append(
            {
                "source_name": "data.gov.in / AGMARKNET",
                "source_fetched_at": "2026-12-01T09:00:00+05:30",
                "source_file": "test.xlsx",
                "source_row_id": i + 1,
                "report_date": d,
                "state": "Karnataka",
                "district": "Kolar",
                "commodity": "Tomato",
                "market_raw": "Kolar APMC",
                "market": "Kolar APMC",
                "market_id": "KOLAR_APMC",
                "variety": "Tomato",
                "grade": "Local",
                "price_unit": "Rs/Quintal",
                "min_price_rs_qtl": price_qtl - 200.0,
                "modal_price_rs_qtl": price_qtl,
                "max_price_rs_qtl": price_qtl + 200.0,
                "min_price_rs_per_kg": (price_qtl - 200.0) / 100.0,
                "modal_price_rs_per_kg": price_qtl / 100.0,
                "max_price_rs_per_kg": (price_qtl + 200.0) / 100.0,
                "arrivals_quantity": None,
                "arrivals_unit": None,
                "is_valid": True,
                "quality_flags": json.dumps([]),
            }
        )

    # MALUR_APMC: only 1 row (sparse)
    rows.append(
        {
            "source_name": "data.gov.in / AGMARKNET",
            "source_fetched_at": "2026-12-01T09:00:00+05:30",
            "source_file": "test.xlsx",
            "source_row_id": 100,
            "report_date": "2026-11-24",
            "state": "Karnataka",
            "district": "Kolar",
            "commodity": "Tomato",
            "market_raw": "Malur APMC",
            "market": "Malur APMC",
            "market_id": "MALUR_APMC",
            "variety": "Tomato",
            "grade": "Local",
            "price_unit": "Rs/Quintal",
            "min_price_rs_qtl": 1800.0,
            "modal_price_rs_qtl": 2000.0,
            "max_price_rs_qtl": 2200.0,
            "min_price_rs_per_kg": 18.0,
            "modal_price_rs_per_kg": 20.0,
            "max_price_rs_per_kg": 22.0,
            "arrivals_quantity": None,
            "arrivals_unit": None,
            "is_valid": True,
            "quality_flags": json.dumps([]),
        }
    )

    # CHINTAMANI_APMC: 25 rows ending in May 2026 (stale)
    for i in range(25):
        d = (dt.date(2026, 5, 1) + dt.timedelta(days=i)).isoformat()
        rows.append(
            {
                "source_name": "data.gov.in / AGMARKNET",
                "source_fetched_at": "2026-12-01T09:00:00+05:30",
                "source_file": "test.xlsx",
                "source_row_id": 200 + i,
                "report_date": d,
                "state": "Karnataka",
                "district": "Kolar",
                "commodity": "Tomato",
                "market_raw": "Chintamani APMC",
                "market": "Chintamani APMC",
                "market_id": "CHINTAMANI_APMC",
                "variety": "Tomato",
                "grade": "Local",
                "price_unit": "Rs/Quintal",
                "min_price_rs_qtl": 900.0,
                "modal_price_rs_qtl": 1100.0,
                "max_price_rs_qtl": 1300.0,
                "min_price_rs_per_kg": 9.0,
                "modal_price_rs_per_kg": 11.0,
                "max_price_rs_per_kg": 13.0,
                "arrivals_quantity": None,
                "arrivals_unit": None,
                "is_valid": True,
                "quality_flags": json.dumps([]),
            }
        )
    pd.DataFrame(rows).to_csv(path, index=False)


class _DummyPredictor:
    def __init__(self, value: float) -> None:
        self.value = value

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        return np.full(len(X), self.value, dtype=float)


class ForecastArtifactsAndAPITests(unittest.TestCase):
    def setUp(self) -> None:
        clear_repository_cache()
        clear_forecast_model_cache()
        self.temp_dir = tempfile.TemporaryDirectory()
        self.csv_path = Path(self.temp_dir.name) / "market_prices.csv"
        _build_dense_and_sparse_csv(self.csv_path)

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
        clear_forecast_model_cache()
        self.temp_dir.cleanup()

    def test_saved_day7_and_day8_artifacts_exist_and_match_gate(self) -> None:
        root = Path(__file__).resolve().parents[1]
        baseline_path = root / "models" / "baseline_metrics.json"
        card_path = root / "models" / "model_card.json"
        bundle_path = root / "models" / "forecast_model.joblib"
        self.assertTrue(baseline_path.is_file())
        self.assertTrue(card_path.is_file())
        self.assertTrue(bundle_path.is_file())

        card = json.loads(card_path.read_text(encoding="utf-8"))
        self.assertEqual(card["selected_status"], "baseline_only")
        self.assertEqual(card["selected_method"], "baseline_last_observation")
        self.assertGreater(card["counts"]["test_count"], 1000)

    def test_forecast_endpoint_respects_baseline_gate_and_data_gates(self) -> None:
        # 1. Dense recent series -> baseline_only with real p10/p50/p90
        resp = self.client.post(
            "/api/v1/forecast",
            json={"market_id": "KOLAR_APMC", "variety": "Tomato", "as_of_date": "2026-11-26"},
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["forecast_status"], "baseline_only")
        self.assertEqual(body["last_source_report_date"], "2026-11-24")
        self.assertEqual(body["forecast_for_date"], "2026-11-25")
        self.assertIsNotNone(body["prediction_p50"])
        self.assertLessEqual(body["prediction_p10"], body["prediction_p50"])
        self.assertGreaterEqual(body["prediction_p90"], body["prediction_p50"])

        # 2. Sparse market -> unavailable
        sparse_resp = self.client.post(
            "/api/v1/forecast",
            json={"market_id": "MALUR_APMC", "variety": "Tomato", "as_of_date": "2026-11-26"},
        )
        self.assertEqual(sparse_resp.status_code, 200)
        sbody = sparse_resp.json()
        self.assertEqual(sbody["forecast_status"], "unavailable")
        self.assertIsNone(sbody["prediction_p50"])

        # 3. Stale market -> unavailable
        stale_resp = self.client.post(
            "/api/v1/forecast",
            json={"market_id": "CHINTAMANI_APMC", "variety": "Tomato", "as_of_date": "2026-11-26"},
        )
        self.assertEqual(stale_resp.status_code, 200)
        self.assertEqual(stale_resp.json()["forecast_status"], "unavailable")

        # 4. Unknown market -> 404
        missing_resp = self.client.post(
            "/api/v1/forecast",
            json={"market_id": "NON_EXISTENT_APMC"},
        )
        self.assertEqual(missing_resp.status_code, 404)

    def test_forecast_marks_experimental_when_market_test_rows_lt_15(self) -> None:
        bundle_path = Path(self.temp_dir.name) / "mock_bundle.joblib"
        joblib.dump(
            {
                "model_version": "hgbr_mae_v1",
                "selected_status": "accepted",
                "selected_method": "hgbr_mae_v1",
                "feature_cols": ["modal_t", "market_id"],
                "categorical_cols": ["market_id"],
                "numeric_cols": ["modal_t"],
                "point_model": _DummyPredictor(14.5),
                "q10_model": _DummyPredictor(12.0),
                "q90_model": _DummyPredictor(16.5),
                "baseline_mae_rs_per_kg": 1.9,
                "model_mae_rs_per_kg": 1.4,
                "test_sample_count": 200,
                "per_market_test_counts": {"KOLAR_APMC": 10},  # < 15 gate!
            },
            bundle_path,
        )
        df = pd.read_csv(self.csv_path)
        df["report_date"] = pd.to_datetime(df["report_date"]).dt.date
        settings = Settings(app_env="test", freshness_stale_after_days=7)

        res = predict_next_day_price(
            ForecastRequest(
                market_id="KOLAR_APMC",
                variety="Tomato",
                as_of_date=dt.date(2026, 11, 26),
            ),
            df,
            settings,
            model_bundle_path=bundle_path,
        )
        self.assertEqual(res.forecast_status, "experimental")
        self.assertEqual(res.prediction_p50, 14.5)
        self.assertTrue(any("Limited market-specific" in w for w in res.warnings))


if __name__ == "__main__":
    unittest.main()
