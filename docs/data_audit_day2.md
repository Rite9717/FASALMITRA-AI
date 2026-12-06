# Day 2 Data Audit Report (Fixed Canonical Dataset)

- **Dataset:** `data/processed/market_prices.parquet`
- **Total records:** `37,511`
- **Report-date range:** `2002-03-14` to `2026-11-26` (after correcting Excel US-locale `dd/mm/yyyy` date-swaps on `14,777` cells)
- **States / Districts / Commodities:** `Karnataka (37,511)` / `Kolar (37,511)` / `Tomato (37,511)`
- **Price unit:** `Rs/Quintal` (`100%` consistent; `Rs/kg = Rs/Quintal ÷ 100`)
- **Varieties:** `{'Tomato': 36567, 'Hybrid': 944}`
- **Grades:** `{'FAQ': 33058, 'Local': 2115, 'Medium': 2004, 'Small': 157, 'Large': 148, 'Ref grade-1': 27, 'Ref grade-2': 2}`
- **Arrivals quantity:** `0` non-null records (**unavailable** in this source; excluded from model features).

## Quality & Range Checks
- Missing dates: `0` | Missing prices: `0` | Zeros: `0` | Negatives: `0`
- Invalid range (`min > modal`, `modal > max`, `min > max`): `0` / `0` / `0`
- Full duplicates: `0`
- Conflicting unique-key duplicates (`report_date + market + variety + grade`): `2` rows (`KOLAR_APMC` on `2026-08-01`; flagged, not averaged)
- Market-date multi-row entries (multiple varieties/grades on same day): `1690` rows
- Statistical high-price outliers (`modal > 2500.00 Rs/qtl` IQR fence): `2,141` rows (flagged for review, **not deleted**)

## Per-Market Coverage & Reporting-Gap Table

| Market ID | Display Name | Records | Distinct Dates | First Date | Last Date | Adj-Day Share (%) | Median Gap (d) | Max Gap (d) |
|---|---|---:|---:|---|---|---:|---:|---:|
| `BANGARPET_APMC` | Bangarpet APMC | 310 | 310 | 2025-11-01 | 2026-11-26 | 78.96% | 1.0 | 5 |
| `SRINIVASAPUR_APMC` | Srinivasapur APMC | 180 | 180 | 2025-11-03 | 2026-11-26 | 83.24% | 1.0 | 79 |
| `KOLAR_APMC` | Kolar APMC | 310 | 309 | 2025-11-01 | 2026-11-24 | 92.53% | 1.0 | 16 |
| `MULBAGAL_APMC` | Mulbagal APMC | 232 | 232 | 2026-04-01 | 2026-11-23 | 99.13% | 1.0 | 4 |
| `MALUR_APMC` | Malur APMC | 1 | 1 | 2026-09-11 | 2026-09-11 | 0.00% | — | — |
| `CHINTAMANI_APMC` | Chintamani APMC | 171 | 171 | 2025-11-01 | 2026-05-27 | 85.88% | 1.0 | 4 |
| `BHAGEPALLI_APMC` | Bhagepalli APMC | 147 | 147 | 2025-11-06 | 2026-05-27 | 87.67% | 1.0 | 17 |
| `MULABAGILU_APMC` | Mulabagilu APMC | 132 | 132 | 2025-11-13 | 2026-05-27 | 87.79% | 1.0 | 20 |
| `GOWRIBIDANOOR_APMC` | Gowribidanoor APMC | 123 | 123 | 2025-11-05 | 2026-05-27 | 66.39% | 1.0 | 16 |
| `CHICKKABALLAPURA_APMC` | Chickkaballapura APMC | 95 | 95 | 2025-11-01 | 2026-05-27 | 78.72% | 1.0 | 30 |
| `SRINIVASAPUR` | Srinivasapur | 4,884 | 4,859 | 2002-04-29 | 2025-11-04 | 89.48% | 1.0 | 298 |
| `BANGARPET` | Bangarpet | 3,310 | 3,308 | 2002-04-10 | 2025-11-04 | 75.75% | 1.0 | 2983 |
| `KOLAR` | Kolar | 7,434 | 6,694 | 2002-03-14 | 2025-11-03 | 94.14% | 1.0 | 371 |
| `CHICKKABALLAPURA` | Chickkaballapura | 5,069 | 5,051 | 2002-04-03 | 2025-11-03 | 67.96% | 1.0 | 66 |
| `CHINTAMANI` | Chintamani | 6,329 | 6,302 | 2002-04-03 | 2025-11-02 | 90.91% | 1.0 | 253 |
| `GOWRIBIDANOOR` | Gowribidanoor | 1,351 | 1,351 | 2003-11-06 | 2025-10-31 | 53.33% | 1.0 | 2797 |
| `MULABAGILU` | Mulabagilu | 5,373 | 5,356 | 2007-07-17 | 2025-10-21 | 93.63% | 1.0 | 72 |
| `MALUR` | Malur | 2,060 | 2,045 | 2002-04-12 | 2025-05-16 | 49.85% | 2.0 | 305 |

## Reporting Gap Plot
![Day 2 Reporting Gaps](demo_assets/day2_reporting_gaps.png)

## e-NAM Cross-Check Status
- Checked `https://enam.gov.in/dashboard/live_price` and `https://enam.gov.in/dashboard/trade-data` (6 Dec 2026): dashboard pages load (`HTTP 200`), while underlying `ajax_ctrl` / `Ajax_ctrl` POST endpoints return `500` or HTML rather than JSON programmatically.
- Per Section 3.3 and Section 13, e-NAM is kept for manual browser cross-checking only and is **not** scraped as a core MVP dependency.
