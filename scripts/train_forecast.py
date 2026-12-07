"""CLI entrypoint to train Day 7 baselines and Day 8 D+1 forecast candidate."""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.ml.train import train_and_evaluate


def main() -> None:
    card = train_and_evaluate()
    print(f"Selected status: {card['selected_status']} ({card['selected_method']})")
    print(card["selection_reason"])
    for k, m in card["test_metrics"].items():
        if isinstance(m, dict):
            print(f"  {k}: MAE={m['mae_rs_per_kg']} Rs/kg, WAPE={m['wape_pct']}%, Bias={m['signed_bias_rs_per_kg']}")
        else:
            print(f"  {k}: {m}%")


if __name__ == "__main__":
    main()
