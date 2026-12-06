import React from "react";

export default function PriceHistoryChart({ observations, marketName, title }) {
  if (!observations || observations.length === 0) {
    return null;
  }

  // API returns newest-first; reverse for chronological left-to-right plot.
  const ordered = [...observations].reverse();
  const width = 640;
  const height = 220;
  const padL = 48;
  const padR = 16;
  const padT = 18;
  const padB = 34;

  const modals = ordered.map((o) => Number(o.modal_price_rs_per_kg));
  const mins = ordered.map((o) => Number(o.min_price_rs_per_kg));
  const maxs = ordered.map((o) => Number(o.max_price_rs_per_kg));

  const yMin = Math.max(0, Math.floor(Math.min(...mins) * 0.9));
  const yMax = Math.ceil(Math.max(...maxs) * 1.08) || 10;
  const plotW = width - padL - padR;
  const plotH = height - padT - padB;

  const xFor = (idx) =>
    ordered.length === 1
      ? padL + plotW / 2
      : padL + (idx / (ordered.length - 1)) * plotW;
  const yFor = (val) => padT + ((yMax - val) / Math.max(1e-6, yMax - yMin)) * plotH;

  const modalPath = ordered
    .map((o, i) => `${i === 0 ? "M" : "L"}${xFor(i).toFixed(1)},${yFor(modals[i]).toFixed(1)}`)
    .join(" ");

  const firstDate = ordered[0].report_date;
  const lastDate = ordered[ordered.length - 1].report_date;
  const midPrice = ((yMin + yMax) / 2).toFixed(1);

  return (
    <div className="card">
      <div className="row-between" style={{ marginBottom: "6px" }}>
        <h3 style={{ margin: 0 }}>
          {title}: {marketName}
        </h3>
        <span className="price-sub">
          {ordered.length} obs ({firstDate} → {lastDate}) • ₹/kg
        </span>
      </div>

      <div className="chart-box">
        <svg viewBox={`0 0 ${width} ${height}`} width="100%" role="img" aria-label={title}>
          <line x1={padL} y1={padT} x2={padL} y2={padT + plotH} stroke="#b9c7b5" />
          <line x1={padL} y1={padT + plotH} x2={padL + plotW} y2={padT + plotH} stroke="#b9c7b5" />

          {[yMax, Number(midPrice), yMin].map((tick, i) => {
            const y = yFor(tick);
            return (
              <g key={i}>
                <line x1={padL} y1={y} x2={padL + plotW} y2={y} stroke="#eef2ec" />
                <text x={padL - 6} y={y + 4} textAnchor="end" fontSize="11" fill="#556358">
                  ₹{tick}
                </text>
              </g>
            );
          })}

          {ordered.map((o, i) => (
            <line
              key={`band-${o.report_date}-${i}`}
              x1={xFor(i)}
              y1={yFor(maxs[i])}
              x2={xFor(i)}
              y2={yFor(mins[i])}
              stroke="#b7dfc5"
              strokeWidth="2"
            />
          ))}

          <path d={modalPath} fill="none" stroke="#1c6b3a" strokeWidth="2.5" />

          {ordered.map((o, i) => (
            <circle key={`pt-${o.report_date}-${i}`} cx={xFor(i)} cy={yFor(modals[i])} r="3" fill="#14502b">
              <title>
                {`${o.report_date}: Modal ₹${o.modal_price_rs_per_kg}/kg (₹${o.modal_price_rs_qtl}/qtl) [${o.variety}/${o.grade}]`}
              </title>
            </circle>
          ))}

          <text x={padL} y={height - 8} fontSize="11" fill="#556358">
            {firstDate}
          </text>
          <text x={padL + plotW} y={height - 8} textAnchor="end" fontSize="11" fill="#556358">
            {lastDate}
          </text>
        </svg>
      </div>
      <p className="field-help">
        Dark line = modal price (₹/kg); light vertical bars = min–max range on that report date.
      </p>
    </div>
  );
}
