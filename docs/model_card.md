# FasalMitra AI — Model Card (D+1 Tomato Modal Price)

- **Candidate Model:** `hgbr_mae_v1` (`scikit-learn HistGradientBoostingRegressor`, used per Day 8 fallback because `catboost`/`lightgbm` are not installed)
- **Selected Status:** **`baseline_only`** → Selected method: **`baseline_last_observation`**
- **Decision Reason:** Candidate hgbr_mae_v1 test MAE (2.3456 Rs/kg) did not beat baseline_last_observation (1.8447 Rs/kg); shipping baseline_last_observation per Day 8 gate.
- **Target:** Next calendar-day (`t+1`) `modal_price_rs_per_kg` (strictly same `market_id × variety × grade` series)

## Chronological 70 / 15 / 15 Split
- **Train:** `2002-03-14` → `2020-11-13` (`21,750` rows)
- **Validation:** `2020-11-14` → `2023-04-06` (`4,658` rows)
- **Untouched Test:** `2023-04-07` → `2026-11-25` (`4,666` rows)
- **Unlabelled rows skipped (no real t+1):** `6,436`

## Held-Out Test Comparison (Exact Same Test Rows)

| Method | MAE (₹/kg) | WAPE (%) | sMAPE (%) | Signed Bias (₹/kg) |
|---|---:|---:|---:|---:|
| Baseline A (`modal_t`) | 1.8447 | 11.6% | 11.4% | +0.0010 |
| Baseline B (`rolling_median_7`) | 2.7815 | 17.49% | 16.54% | -0.2320 |
| Candidate (`hgbr_mae_v1`) | 2.3456 | 14.75% | 12.67% | -1.0627 |

- **80% Quantile Interval (`q10–q90`) Empirical Coverage on Test:** `79.32%`

## Per-Market Test Results

| Market ID | Test Rows | ≥15 Gate | Last-Obs MAE | Median-7 MAE | Candidate MAE | Coverage (%) |
|---|---:|:---:|---:|---:|---:|---:|
| `KOLAR` | 775 | Yes | 1.3289 | 2.3881 | 1.9972 | 82.06% |
| `CHINTAMANI` | 653 | Yes | 1.8313 | 2.5147 | 2.2127 | 80.55% |
| `BANGARPET` | 409 | Yes | 2.8495 | 3.9384 | 3.7199 | 73.11% |
| `MULABAGILU` | 393 | Yes | 1.4706 | 2.6661 | 1.9071 | 82.7% |
| `SRINIVASAPUR` | 367 | Yes | 4.2943 | 4.3611 | 4.7310 | 66.49% |
| `GOWRIBIDANOOR` | 339 | Yes | 0.9735 | 2.9500 | 1.8613 | 86.14% |
| `KOLAR_APMC` | 282 | Yes | 0.9234 | 1.6711 | 0.9849 | 89.36% |
| `CHICKKABALLAPURA` | 279 | Yes | 1.8767 | 4.1099 | 3.4681 | 74.91% |
| `BANGARPET_APMC` | 244 | Yes | 1.8361 | 1.9857 | 1.8532 | 74.59% |
| `MULBAGAL_APMC` | 229 | Yes | 1.1352 | 1.7482 | 1.2350 | 83.41% |
| `SRINIVASAPUR_APMC` | 149 | Yes | 2.7802 | 3.3804 | 2.7302 | 66.44% |
| `CHINTAMANI_APMC` | 146 | Yes | 0.8025 | 1.4252 | 0.9286 | 89.73% |
| `BHAGEPALLI_APMC` | 128 | Yes | 2.7160 | 3.7001 | 2.8552 | 68.75% |
| `MULABAGILU_APMC` | 115 | Yes | 1.0537 | 1.5380 | 1.0896 | 83.48% |
| `GOWRIBIDANOOR_APMC` | 81 | Yes | 2.3827 | 3.1296 | 2.9289 | 72.84% |
| `CHICKKABALLAPURA_APMC` | 73 | Yes | 0.5893 | 1.2889 | 0.8179 | 93.15% |
| `MALUR` | 4 | No | 1.0000 | 3.5250 | 0.8181 | 100.0% |

## Known Limitations
- Only predicts next calendar day (t+1) when a real observation exists; irregular series return forecast_status='unavailable'.
- Wholesale APMC modal prices are not guaranteed farm-gate sale prices.
- Markets with fewer than 15 held-out test samples do not receive market-specific accuracy claims.
- Arrivals quantity is unavailable in the OGD price dataset; sudden supply shocks cause large single-day jumps.
