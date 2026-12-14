import React from "react";
import { CalendarIcon } from "./Icons";

function freshnessBadgeClass(status) {
  if (status === "recent") return "badge badge-recent";
  if (status === "delayed") return "badge badge-delayed";
  return "badge badge-stale";
}

export default function MarketCard({
  market,
  selected,
  onSelect,
  t,
  farmerVariety,
  farmerGrade,
}) {
  const varietyMismatch =
    farmerVariety &&
    farmerVariety !== "All" &&
    !market.available_varieties.some(
      (v) => v.toLowerCase() === farmerVariety.toLowerCase()
    );

  const gradeMismatch =
    farmerGrade &&
    farmerGrade !== "All" &&
    market.latest_grade &&
    market.latest_grade.toLowerCase() !== farmerGrade.toLowerCase();

  return (
    <button
      type="button"
      className={`market-card ${selected ? "selected" : ""}`}
      onClick={() => onSelect(market.market_id)}
    >
      <div className="row-between">
        <strong>{market.display_name}</strong>
        <span className={freshnessBadgeClass(market.freshness?.status)}>
          {market.freshness?.status || "unknown"}
        </span>
      </div>

      <div className="price-hero">
        ₹{market.latest_modal_price_rs_per_kg} / kg
      </div>
      <div className="price-sub">
        {t.markets.modalPrice}: ₹{market.latest_modal_price_rs_qtl} / quintal ({market.price_unit})
      </div>
      <div className="price-sub" style={{ marginTop: "4px" }}>
        {t.markets.rangeLabel}: ₹{market.latest_min_price_rs_per_kg} – ₹
        {market.latest_max_price_rs_per_kg} / kg (₹{market.latest_min_price_rs_qtl} – ₹
        {market.latest_max_price_rs_qtl} / qtl)
      </div>

      <div className="price-sub" style={{ marginTop: "8px" }}>
        <div>
          <CalendarIcon size={13} />{" "}
          <strong>{t.markets.latestReportDate}:</strong>{" "}
          {market.freshness?.display_label || market.latest_report_date}
        </div>
        <div>
          <strong>{t.markets.sourceLabel}:</strong> {market.source?.source_name}
        </div>
        <div>
          <strong>Variety / Grade:</strong> {market.latest_variety || "Unknown"} /{" "}
          {market.latest_grade || "Unknown"} ({market.distinct_dates} dates)
        </div>
      </div>

      {market.multiple_varieties && (
        <div className="field-error" style={{ color: "#7a4b00", marginTop: "6px" }}>
          Multiple varieties reported ({market.available_varieties.join(", ")}).
        </div>
      )}
      {varietyMismatch && (
        <div className="field-error" style={{ marginTop: "4px" }}>
          Selected variety ({farmerVariety}) not matched on latest record.
        </div>
      )}
      {gradeMismatch && (
        <div className="field-error" style={{ color: "#7a4b00", marginTop: "4px" }}>
          Grade mismatch: latest quote is {market.latest_grade} (selected: {farmerGrade}).
        </div>
      )}
    </button>
  );
}
