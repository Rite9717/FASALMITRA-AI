import pandas as pd


KILOGRAMS_PER_QUINTAL = 100


def quintals_to_kg(quintals: float) -> float:
    return quintals * KILOGRAMS_PER_QUINTAL


def rupees_per_quintal_to_per_kg(rupees_per_quintal: float) -> float:
    return rupees_per_quintal / KILOGRAMS_PER_QUINTAL


def find_duplicate_market_dates(data: pd.DataFrame) -> pd.DataFrame:
    return data[
        data.duplicated(
            subset=["Arrival_Date", "Market"],
            keep=False,
        )
    ].sort_values(["Market", "Arrival_Date"])


def find_invalid_price_ranges(data: pd.DataFrame) -> pd.DataFrame:
    return data[
        (data["Min_Price"] > data["Modal_Price"])
        | (data["Modal_Price"] > data["Max_Price"])
        | (data["Min_Price"] > data["Max_Price"])
    ]
