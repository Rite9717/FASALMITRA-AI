"""CLI utility to sync latest Kolar Tomato prices from data.gov.in OGD APIs."""

from __future__ import annotations

import argparse
import json

from backend.app.core.config import get_settings
from backend.app.services.price_sync import sync_latest_market_prices


def main() -> None:
    parser = argparse.ArgumentParser(description="Sync latest Kolar Tomato prices from data.gov.in OGD.")
    parser.add_argument("--lookback-days", type=int, default=None, help="Re-check N days before latest stored date.")
    parser.add_argument("--max-days-back", type=int, default=None, help="Maximum calendar days back to backfill.")
    args = parser.parse_args()

    settings = get_settings()
    result = sync_latest_market_prices(
        settings,
        force=True,
        lookback_days=args.lookback_days,
        max_days_back=args.max_days_back,
    )
    print(json.dumps(result.to_dict(), indent=2))


if __name__ == "__main__":
    main()
