import React, { useEffect, useState } from "react";
import { BookmarkIcon, ChatBubbleIcon, RefreshIcon } from "../components/Icons";
import WarningBanner from "../components/WarningBanner";
import { fetchSavedDecisions } from "../services/api";

export default function SavedDecisionsPage({ onStartNew, onOpenChat }) {
  const [state, setState] = useState({ loading: true, error: null, decisions: [] });

  const loadDecisions = async () => {
    setState((prev) => ({ ...prev, loading: true, error: null }));
    try {
      const res = await fetchSavedDecisions(50);
      setState({ loading: false, error: null, decisions: res.decisions || [] });
    } catch (err) {
      setState({
        loading: false,
        error: err.message || "Could not load saved decisions.",
        decisions: [],
      });
    }
  };

  useEffect(() => {
    loadDecisions();
  }, []);

  return (
    <div className="card">
      <div className="row-between" style={{ marginBottom: "12px" }}>
        <div>
          <h2 className="inline-icon-heading">
            <BookmarkIcon size={18} />
            <span>Saved Farmer Decisions</span>
          </h2>
          <p className="field-help" style={{ marginTop: 0 }}>
            Finalized recommendations saved from Step 4 (stored locally in{" "}
            <code>data/processed/saved_decisions.json</code>).
          </p>
        </div>
        <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
          <button type="button" className="btn btn-secondary" onClick={loadDecisions}>
            <RefreshIcon size={15} />
            <span>Refresh</span>
          </button>
          <button type="button" className="btn btn-ghost" onClick={onOpenChat}>
            <ChatBubbleIcon size={15} />
            <span>Chat with FasalMitra AI</span>
          </button>
          <button type="button" className="btn btn-primary" onClick={onStartNew}>
            New Lot Assessment
          </button>
        </div>
      </div>

      {state.loading && (
        <p className="muted" style={{ fontSize: "0.9rem" }}>
          Loading saved decisions...
        </p>
      )}

      {state.error && <WarningBanner variant="danger" title={state.error} />}

      {!state.loading && !state.error && state.decisions.length === 0 && (
        <div className="banner banner-info">
          No saved decisions yet. Complete Steps 1–4 and click{" "}
          <strong>Finish &amp; Save Decision</strong> at the end of Step 4 to store a record here.
        </div>
      )}

      {!state.loading && state.decisions.length > 0 && (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>ID &amp; Date</th>
                <th>Lot</th>
                <th>Chosen Mandi &amp; Action</th>
                <th>Rate &amp; Net Return</th>
                <th>Ripeness / Wait Risk</th>
                <th>Notes &amp; Unknowns</th>
              </tr>
            </thead>
            <tbody>
              {state.decisions.map((item) => (
                <tr key={item.decision_id}>
                  <td>
                    <strong>{item.decision_id}</strong>
                    <div className="muted" style={{ fontSize: "0.76rem" }}>
                      {item.saved_at}
                    </div>
                  </td>
                  <td>
                    {item.commodity || "Tomato"} ({item.variety || "Tomato"} /{" "}
                    {item.grade || "Local"})
                    <div className="muted" style={{ fontSize: "0.78rem" }}>
                      {Number(item.quantity_kg || 0).toLocaleString("en-IN")} kg
                    </div>
                  </td>
                  <td>
                    <strong>{item.recommended_market || "—"}</strong>
                    <div className="muted" style={{ fontSize: "0.78rem" }}>
                      {item.recommended_action === "wait_1_day" ? "Wait 1 Day" : "Sell Today"}
                      {item.price_report_date ? ` • Report: ${item.price_report_date}` : ""}
                    </div>
                  </td>
                  <td>
                    {item.modal_price_rs_per_kg != null
                      ? `₹${Number(item.modal_price_rs_per_kg).toFixed(2)}/kg`
                      : "—"}
                    <div className="muted" style={{ fontSize: "0.78rem" }}>
                      {item.net_realisation_rs != null
                        ? `Net: ₹${Math.round(Number(item.net_realisation_rs)).toLocaleString("en-IN")}`
                        : ""}
                    </div>
                  </td>
                  <td>
                    <span className="badge badge-demo">
                      {item.wait_risk_band || item.ripening_verdict || "—"}
                    </span>
                  </td>
                  <td className="wrap-cell">
                    {item.farmer_note && <div>{item.farmer_note}</div>}
                    {item.unknowns?.length > 0 && (
                      <div className="muted" style={{ fontSize: "0.78rem" }}>
                        Unknowns: {item.unknowns.join(", ")}
                      </div>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
