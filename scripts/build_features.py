"""Build the engineered ML feature dataset (Items 1-3 + weather lags).

Reads data/processed/market_prices_with_weather.parquet and writes:
- data/processed/market_price_features.parquet
- data/processed/market_price_features.csv
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.ml.features import build_feature_dataset

DEFAULT_INPUT_PATH = (
    PROJECT_ROOT / "data" / "processed" / "market_prices_with_weather.parquet"
)
DEFAULT_OUTPUT_PATH = (
    PROJECT_ROOT / "data" / "processed" / "market_price_features.parquet"
)


def run_build_features(
    *,
    input_path: Path = DEFAULT_INPUT_PATH,
    output_path: Path = DEFAULT_OUTPUT_PATH,
) -> pd.DataFrame:
    if not input_path.is_file():
        raise FileNotFoundError(f"Input dataset not found: {input_path}")

    source_df = pd.read_parquet(input_path)
    features_df = build_feature_dataset(source_df)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    features_df.to_parquet(output_path, index=False)

    csv_df = features_df.copy()
    csv_df["report_date"] = pd.to_datetime(csv_df["report_date"]).dt.strftime("%Y-%m-%d")
    csv_df["target_date"] = pd.to_datetime(csv_df["target_date"]).dt.strftime("%Y-%m-%d")
    csv_df.to_csv(output_path.with_suffix(".csv"), index=False)
    return features_df


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Engineer causal price-momentum, seasonality, regime, and market features."
    )
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT_PATH)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_PATH)
    args = parser.parse_args()

    df = run_build_features(input_path=args.input, output_path=args.output)
    total = len(df)
    labelled = int(df["has_target_t_plus_1"].sum())
    dropped_no_next_day = total - labelled
    print(f"Saved engineered features: {args.output} ({df.shape[0]:,} rows x {df.shape[1]} cols)")
    print(
        f"D+1 target coverage: {labelled:,} / {total:,} ({labelled / total * 100:.2f}%), "
        f"unlabelled (no real t+1 record): {dropped_no_next_day:,}"
    )
    for lag in (1, 2, 3, 7, 14):
        cov = int(df[f"has_lag_{lag}"].sum())
        print(f"  has_lag_{lag}: {cov:,} ({cov / total * 100:.2f}%)")


if __name__ == "__main__":
    main()
