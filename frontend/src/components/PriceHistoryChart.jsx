import React from "react";

export default function PriceHistoryChart({ observations, forecast, marketName, title }) {
  if (!observations || observations.length === 0) {
    return null;
  }

  // API returns newest-first; reverse for chronological left-to-right plot.
  const ordered = [...observations].reverse();
  const hasForecastPoint =
    forecast &&
    forecast.forecast_status !== "unavailable" &&
    forecast.prediction_p50 !== null &&
    forecast.prediction_p50 !== undefined;

  const width = 640;
  const height = 230;
  const padL = 48;
  const padR = 24;
  const padT = 18;
  const padB = 34;

  const modals = ordered.map((o) => Number(o.modal_price_rs_per_kg));
  const mins = ordered.map((o) => Number(o.min_price_rs_per_kg));
  const maxs = ordered.map((o) => Number(o.max_price_rs_per_kg));

  const allLows = [...mins];
  const allHighs = [...maxs];
  if (hasForecastPoint) {
    allLows.push(Number(forecast.prediction_p10 ?? forecast.prediction_p50));
    allHighs.push(Number(forecast.prediction_p90 ?? forecast.prediction_p50));
  }

  const yMin = Math.max(0, Math.floor(Math.min(...allLows) * 0.9));
  const yMax = Math.ceil(Math.max(...allHighs) * 1.08) || 10;
  const plotW = width - padL - padR;
  const plotH = height - padT - padB;

  const totalSlots = ordered.length + (hasForecastPoint ? 1 : 0);
  const xFor = (idx) =>
    totalSlots <= 1 ? padL + plotW / 2 : padL + (idx / (totalSlots - 1)) * plotW;
  const yFor = (val) => padT + ((yMax - val) / Math.max(1e-6, yMax - yMin)) * plotH;

  const modalPath = ordered
    .map((o, i) => `${i === 0 ? "M" : "L"}${xFor(i).toFixed(1)},${yFor(modals[i]).toFixed(1)}`)
    .join(" ");

  const firstDate = ordered[0].report_date;
  const lastDate = hasForecastPoint
    ? `${forecast.forecast_for_date} (est)`
    : ordered[ordered.length - 1].report_date;
  const midPrice = ((yMin + yMax) / 2).toFixed(1);

  const lastHistX = xFor(ordered.length - 1);
  const lastHistY = yFor(modals[ordered.length - 1]);
  const forecastX = hasForecastPoint ? xFor(ordered.length) : null;
  const forecastY = hasForecastPoint ? yFor(Number(forecast.prediction_p50)) : null;

  return (
    <div className="card">
      <div className="row-between" style={{ marginBottom: "6px" }}>
        <h3 style={{ margin: 0 }}>
          {title}: {marketName}
        </h3>
        <span className="price-sub">
          {ordered.length} actual obs{hasForecastPoint ? " + D+1 estimate" : ""} • ₹/kg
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
            <circle
              key={`pt-${o.report_date}-${i}`}
              cx={xFor(i)}
              cy={yFor(modals[i])}
              r="3"
              fill="#14502b"
            >
              <title>
                {`Actual ${o.report_date}: Modal ₹${o.modal_price_rs_per_kg}/kg (₹${o.modal_price_rs_qtl}/qtl)`}
              </title>
            </circle>
          ))}

          {hasForecastPoint && (
            <g>
              {forecast.prediction_p10 !== null && forecast.prediction_p90 !== null && (
                <line
                  x1={forecastX}
                  y1={yFor(Number(forecast.prediction_p90))}
                  x2={forecastX}
                  y2={yFor(Number(forecast.prediction_p10))}
                  stroke="#d9822b"
                  strokeWidth="4"
                  strokeLinecap="round"
                  opacity="0.55"
                />
              )}
              <line
                x1={lastHistX}
                y1={lastHistY}
                x2={forecastX}
                y2={forecastY}
                stroke="#d9822b"
                strokeWidth="2"
                strokeDasharray="4 4"
              />
              <polygon
                points={`${forecastX},${forecastY - 6} ${forecastX + 6},${forecastY} ${forecastX},${forecastY + 6} ${forecastX - 6},${forecastY}`}
                fill="#d9822b"
              >
                <title>
                  {`Predicted D+1 (${forecast.forecast_for_date}): ₹${forecast.prediction_p50}/kg [${forecast.forecast_status}]`}
                </title>
              </polygon>
            </g>
          )}

          <text x={padL} y={height - 8} fontSize="11" fill="#556358">
            {firstDate}
          </text>
          <text x={padL + plotW} y={height - 8} textAnchor="end" fontSize="11" fill="#556358">
            {lastDate}
          </text>
        </svg>
      </div>
      <p className="field-help">
        Solid green = actual historical wholesale observations (with min–max bars).
        {hasForecastPoint
          ? " Dashed orange diamond = indicative D+1 estimate (not guaranteed)."
          : ""}
      </p>
    </div>
  );
}
