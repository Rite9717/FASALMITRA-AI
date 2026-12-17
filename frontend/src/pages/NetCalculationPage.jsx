import React, { useEffect, useRef, useState } from "react";
import WarningBanner from "../components/WarningBanner";
import { CANDIDATE_MARKETS, MARKET_DISPLAY_MAP } from "../data/sampleFarmerCase";
import { postOptimise } from "../services/api";

function buildInitialMarketCosts(farmerCase) {
  const quoteMap = new Map(
    (farmerCase?.transport_quotes || []).map((q) => [q.market_id, q])
  );
  const marketList = [...CANDIDATE_MARKETS];
  const knownIds = new Set(marketList.map((m) => m.market_id));
  for (const q of farmerCase?.transport_quotes || []) {
    if (q?.market_id && !knownIds.has(q.market_id)) {
      knownIds.add(q.market_id);
      marketList.push({
        market_id: q.market_id,
        display_name: q.display_name || MARKET_DISPLAY_MAP[q.market_id] || q.market_id,
      });
    }
  }
  if (farmerCase?.target_market_id && !knownIds.has(farmerCase.target_market_id)) {
    marketList.push({
      market_id: farmerCase.target_market_id,
      display_name:
        MARKET_DISPLAY_MAP[farmerCase.target_market_id] || farmerCase.target_market_id,
    });
  }

  const hasNum = (val) => val !== "" && val !== null && val !== undefined && !Number.isNaN(Number(val));
  const loadingVal = hasNum(farmerCase?.loading_unloading_rs)
    ? String(farmerCase.loading_unloading_rs)
    : Boolean(farmerCase?.handling_fees_known) && hasNum(farmerCase?.handling_fees_rs)
      ? String(farmerCase.handling_fees_rs)
      : "";
  const marketFeeVal = hasNum(farmerCase?.market_fee_rs) ? String(farmerCase.market_fee_rs) : "";
  const commissionVal = hasNum(farmerCase?.commission_pct) ? String(farmerCase.commission_pct) : "";
  const otherCostsVal = hasNum(farmerCase?.other_known_costs_rs)
    ? String(farmerCase.other_known_costs_rs)
    : "";
  const anyFeeKnown = Boolean(loadingVal || marketFeeVal || commissionVal || otherCostsVal);

  return marketList.map((m) => {
    const q = quoteMap.get(m.market_id);
    const hasQuote = q && q.amount_rs !== "" && q.amount_rs !== null && q.amount_rs !== undefined;
    return {
      market_id: m.market_id,
      display_name: m.display_name,
      transport_source: hasQuote ? q.source || "farmer_quote" : "unknown",
      transport_cost_rs: hasQuote ? String(q.amount_rs) : "",
      loading_unloading_rs: loadingVal,
      market_fee_rs: marketFeeVal,
      commission_pct: commissionVal,
      other_known_costs_rs: otherCostsVal,
      fees_unknown: !anyFeeKnown,
    };
  });
}

function buildUpdatedCaseWithCosts(farmerCase, costsList) {
  if (!farmerCase) return farmerCase;
  const targetRow =
    costsList.find((mc) => mc.market_id === farmerCase.target_market_id && !mc.fees_unknown) ||
    costsList.find((mc) => !mc.fees_unknown) ||
    costsList[0];

  const hasVal = (v) => v !== "" && v !== null && v !== undefined && !Number.isNaN(Number(v));
  const loadingVal = targetRow && !targetRow.fees_unknown && hasVal(targetRow.loading_unloading_rs)
    ? String(targetRow.loading_unloading_rs)
    : "";
  const marketFeeVal = targetRow && !targetRow.fees_unknown && hasVal(targetRow.market_fee_rs)
    ? String(targetRow.market_fee_rs)
    : "";
  const commissionVal = targetRow && !targetRow.fees_unknown && hasVal(targetRow.commission_pct)
    ? String(targetRow.commission_pct)
    : "";
  const otherVal = targetRow && !targetRow.fees_unknown && hasVal(targetRow.other_known_costs_rs)
    ? String(targetRow.other_known_costs_rs)
    : "";

  const unknownCosts = [];
  if (!commissionVal) unknownCosts.push("commission");
  if (!marketFeeVal) unknownCosts.push("market_fee");
  if (!loadingVal) unknownCosts.push("handling");

  return {
    ...farmerCase,
    transport_quotes: costsList.map((mc) => ({
      market_id: mc.market_id,
      display_name: mc.display_name,
      amount_rs:
        mc.transport_source !== "unknown" &&
        mc.transport_source !== "no_vehicle" &&
        mc.transport_cost_rs !== ""
          ? String(mc.transport_cost_rs)
          : "",
      source: mc.transport_source || "unknown",
    })),
    handling_fees_known: Boolean(loadingVal),
    handling_fees_rs: loadingVal,
    loading_unloading_rs: loadingVal,
    market_fee_rs: marketFeeVal,
    commission_pct: commissionVal,
    other_known_costs_rs: otherVal,
    unknown_costs: unknownCosts,
  };
}

export default function NetCalculationPage({
  farmerCase,
  savedMarketCosts = null,
  onBackToMarkets,
  onProceedNext,
  onSaveCosts,
  onClearForm,
  onGoVoice,
  onGoIntake,
}) {
  const hasRealLot = Boolean(farmerCase && Number(farmerCase.quantity_kg) > 0);
  const [marketCosts, setMarketCosts] = useState(() =>
    Array.isArray(savedMarketCosts) && savedMarketCosts.length > 0
      ? savedMarketCosts
      : buildInitialMarketCosts(farmerCase)
  );
  const [resultState, setResultState] = useState({ loading: hasRealLot, error: null, data: null });
  const marketCostsRef = useRef(marketCosts);
  const farmerCaseRef = useRef(farmerCase);
  const dirtyRef = useRef(false);
  const lastOptimisedSigRef = useRef("");
  marketCostsRef.current = marketCosts;
  farmerCaseRef.current = farmerCase;

  const buildOptimiseSig = (fc, costsList) =>
    JSON.stringify({
      request_id: fc?.request_id || "",
      quantity_kg: fc?.quantity_kg || null,
      variety: fc?.variety || "",
      grade: fc?.grade || "",
      harvest_date: fc?.harvest_date || "",
      sell_by_date: fc?.sell_by_date || "",
      cash_urgency: fc?.cash_urgency || "",
      storage_available: Boolean(fc?.storage_available),
      costs: costsList,
    });

  const runOptimisation = async (costsList = marketCosts) => {
    if (!hasRealLot) {
      setResultState({ loading: false, error: null, data: null });
      return;
    }
    setResultState({ loading: true, error: null, data: null });
    try {
      const payload = {
        request_id: farmerCase?.request_id || "optimise_session",
        district: farmerCase?.district || "Kolar",
        commodity: farmerCase?.commodity || "Tomato",
        variety: farmerCase?.variety && farmerCase.variety !== "All" ? farmerCase.variety : "Tomato",
        grade: farmerCase?.grade && farmerCase.grade !== "All" ? farmerCase.grade : "Local",
        quantity_kg: Number(farmerCase.quantity_kg),
        harvest_date: farmerCase?.harvest_date || undefined,
        sell_by_date:
          farmerCase?.sell_by_date &&
          (!farmerCase?.harvest_date || farmerCase.sell_by_date >= farmerCase.harvest_date)
            ? farmerCase.sell_by_date
            : undefined,
        cash_urgency: farmerCase?.cash_urgency || "tomorrow",
        storage_available: Boolean(farmerCase?.storage_available),
        storage_temp_verified: Boolean(farmerCase?.storage_temp_verified),
        options: costsList.map((mc) => ({
          option_id: `${mc.market_id}_sell_now`,
          market_id: mc.market_id,
          action: "sell_now",
          target_sale_date: farmerCase?.harvest_date || undefined,
          costs: {
            transport_source: mc.transport_source,
            transport_cost_rs:
              mc.transport_source !== "unknown" &&
              mc.transport_source !== "no_vehicle" &&
              mc.transport_cost_rs !== ""
                ? Number(mc.transport_cost_rs)
                : null,
            loading_unloading_rs:
              !mc.fees_unknown && mc.loading_unloading_rs !== ""
                ? Number(mc.loading_unloading_rs)
                : null,
            market_fee_rs:
              !mc.fees_unknown && mc.market_fee_rs !== ""
                ? Number(mc.market_fee_rs)
                : null,
            commission_rate:
              !mc.fees_unknown && mc.commission_pct !== ""
                ? Number(mc.commission_pct) / 100.0
                : null,
            other_known_costs_rs:
              !mc.fees_unknown && mc.other_known_costs_rs !== ""
                ? Number(mc.other_known_costs_rs)
                : null,
          },
        })),
      };
      const res = await postOptimise(payload);
      lastOptimisedSigRef.current = buildOptimiseSig(farmerCase, costsList);
      setResultState({ loading: false, error: null, data: res });
    } catch (err) {
      setResultState({
        loading: false,
        error: err.message || "Failed to calculate net realisation",
        data: null,
      });
    }
  };

  useEffect(() => {
    const nextCosts =
      Array.isArray(savedMarketCosts) && savedMarketCosts.length > 0
        ? savedMarketCosts
        : buildInitialMarketCosts(farmerCase);
    const nextSig = buildOptimiseSig(farmerCase, nextCosts);
    setMarketCosts(nextCosts);
    if (nextSig !== lastOptimisedSigRef.current) {
      runOptimisation(nextCosts);
    }
  }, [farmerCase, savedMarketCosts]);

  useEffect(() => {
    return () => {
      if (dirtyRef.current && farmerCaseRef.current && Number(farmerCaseRef.current.quantity_kg) > 0) {
        onSaveCosts?.(
          buildUpdatedCaseWithCosts(farmerCaseRef.current, marketCostsRef.current),
          marketCostsRef.current
        );
      }
    };
  }, []);

  const updateCostRow = (marketId, patch) => {
    dirtyRef.current = true;
    setMarketCosts((prev) => {
      const updated = prev.map((row) =>
        row.market_id === marketId ? { ...row, ...patch } : row
      );
      return updated;
    });
  };

  if (!hasRealLot) {
    return (
      <div className="card">
        <h2>Net-Realisation Calculator</h2>
        <WarningBanner
          variant="warn"
          title="No harvest lot entered yet"
          messages={[
            "Talk to the Voice Agent or complete Step 1 (Crop & Costs) so we calculate with your real quantity and transport quote instead of demo numbers.",
          ]}
        />
        <div className="grid-2" style={{ marginTop: "12px" }}>
          <button type="button" className="btn btn-primary" onClick={onGoVoice}>
            Talk to Voice Agent
          </button>
          <button type="button" className="btn btn-secondary" onClick={onGoIntake}>
            Fill Step 1 Form
          </button>
        </div>
      </div>
    );
  }

  const verifiedTransportQuotes = marketCosts.filter(
    (mc) =>
      mc.transport_source !== "unknown" &&
      mc.transport_source !== "no_vehicle" &&
      mc.transport_cost_rs !== ""
  );

  return (
    <div>
      <div className="card">
        <div className="row-between">
          <div>
            <h2 style={{ margin: 0 }}>Net-Realisation Calculator</h2>
            <p className="field-help">
              Quantity: <strong>{Number(farmerCase.quantity_kg).toLocaleString()} kg</strong>
              {verifiedTransportQuotes.length > 0 && (
                <>
                  {" "}
                  • Quoted Transport:{" "}
                  <strong>
                    {verifiedTransportQuotes
                      .map((q) => `${q.display_name}: ₹${Number(q.transport_cost_rs).toLocaleString()}`)
                      .join(", ")}
                  </strong>
                </>
              )}
              {" "}• Unquoted mandis stay marked <em>not verified</em> (never silently set to ₹0).
            </p>
          </div>
          <div style={{ display: "flex", gap: "8px", flexWrap: "wrap", alignItems: "center" }}>
            {(() => {
              const firstQuote = marketCosts.find(
                (q) =>
                  q.transport_source !== "unknown" &&
                  q.transport_source !== "no_vehicle" &&
                  q.transport_cost_rs !== ""
              );
              const hasMissingMandi = marketCosts.some(
                (q) => q.transport_source === "unknown" || q.transport_cost_rs === ""
              );
              if (!firstQuote || !hasMissingMandi) return null;
              return (
                <button
                  type="button"
                  className="btn btn-ghost"
                  onClick={() => {
                    dirtyRef.current = false;
                    const updated = marketCosts.map((mc) =>
                      mc.transport_source === "unknown" || mc.transport_cost_rs === ""
                        ? {
                            ...mc,
                            transport_source: "partner_estimate",
                            transport_cost_rs: String(firstQuote.transport_cost_rs),
                          }
                        : mc
                    );
                    setMarketCosts(updated);
                    onSaveCosts?.(buildUpdatedCaseWithCosts(farmerCase, updated), updated);
                    runOptimisation(updated);
                  }}
                >
                  Apply ₹{Number(firstQuote.transport_cost_rs).toLocaleString()} estimate to all mandis
                </button>
              );
            })()}
            <button
              type="button"
              className="btn btn-secondary"
              onClick={() => {
                dirtyRef.current = false;
                onSaveCosts?.(buildUpdatedCaseWithCosts(farmerCase, marketCosts), marketCosts);
                runOptimisation(marketCosts);
              }}
            >
              Recalculate Net Return
            </button>
            {onClearForm && (
              <button type="button" className="btn btn-ghost" onClick={onClearForm}>
                Clear Form
              </button>
            )}
          </div>
        </div>

        <details style={{ marginTop: "10px" }}>
          <summary style={{ cursor: "pointer", fontWeight: 600 }}>
            Edit Per-Market Transport, Fees, Commission (%) &amp; Other Charges
          </summary>
          <div style={{ marginTop: "10px", display: "grid", gap: "10px" }}>
            {marketCosts.map((mc) => (
              <div
                key={mc.market_id}
                style={{
                  border: "1px solid var(--border)",
                  borderRadius: "10px",
                  padding: "10px",
                }}
              >
                <div className="row-between" style={{ marginBottom: "6px" }}>
                  <strong>{mc.display_name}</strong>
                  <label style={{ fontSize: "0.85rem", display: "flex", gap: "6px", alignItems: "center" }}>
                    <input
                      type="checkbox"
                      checked={mc.fees_unknown}
                      onChange={(e) =>
                        updateCostRow(mc.market_id, { fees_unknown: e.target.checked })
                      }
                    />
                    Commission / fees unknown
                  </label>
                </div>
                <div className="grid-2">
                  <div>
                    <label className="field-help">Transport Source</label>
                    <select
                      className="select"
                      value={mc.transport_source}
                      onChange={(e) =>
                        updateCostRow(mc.market_id, { transport_source: e.target.value })
                      }
                    >
                      <option value="farmer_quote">I have a quote</option>
                      <option value="partner_estimate">Estimate provided by partner</option>
                      <option value="synthetic_demo_only">Demo quote</option>
                      <option value="unknown">Unknown</option>
                      <option value="no_vehicle">No vehicle / transporter</option>
                    </select>
                  </div>
                  <div>
                    <label className="field-help">Transport Cost (₹)</label>
                    <input
                      type="number"
                      min="0"
                      className="input"
                      disabled={
                        mc.transport_source === "unknown" || mc.transport_source === "no_vehicle"
                      }
                      placeholder="Unknown"
                      value={mc.transport_cost_rs}
                      onChange={(e) =>
                        updateCostRow(mc.market_id, { transport_cost_rs: e.target.value })
                      }
                    />
                  </div>
                </div>
                {!mc.fees_unknown && (
                  <div className="grid-2" style={{ marginTop: "8px" }}>
                    <div>
                      <label className="field-help">Loading / Market Fee (₹)</label>
                      <div className="grid-2">
                        <input
                          type="number"
                          min="0"
                          placeholder="Loading ₹"
                          className="input"
                          value={mc.loading_unloading_rs}
                          onChange={(e) =>
                            updateCostRow(mc.market_id, { loading_unloading_rs: e.target.value })
                          }
                        />
                        <input
                          type="number"
                          min="0"
                          placeholder="Market fee ₹"
                          className="input"
                          value={mc.market_fee_rs}
                          onChange={(e) =>
                            updateCostRow(mc.market_id, { market_fee_rs: e.target.value })
                          }
                        />
                      </div>
                    </div>
                    <div>
                      <label className="field-help">Commission (%) &amp; Other Charges (₹)</label>
                      <div className="grid-2">
                        <input
                          type="number"
                          min="0"
                          max="100"
                          step="0.1"
                          placeholder="Commission %"
                          className="input"
                          value={mc.commission_pct}
                          onChange={(e) =>
                            updateCostRow(mc.market_id, { commission_pct: e.target.value })
                          }
                        />
                        <input
                          type="number"
                          min="0"
                          placeholder="Other charges ₹"
                          className="input"
                          value={mc.other_known_costs_rs}
                          onChange={(e) =>
                            updateCostRow(mc.market_id, { other_known_costs_rs: e.target.value })
                          }
                        />
                      </div>
                    </div>
                  </div>
                )}
              </div>
            ))}
          </div>
        </details>
      </div>

      {resultState.loading && <div className="card">Calculating net realisation across markets...</div>}

      {resultState.error && (
        <WarningBanner
          variant="danger"
          title="Optimisation request failed"
          messages={[resultState.error]}
        />
      )}

      {!resultState.loading && !resultState.error && resultState.data && (
        <>
          {resultState.data.warnings?.length > 0 && (
            <WarningBanner
              variant="warn"
              title="Estimate Completeness Notice"
              messages={resultState.data.warnings}
            />
          )}

          {resultState.data.options.map((opt) => {
            const b = opt.breakdown;
            return (
              <div
                key={opt.option_id}
                className="card"
                style={{
                  borderColor:
                    opt.option_id === resultState.data.best_feasible_option_id
                      ? "var(--primary)"
                      : "var(--border)",
                }}
              >
                <div className="row-between">
                  <div>
                    <strong>
                      #{opt.rank} {opt.display_name} ({opt.action === "sell_now" ? "Sell Now" : "Wait 1 Day"})
                    </strong>
                    <div className="price-sub">
                      Report date: {opt.price_report_date || "N/A"} • {opt.price_source_type}
                    </div>
                  </div>
                  <div style={{ display: "flex", gap: "6px", flexWrap: "wrap" }}>
                    {opt.option_id === resultState.data.best_feasible_option_id && (
                      <span className="badge badge-recent">TOP RANKED</span>
                    )}
                    {b?.is_incomplete_estimate && (
                      <span className="badge badge-delayed">INCOMPLETE ESTIMATE</span>
                    )}
                    {!opt.feasible && <span className="badge badge-stale">INFEASIBLE</span>}
                  </div>
                </div>

                {b && (
                  <>
                    <div className="price-hero" style={{ marginTop: "8px" }}>
                      Net: ₹{b.net_realisation_rs.toLocaleString()} (₹{b.net_realisation_per_kg}/kg harvested)
                    </div>
                    <div className="table-wrap" style={{ marginTop: "8px" }}>
                      <table>
                        <tbody>
                          <tr>
                            <th>Saleable / Harvested Qty</th>
                            <td>
                              {b.saleable_quantity_kg.toLocaleString()} kg /{" "}
                              {b.original_quantity_kg.toLocaleString()} kg
                            </td>
                          </tr>
                          <tr>
                            <th>Modal Price Used</th>
                            <td>
                              ₹{b.expected_price_rs_per_kg}/kg (₹{b.expected_price_rs_qtl}/quintal)
                            </td>
                          </tr>
                          <tr>
                            <th>Gross Value</th>
                            <td>₹{b.gross_value_rs.toLocaleString()}</td>
                          </tr>
                          <tr>
                            <th>Transport</th>
                            <td>
                              {b.transport_cost_rs !== null
                                ? `−₹${b.transport_cost_rs.toLocaleString()}`
                                : "Not verified"}
                            </td>
                          </tr>
                          <tr>
                            <th>Loading / Unloading</th>
                            <td>
                              {b.loading_unloading_rs !== null
                                ? `−₹${b.loading_unloading_rs.toLocaleString()}`
                                : "Not verified"}
                            </td>
                          </tr>
                          <tr>
                            <th>Market Fee</th>
                            <td>
                              {b.market_fee_rs !== null
                                ? `−₹${b.market_fee_rs.toLocaleString()}`
                                : "Not verified"}
                            </td>
                          </tr>
                          <tr>
                            <th>Commission</th>
                            <td>
                              {b.commission_rs !== null
                                ? `−₹${b.commission_rs.toLocaleString()}`
                                : "Not verified"}
                            </td>
                          </tr>
                          <tr>
                            <th>Other Charges</th>
                            <td>
                              {b.other_known_costs_rs !== null && b.other_known_costs_rs !== undefined
                                ? `−₹${b.other_known_costs_rs.toLocaleString()}`
                                : "Not verified"}
                            </td>
                          </tr>
                          <tr>
                            <th>Known Deductions Total</th>
                            <td>−₹{b.known_deductions_total_rs.toLocaleString()}</td>
                          </tr>
                        </tbody>
                      </table>
                    </div>
                  </>
                )}

                {opt.infeasible_reasons?.length > 0 && (
                  <WarningBanner
                    variant="danger"
                    title="Blocked by constraints"
                    messages={opt.infeasible_reasons}
                  />
                )}
                {opt.warnings?.length > 0 && (
                  <p className="field-help" style={{ color: "var(--warn-text)", marginTop: "6px" }}>
                    {opt.warnings.join(" ")}
                  </p>
                )}
              </div>
            );
          })}

          <div className="grid-2" style={{ marginTop: "12px" }}>
            <button
              type="button"
              className="btn btn-ghost"
              onClick={() => {
                if (dirtyRef.current) {
                  dirtyRef.current = false;
                  onSaveCosts?.(buildUpdatedCaseWithCosts(farmerCase, marketCosts), marketCosts);
                }
                onBackToMarkets();
              }}
            >
              ← Back to Market Prices
            </button>
            <button
              type="button"
              className="btn btn-primary btn-block"
              onClick={() => {
                dirtyRef.current = false;
                onSaveCosts?.(buildUpdatedCaseWithCosts(farmerCase, marketCosts), marketCosts);
                onProceedNext();
              }}
            >
              Next: Recommendation Preview →
            </button>
          </div>
        </>
      )}
    </div>
  );
}
