"""Unit tests for lagged weather ingestion (At, At-1, At-2, At-3)."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from scripts.ingest_weather_lags import attach_weather_lags, load_daily_weather_from_raw


class WeatherLagTests(unittest.TestCase):
    def test_attaches_at_and_three_prior_days_per_record(self) -> None:
        prices = pd.DataFrame(
            [
                {
                    "report_date": "2026-11-24",
                    "market_raw": "Kolar APMC",
                    "market": "Kolar APMC",
                    "modal_price_rs_qtl": 1460.0,
                },
                {
                    "report_date": "2026-11-25",
                    "market_raw": "Kolar APMC",
                    "market": "Kolar APMC",
                    "modal_price_rs_qtl": 1500.0,
                },
            ]
        )
        coords = pd.DataFrame(
            [{"market": "Kolar APMC", "latitude": 13.13768, "longitude": 78.12999}]
        )
        weather = pd.DataFrame(
            [
                {
                    "weather_date": "2026-11-21",
                    "latitude": 13.13768,
                    "longitude": 78.12999,
                    "temp": 21.0,
                    "dew_point": 14.0,
                    "humidity": 65.0,
                    "rainfall": 0.0,
                    "solar_radiation": 20.0,
                    "wind_speed": 6.0,
                    "weather_source": "Open-Meteo Archive API",
                    "weather_fetched_at": "2026-12-02T23:40:00+05:30",
                },
                {
                    "weather_date": "2026-11-22",
                    "latitude": 13.13768,
                    "longitude": 78.12999,
                    "temp": 22.0,
                    "dew_point": 15.0,
                    "humidity": 68.0,
                    "rainfall": 1.2,
                    "solar_radiation": 19.0,
                    "wind_speed": 7.0,
                    "weather_source": "Open-Meteo Archive API",
                    "weather_fetched_at": "2026-12-02T23:40:00+05:30",
                },
                {
                    "weather_date": "2026-11-23",
                    "latitude": 13.13768,
                    "longitude": 78.12999,
                    "temp": 23.0,
                    "dew_point": 16.0,
                    "humidity": 70.0,
                    "rainfall": 0.0,
                    "solar_radiation": 18.0,
                    "wind_speed": 8.0,
                    "weather_source": "Open-Meteo Archive API",
                    "weather_fetched_at": "2026-12-02T23:40:00+05:30",
                },
                {
                    "weather_date": "2026-11-24",
                    "latitude": 13.13768,
                    "longitude": 78.12999,
                    "temp": 24.0,
                    "dew_point": 17.0,
                    "humidity": 75.0,
                    "rainfall": 5.0,
                    "solar_radiation": 15.0,
                    "wind_speed": 9.0,
                    "weather_source": "Open-Meteo Archive API",
                    "weather_fetched_at": "2026-12-02T23:40:00+05:30",
                },
                {
                    "weather_date": "2026-11-25",
                    "latitude": 13.13768,
                    "longitude": 78.12999,
                    "temp": 25.0,
                    "dew_point": 18.0,
                    "humidity": 80.0,
                    "rainfall": 2.0,
                    "solar_radiation": 14.0,
                    "wind_speed": 10.0,
                    "weather_source": "Open-Meteo Archive API",
                    "weather_fetched_at": "2026-12-02T23:40:00+05:30",
                },
            ]
        )

        merged = attach_weather_lags(prices, coords, weather)
        self.assertEqual(len(merged), 2)

        row0 = merged.iloc[0]
        self.assertAlmostEqual(row0["At_temp"], 24.0)
        self.assertAlmostEqual(row0["At-1_temp"], 23.0)
        self.assertAlmostEqual(row0["At-2_temp"], 22.0)
        self.assertAlmostEqual(row0["At-3_temp"], 21.0)
        self.assertAlmostEqual(row0["At-2_rainfall"], 1.2)

        row1 = merged.iloc[1]
        self.assertAlmostEqual(row1["At_humidity"], 80.0)
        self.assertAlmostEqual(row1["At-1_humidity"], 75.0)
        self.assertAlmostEqual(row1["At-2_humidity"], 70.0)
        self.assertAlmostEqual(row1["At-3_humidity"], 68.0)

    def test_loads_raw_weather_json_with_filename_coord_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            raw_dir = Path(tmp)
            sample = {
                "latitude": 13.181019,
                "longitude": 78.43209,
                "daily": {
                    "time": ["2026-11-23", "2026-11-24"],
                    "temperature_2m_mean": [22.5, 22.2],
                    "dew_point_2m_mean": [15.6, 20.1],
                    "relative_humidity_2m_mean": [69, 89],
                    "precipitation_sum": [0.0, 15.1],
                    "shortwave_radiation_sum": [18.2, 14.05],
                    "wind_speed_10m_mean": [9.7, 10.7],
                },
            }
            (raw_dir / "Mulabagilu.json").write_text(json.dumps(sample), encoding="utf-8")
            coords = pd.DataFrame(
                [{"market": "Mulabagilu", "latitude": 13.16352, "longitude": 78.39346}]
            )

            df = load_daily_weather_from_raw(raw_dir, coords_df=coords)
            self.assertEqual(len(df), 2)
            self.assertAlmostEqual(df.loc[1, "latitude"], 13.16352)
            self.assertAlmostEqual(df.loc[1, "temp"], 22.2)
            self.assertAlmostEqual(df.loc[1, "dew_point"], 20.1)


if __name__ == "__main__":
    unittest.main()
