"""Generate a 3-panel mentor-ready visual proving weather vs. price findings.

Panel A: Heatmap comparing Raw vs. Within-(Market x Year x Month) correlations.
Panel B: Monthly seasonality (Feb-Mar dry low vs. Jun-Jul monsoon spike).
Panel C: Mean 1-day price change across At_temp bins (flat around 0 Rs/kg).
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
INPUT_PATH = PROJECT_ROOT / "data" / "processed" / "market_price_features.parquet"
OUTPUT_PNG = PROJECT_ROOT / "docs" / "demo_assets" / "weather_vs_price_insight.png"


def main() -> None:
    df = pd.read_parquet(INPUT_PATH)
    df["report_date"] = pd.to_datetime(df["report_date"])
    df["year"] = df["report_date"].dt.year
    df["month"] = df["report_date"].dt.month
    df["modal_kg"] = df["modal_price_rs_per_kg"]

    # Panel A: Raw correlation vs Within-(Market x Year x Month) demeaned correlation
    features = [
        ("modal_t_minus_1", "Yesterday Price (t-1)"),
        ("At_temp", "Temp (Arrival Day)"),
        ("At-1_temp", "Temp (1 Day Before)"),
        ("At-2_temp", "Temp (2 Days Before)"),
        ("At-3_temp", "Temp (3 Days Before)"),
        ("At_dew_point", "Dew Point (Arrival)"),
        ("At_humidity", "Humidity (Arrival)"),
        ("At_rainfall", "Rainfall (Arrival)"),
        ("At_solar_radiation", "Solar Radiation"),
    ]

    grp = df.groupby(["market_id", "year", "month"])
    price_resid = df["modal_kg"] - grp["modal_kg"].transform("mean")

    labels: list[str] = []
    corr_matrix = np.zeros((len(features), 2), dtype=float)
    for idx, (col, label) in enumerate(features):
        labels.append(label)
        corr_matrix[idx, 0] = df["modal_kg"].corr(df[col])
        col_resid = df[col] - grp[col].transform("mean")
        corr_matrix[idx, 1] = price_resid.corr(col_resid)

    # Panel B: Monthly mean price & rainfall
    monthly = (
        df.groupby("month")
        .agg(mean_price=("modal_kg", "mean"), mean_rain=("At_rainfall", "mean"))
        .reset_index()
    )
    month_names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

    # Panel C: Temperature bins vs next-day price change (for labelled D+1 pairs)
    labelled = df[df["has_target_t_plus_1"]].copy()
    labelled["next_day_change"] = labelled["target_y"] - labelled["modal_t"]
    bins = [15, 20, 22, 24, 26, 28, 34]
    bin_labels = ["15–20°C", "20–22°C", "22–24°C", "24–26°C", "26–28°C", "28–34°C"]
    labelled["temp_bin"] = pd.cut(labelled["At-1_temp"], bins=bins, labels=bin_labels)
    temp_summary = (
        labelled.groupby("temp_bin", observed=False)["next_day_change"]
        .agg(mean="mean", std="std", count="count")
        .reset_index()
    )
    temp_summary["se"] = temp_summary["std"] / np.sqrt(temp_summary["count"])

    # Build 3-panel figure
    fig = plt.figure(figsize=(16, 5.8), dpi=160)
    gs = fig.add_gridspec(1, 3, width_ratios=[1.15, 1.15, 1.0], wspace=0.34)

    # --- Panel A: Correlation Heatmap ---
    ax0 = fig.add_subplot(gs[0, 0])
    im = ax0.imshow(corr_matrix, cmap="coolwarm", vmin=-0.5, vmax=1.0, aspect="auto")
    ax0.set_xticks([0, 1])
    ax0.set_xticklabels(["Raw Corr\nwith Price", "Same-Month Corr\n(Season Removed)"], fontsize=9.5, fontweight="bold")
    ax0.set_yticks(range(len(labels)))
    ax0.set_yticklabels(labels, fontsize=9)
    ax0.set_title("A. Weather Illusion vs. Real Signal", fontsize=11, fontweight="bold", pad=10)

    for i in range(corr_matrix.shape[0]):
        for j in range(corr_matrix.shape[1]):
            val = corr_matrix[i, j]
            txt_color = "white" if abs(val) > 0.45 else "black"
            ax0.text(j, i, f"{val:+.3f}", ha="center", va="center", color=txt_color, fontsize=9, fontweight="bold")

    cbar = fig.colorbar(im, ax=ax0, fraction=0.046, pad=0.04)
    cbar.ax.tick_params(labelsize=8)

    # --- Panel B: Monthly Price vs Monsoon Rainfall ---
    ax1 = fig.add_subplot(gs[0, 1])
    x = np.arange(12)
    bar_colors = [
        "#c0392b" if m in (6, 7) else ("#2e86c1" if m in (2, 3) else "#5d8a66")
        for m in monthly["month"]
    ]
    ax1.bar(x, monthly["mean_price"], color=bar_colors, alpha=0.88, label="Mean Modal Price (₹/kg)")
    ax1.set_xticks(x)
    ax1.set_xticklabels(month_names, fontsize=8.5)
    ax1.set_ylabel("Mean Tomato Price (₹/kg)", fontsize=9.5, fontweight="bold", color="#18231a")
    ax1.set_ylim(0, 19.5)
    ax1.set_title("B. Monsoon Season Drives Prices (Not Daily Temp)", fontsize=11, fontweight="bold", pad=10)

    for idx_m, val in enumerate(monthly["mean_price"]):
        if idx_m in (1, 2, 5, 6):  # Feb, Mar, Jun, Jul
            ax1.text(idx_m, val + 0.4, f"₹{val:.1f}", ha="center", va="bottom", fontsize=8, fontweight="bold")

    ax1_r = ax1.twinx()
    ax1_r.plot(x, monthly["mean_rain"], color="#1b4f72", marker="o", linewidth=2, label="Mean Rainfall (mm/day)")
    ax1_r.set_ylabel("Mean Daily Rainfall (mm)", fontsize=9.5, fontweight="bold", color="#1b4f72")
    ax1_r.set_ylim(0, 5.5)

    # --- Panel C: Temp Before Market Day vs Next-Day Price Change ---
    ax2 = fig.add_subplot(gs[0, 2])
    cx = np.arange(len(temp_summary))
    ax2.axhline(0.0, color="#555555", linestyle="--", linewidth=1.2)
    ax2.bar(cx, temp_summary["mean"], yerr=1.96 * temp_summary["se"], capsize=4, color="#d9822b", alpha=0.85)
    ax2.set_xticks(cx)
    ax2.set_xticklabels(temp_summary["temp_bin"], rotation=25, ha="right", fontsize=8.5)
    ax2.set_ylabel("Avg Next-Day Price Change (₹/kg)", fontsize=9.5, fontweight="bold")
    ax2.set_ylim(-1.0, 1.0)
    ax2.set_title("C. Temp (t-1) vs. Next-Day Price Jump", fontsize=11, fontweight="bold", pad=10)
    for i, val in enumerate(temp_summary["mean"]):
        offset = 0.12 if val >= 0 else -0.16
        ax2.text(i, val + offset, f"{val:+.2f}", ha="center", va="center", fontsize=8, fontweight="bold")

    fig.suptitle(
        "Kolar Tomato Data (37,510 rows, 2002–2026): Why Daily Temp Doesn't Predict Price (Seasonality Does)",
        fontsize=12.5,
        fontweight="bold",
        y=1.01,
    )

    OUTPUT_PNG.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUTPUT_PNG, bbox_inches="tight")
    plt.close(fig)
    print(f"Saved visual to {OUTPUT_PNG}")


if __name__ == "__main__":
    main()
