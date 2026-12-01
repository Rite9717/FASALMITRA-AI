import unittest

import pandas as pd

from scripts.market_data_checks import (
    find_duplicate_market_dates,
    find_invalid_price_ranges,
    quintals_to_kg,
    rupees_per_quintal_to_per_kg,
)


class ConversionTests(unittest.TestCase):
    def test_quintals_to_kilograms(self) -> None:
        self.assertEqual(quintals_to_kg(1), 100)
        self.assertEqual(quintals_to_kg(2.5), 250)

    def test_rupees_per_quintal_to_per_kg(self) -> None:
        self.assertEqual(rupees_per_quintal_to_per_kg(350), 3.5)
        self.assertEqual(rupees_per_quintal_to_per_kg(0), 0)


class MarketDataCheckTests(unittest.TestCase):
    def test_finds_all_rows_sharing_a_market_and_date(self) -> None:
        data = pd.DataFrame(
            {
                "Arrival_Date": ["2025-01-01", "2025-01-01", "2025-01-02"],
                "Market": ["Kolar", "Kolar", "Kolar"],
                "Modal_Price": [100, 110, 105],
                "row_id": [1, 2, 3],
            }
        )

        duplicates = find_duplicate_market_dates(data)

        self.assertEqual(duplicates["row_id"].tolist(), [1, 2])

    def test_finds_price_ranges_outside_min_modal_max_order(self) -> None:
        data = pd.DataFrame(
            {
                "Min_Price": [10, 20, 10, 30],
                "Modal_Price": [20, 15, 20, 20],
                "Max_Price": [30, 30, 15, 25],
                "row_id": [1, 2, 3, 4],
            }
        )

        invalid_ranges = find_invalid_price_ranges(data)

        self.assertEqual(invalid_ranges["row_id"].tolist(), [2, 3, 4])


if __name__ == "__main__":
    unittest.main()
