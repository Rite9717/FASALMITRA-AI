import React, { useEffect, useState } from "react";
import {
  BookmarkIcon,
  ChatBubbleIcon,
  CloudSunIcon,
  TruckIcon,
} from "../components/Icons";
import WarningBanner from "../components/WarningBanner";
import {
  fetchServiceOptions,
  postAgentChat,
  postQuoteRequest,
  postRecommendation,
  postRipeningRisk,
  saveDecision,
} from "../services/api";

function buildRecommendationPayload(farmerCase, lang) {
  const quotes = (farmerCase?.transport_quotes || []).map((q) => ({
    market_id: q.market_id,
    amount_rs:
      q.amount_rs !== "" && q.amount_rs !== null && q.amount_rs !== undefined
        ? Number(q.amount_rs)
        : null,
    source:
      q.amount_rs !== "" && q.amount_rs !== null && q.amount_rs !== undefined
        ? q.source || "farmer_quote"
        : q.source === "no_vehicle"
          ? "no_vehicle"
          : "unknown",
  }));

  const numOrNull = (val) =>
    val !== "" && val !== null && val !== undefined && !Number.isNaN(Number(val))
      ? Number(val)
      : null;

  const feesKnown =
    Boolean(farmerCase?.handling_fees_known) &&
    farmerCase?.handling_fees_rs !== "" &&
    farmerCase?.handling_fees_rs !== undefined;

  const loadingUnloadingRs =
    numOrNull(farmerCase?.loading_unloading_rs) ??
    (feesKnown ? numOrNull(farmerCase.handling_fees_rs) : null);
  const marketFeeRs = numOrNull(farmerCase?.market_fee_rs);
  const commissionPct = numOrNull(farmerCase?.commission_pct);
  const otherKnownCostsRs = numOrNull(farmerCase?.other_known_costs_rs);

  return {
    request_id: farmerCase?.request_id || "rec_session_001",
    district: farmerCase?.district || "Kolar",
    state: farmerCase?.state || "Karnataka",
    commodity: farmerCase?.commodity || "Tomato",
    variety:
      farmerCase?.variety && farmerCase.variety !== "All"
        ? farmerCase.variety
        : "Tomato",
    grade:
      farmerCase?.grade && farmerCase.grade !== "All"
        ? farmerCase.grade
        : "Local",
    quantity_kg: Number(farmerCase.quantity_kg),
    maturity_stage: farmerCase?.maturity_stage || "unknown",
    harvest_date: farmerCase?.harvest_date || undefined,
    sell_by_date:
      farmerCase?.sell_by_date &&
      (!farmerCase?.harvest_date || farmerCase.sell_by_date >= farmerCase.harvest_date)
        ? farmerCase.sell_by_date
        : undefined,
    cash_urgency: farmerCase?.cash_urgency || "tomorrow",
    cash_needed_by: farmerCase?.cash_needed_by || undefined,
    storage_available: Boolean(farmerCase?.storage_available),
    storage_temp_c:
      farmerCase?.storage_temp_c !== "" && farmerCase?.storage_temp_c !== undefined
        ? Number(farmerCase.storage_temp_c)
        : null,
    storage_temp_verified: Boolean(farmerCase?.storage_temp_verified),
    target_market_id: farmerCase?.target_market_id || undefined,
    transport_quotes: quotes,
    loading_unloading_rs: loadingUnloadingRs,
    market_fee_rs: marketFeeRs,
    commission_rate:
      commissionPct !== null ? Number((commissionPct / 100).toFixed(4)) : null,
    other_known_costs_rs: otherKnownCostsRs,
    unknown_costs: Array.isArray(farmerCase?.unknown_costs)
      ? farmerCase.unknown_costs
      : [],
    language: ["en", "kn", "hi"].includes(lang) ? lang : "en",
  };
}

function riskBadgeClass(band) {
  if (band === "low") return "badge";
  if (band === "high") return "badge badge-danger";
  return "badge badge-demo";
}

export default function RecommendationPage({
  farmerCase,
  lang = "en",
  savedUiState = null,
  onUiStateChange,
  onBackToCalculation,
  onEditInputs,
  onClearForm,
  onGoVoice,
  onRecommendationLoaded,
  onOpenChat,
  onOpenSaved,
}) {
  const hasRealLot = Boolean(farmerCase && Number(farmerCase.quantity_kg) > 0);
  const [state, setState] = useState({ loading: hasRealLot, error: null, data: null });
  const [showEvidence, setShowEvidence] = useState(false);
  const [farmerApproved, setFarmerApprovedState] = useState(
    Boolean(savedUiState?.farmerApproved)
  );
  const [agentQuestion, setAgentQuestion] = useState("");
  const [agentChat, setAgentChat] = useState({ loading: false, reply: null, source: null });
  const [servicesState, setServicesState] = useState({
    loading: false,
    error: null,
    options: [],
    disclaimer: "",
  });
  const [serviceFilter, setServiceFilter] = useState("all");
  const [selectedContact, setSelectedContact] = useState(null);
  const [quoteConsent, setQuoteConsent] = useState(false);
  const [shareFarmerPhone, setShareFarmerPhone] = useState(false);
  const [farmerPhone, setFarmerPhone] = useState("");
  const [quoteNotes, setQuoteNotes] = useState("");
  const [quoteState, setQuoteState] = useState({ loading: false, error: null, result: null });
  const [waitDays, setWaitDaysState] = useState(
    savedUiState?.waitDays === 2 ? 2 : 1
  );
  const [handlingCond, setHandlingCondState] = useState(
    savedUiState?.handlingCond || "normal"
  );
  const [ripenState, setRipenState] = useState({ loading: false, error: null, data: null });
  const [decisionNote, setDecisionNoteState] = useState(
    savedUiState?.decisionNote || ""
  );

  const setFarmerApproved = (val) => {
    setFarmerApprovedState(val);
    onUiStateChange?.({ farmerApproved: Boolean(val) });
  };
  const setWaitDays = (val) => {
    setWaitDaysState(val);
    onUiStateChange?.({ waitDays: val });
  };
  const setHandlingCond = (val) => {
    setHandlingCondState(val);
    onUiStateChange?.({ handlingCond: val });
  };
  const setDecisionNote = (val) => {
    setDecisionNoteState(val);
    onUiStateChange?.({ decisionNote: val });
  };
  const [saveState, setSaveState] = useState({ loading: false, error: null, saved: null });

  const loadRipeningCheck = async (targetWaitDays, targetHandling) => {
    setRipenState((prev) => ({ ...prev, loading: true, error: null }));
    try {
      const res = await postRipeningRisk({
        market_id: farmerCase?.target_market_id || "KOLAR_APMC",
        maturity_stage: farmerCase?.maturity_stage || "unknown",
        wait_days: targetWaitDays,
        storage_available: Boolean(farmerCase?.storage_available),
        storage_temp_c:
          farmerCase?.storage_temp_c !== "" && farmerCase?.storage_temp_c !== undefined
            ? Number(farmerCase.storage_temp_c)
            : null,
        storage_temp_verified: Boolean(farmerCase?.storage_temp_verified),
        handling_condition: targetHandling,
        language: ["en", "kn", "hi"].includes(lang) ? lang : "en",
      });
      setRipenState({ loading: false, error: null, data: res });
    } catch (err) {
      setRipenState({
        loading: false,
        error: err.message || "Could not run ripening risk model.",
        data: null,
      });
    }
  };

  useEffect(() => {
    loadRipeningCheck(waitDays, handlingCond);
  }, [farmerCase, lang, waitDays, handlingCond]);

  const handleAskAgent = async (e) => {
    e.preventDefault();
    if (!agentQuestion.trim() || !state.data) return;
    setAgentChat({ loading: true, reply: null, source: null });
    try {
      const res = await postAgentChat({
        session_id: state.data.request_id,
        message: agentQuestion.trim(),
        language: ["en", "kn", "hi"].includes(lang) ? lang : "en",
        recommendation_context: {
          summary: state.data.summary,
          recommended_option: state.data.recommended_option,
          perishability_wait_1_day: state.data.perishability_wait_1_day,
          risks: state.data.risks,
          unknowns: state.data.unknowns,
        },
      });
      setAgentChat({ loading: false, reply: res.reply, source: res.source });
    } catch (err) {
      setAgentChat({
        loading: false,
        reply: err.message || "Failed to contact Lyzr Agent.",
        source: "fallback_unconfigured",
      });
    }
  };

  const loadRecommendation = async () => {
    if (!hasRealLot) {
      setState({ loading: false, error: null, data: null });
      return;
    }
    setState({ loading: true, error: null, data: null });
    setFarmerApproved(false);
    setSaveState({ loading: false, error: null, saved: null });
    try {
      const payload = buildRecommendationPayload(farmerCase, lang);
      const data = await postRecommendation(payload);
      setState({ loading: false, error: null, data });
      onRecommendationLoaded?.(data);
    } catch (err) {
      setState({
        loading: false,
        error: err.message || "Failed to generate recommendation.",
        data: null,
      });
    }
  };

  const handleFinishAndSave = async () => {
    if (!state.data || !farmerApproved || saveState.loading) return;
    setSaveState({ loading: true, error: null, saved: null });
    try {
      const bestOpt = state.data.recommended_option;
      const savedRes = await saveDecision({
        request_id: state.data.request_id,
        commodity: farmerCase?.commodity || "Tomato",
        variety: farmerCase?.variety || "Tomato",
        grade: farmerCase?.grade || "Local",
        quantity_kg: Number(farmerCase.quantity_kg),
        recommended_market: bestOpt?.display_name || farmerCase?.target_market_id || "Kolar APMC",
        recommended_action: bestOpt?.action || "sell_now",
        price_report_date: bestOpt?.price_report_date || null,
        modal_price_rs_per_kg: bestOpt?.breakdown?.expected_price_rs_per_kg ?? null,
        net_realisation_rs: bestOpt?.breakdown?.net_realisation_rs ?? null,
        wait_risk_band: state.data.perishability_wait_1_day?.risk_band || null,
        ripening_verdict: ripenState.data?.verdict || null,
        unknowns: state.data.unknowns || [],
        summary: state.data.summary,
        farmer_note: decisionNote.trim() || null,
      });
      setSaveState({ loading: false, error: null, saved: savedRes.decision });
    } catch (err) {
      setSaveState({
        loading: false,
        error: err.message || "Could not save decision.",
        saved: null,
      });
    }
  };

  const loadServices = async () => {
    setServicesState((prev) => ({ ...prev, loading: true, error: null }));
    try {
      const res = await fetchServiceOptions();
      setServicesState({
        loading: false,
        error: null,
        options: res.options || [],
        disclaimer: res.disclaimer || "",
      });
    } catch (err) {
      setServicesState({
        loading: false,
        error: err.message || "Failed to load transport & storage directory.",
        options: [],
        disclaimer: "",
      });
    }
  };

  useEffect(() => {
    if (!hasRealLot) {
      setState({ loading: false, error: null, data: null });
      return;
    }
    loadRecommendation();
    loadServices();
  }, [farmerCase, lang, hasRealLot]);

  const handleOpenQuote = (opt) => {
    setSelectedContact(opt);
    setQuoteConsent(false);
    setShareFarmerPhone(false);
    setQuoteNotes("");
    setQuoteState({ loading: false, error: null, result: null });
  };

  const handleSubmitQuote = async (e) => {
    e.preventDefault();
    if (!selectedContact || !quoteConsent) return;
    setQuoteState({ loading: true, error: null, result: null });
    try {
      const targetMarketId = best?.market_id || farmerCase?.target_market_id || "KOLAR_APMC";
      const res = await postQuoteRequest({
        request_id: rec?.request_id || farmerCase?.request_id || "rec_session_001",
        contact_id: selectedContact.contact_id,
        market_id: targetMarketId,
        commodity: farmerCase?.commodity || "Tomato",
        variety:
          farmerCase?.variety && farmerCase.variety !== "All"
            ? farmerCase.variety
            : "Tomato",
        grade:
          farmerCase?.grade && farmerCase.grade !== "All" ? farmerCase.grade : "Local",
        quantity_kg: Number(farmerCase.quantity_kg),
        preferred_date: best?.target_date || undefined,
        farmer_consent: true,
        share_farmer_phone: Boolean(shareFarmerPhone && farmerPhone.trim()),
        farmer_phone: shareFarmerPhone && farmerPhone.trim() ? farmerPhone.trim() : null,
        notes: quoteNotes.trim() || null,
      });
      setQuoteState({ loading: false, error: null, result: res });
    } catch (err) {
      setQuoteState({
        loading: false,
        error: err.message || "Could not record quote request.",
        result: null,
      });
    }
  };

  const visibleServices = servicesState.options.filter(
    (opt) => serviceFilter === "all" || opt.service_type === serviceFilter
  );

  const rec = state.data;
  const best = rec?.recommended_option;
  const bd = rec?.calculation_breakdown;

  if (!hasRealLot) {
    return (
      <div className="card">
        <h2>Decision &amp; Explainable Advice</h2>
        <WarningBanner
          variant="warn"
          title="No harvest lot entered yet"
          messages={[
            "Talk to the Voice Agent or complete Step 1 (Crop & Costs) so advice uses your real harvest quantity and transport cost instead of demo data.",
          ]}
        />
        <div className="grid-2" style={{ marginTop: "12px" }}>
          <button type="button" className="btn btn-primary" onClick={onGoVoice}>
            Talk to Voice Agent
          </button>
          <button type="button" className="btn btn-secondary" onClick={onEditInputs}>
            Fill Step 1 Form
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="card">
      <div className="row-between">
        <h2 style={{ margin: 0 }}>Decision &amp; Explainable Advice</h2>
        <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
          <button
            type="button"
            className="btn btn-secondary"
            onClick={loadRecommendation}
            disabled={state.loading}
          >
            {state.loading ? "Calculating..." : "Refresh Advice"}
          </button>
          {onClearForm && (
            <button type="button" className="btn btn-ghost" onClick={onClearForm}>
              Clear Form
            </button>
          )}
        </div>
      </div>

      {state.loading && (
        <p style={{ marginTop: "12px" }}>
          Combining market quotes, D+1 forecast gates, NHB perishability rules, and net returns...
        </p>
      )}

      {state.error && (
        <WarningBanner
          variant="danger"
          title="Could not compute recommendation"
          details={state.error}
        />
      )}

      {rec && (
        <>
          <WarningBanner
            variant="info"
            title={rec.summary}
            details={`Source: ${rec.evidence?.source_name || "AGMARKNET"} • Farmer decides — never auto-booked.`}
          />

          {best && bd && (
            <div className="market-card" style={{ marginTop: "12px" }}>
              <div className="row-between">
                <div>
                  <strong>
                    Recommended: {best.action === "sell_now" ? "Sell Now" : "Wait 1 Day"} at{" "}
                    {best.display_name}
                  </strong>
                  <div style={{ fontSize: "0.85rem", color: "var(--muted)" }}>
                    Report date: {best.price_report_date || "N/A"} • Unit: {best.display_unit} (
                    {best.price_unit} source)
                  </div>
                </div>
                <span className={bd.is_incomplete_estimate ? "badge badge-demo" : "badge"}>
                  {bd.is_incomplete_estimate ? "Incomplete cost estimate" : "Complete costs"}
                </span>
              </div>

              <table style={{ marginTop: "10px" }}>
                <tbody>
                  <tr>
                    <th>Reported Modal Price</th>
                    <td>
                      ₹{bd.expected_price_rs_per_kg.toFixed(2)}/kg (₹
                      {bd.expected_price_rs_qtl.toFixed(0)}/qtl)
                    </td>
                  </tr>
                  <tr>
                    <th>Gross Value ({bd.original_quantity_kg} kg)</th>
                    <td>₹{bd.gross_value_rs.toLocaleString("en-IN")}</td>
                  </tr>
                  <tr>
                    <th>Transport</th>
                    <td>
                      {bd.transport_cost_rs !== null && bd.transport_cost_rs !== undefined
                        ? `- ₹${bd.transport_cost_rs.toLocaleString("en-IN")}`
                        : "Not verified"}
                    </td>
                  </tr>
                  <tr>
                    <th>Loading / Unloading</th>
                    <td>
                      {bd.loading_unloading_rs !== null && bd.loading_unloading_rs !== undefined
                        ? `- ₹${bd.loading_unloading_rs.toLocaleString("en-IN")}`
                        : "Not verified"}
                    </td>
                  </tr>
                  <tr>
                    <th>Market Fee</th>
                    <td>
                      {bd.market_fee_rs !== null && bd.market_fee_rs !== undefined
                        ? `- ₹${bd.market_fee_rs.toLocaleString("en-IN")}`
                        : "Not verified"}
                    </td>
                  </tr>
                  <tr>
                    <th>Commission</th>
                    <td>
                      {bd.commission_rs !== null && bd.commission_rs !== undefined
                        ? `- ₹${bd.commission_rs.toLocaleString("en-IN")}`
                        : "Not verified"}
                    </td>
                  </tr>
                  {bd.other_known_costs_rs !== null && bd.other_known_costs_rs !== undefined && (
                    <tr>
                      <th>Other Charges</th>
                      <td>- ₹{bd.other_known_costs_rs.toLocaleString("en-IN")}</td>
                    </tr>
                  )}
                  <tr>
                    <th>Known Deductions Total</th>
                    <td>- ₹{bd.known_deductions_total_rs.toLocaleString("en-IN")}</td>
                  </tr>
                  <tr>
                    <th>Estimated Net Realisation</th>
                    <td>
                      <strong>
                        ₹{bd.net_realisation_rs.toLocaleString("en-IN")} (₹
                        {bd.net_realisation_per_kg.toFixed(2)}/kg)
                      </strong>
                    </td>
                  </tr>
                </tbody>
              </table>
              {farmerCase?.target_market_id &&
                best.market_id !== farmerCase.target_market_id &&
                (() => {
                  const targetOpt =
                    rec?.alternatives?.find(
                      (opt) =>
                        opt.market_id === farmerCase.target_market_id &&
                        opt.action === "sell_now"
                    ) ||
                    rec?.alternatives?.find(
                      (opt) => opt.market_id === farmerCase.target_market_id
                    );
                  if (!targetOpt?.breakdown) return null;
                  const tb = targetOpt.breakdown;
                  return (
                    <div
                      style={{
                        marginTop: "10px",
                        padding: "8px 10px",
                        borderRadius: "8px",
                        background: "var(--surface-alt, #f6f8f4)",
                        fontSize: "0.86rem",
                      }}
                    >
                      <strong>Your Selected Mandi ({targetOpt.display_name}):</strong>{" "}
                      Gross ₹{tb.gross_value_rs.toLocaleString("en-IN")} − Deductions ₹
                      {tb.known_deductions_total_rs.toLocaleString("en-IN")}
                      {tb.transport_cost_rs !== null && tb.transport_cost_rs !== undefined
                        ? ` (Transport ₹${tb.transport_cost_rs.toLocaleString("en-IN")})`
                        : ""}
                      {" = "}
                      <strong>
                        Net ₹{tb.net_realisation_rs.toLocaleString("en-IN")} (₹
                        {tb.net_realisation_per_kg.toFixed(2)}/kg)
                      </strong>
                    </div>
                  );
                })()}
            </div>
          )}

          <div className="grid-2" style={{ marginTop: "12px" }}>
            <div className="market-card">
              <div className="row-between">
                <strong>Sell Now Risk</strong>
                <span className={riskBadgeClass(rec.perishability_sell_now?.risk_band)}>
                  {rec.perishability_sell_now?.risk_band?.toUpperCase()}
                </span>
              </div>
              <p style={{ fontSize: "0.88rem", margin: "6px 0 0" }}>
                {rec.perishability_sell_now?.reasons?.join(" ")}
              </p>
            </div>

            <div className="market-card">
              <div className="row-between">
                <strong>Wait 1 Day Risk (NHB Rules)</strong>
                <span className={riskBadgeClass(rec.perishability_wait_1_day?.risk_band)}>
                  {rec.perishability_wait_1_day?.risk_band?.toUpperCase()}
                </span>
              </div>
              <p style={{ fontSize: "0.88rem", margin: "6px 0 0" }}>
                {rec.perishability_wait_1_day?.reasons?.join(" ")}
              </p>
              <div style={{ fontSize: "0.8rem", color: "var(--muted)", marginTop: "4px" }}>
                NHB target ({rec.perishability_wait_1_day?.reference_guidance?.maturity_stage}):{" "}
                {rec.perishability_wait_1_day?.reference_guidance?.recommended_temp_c},{" "}
                {rec.perishability_wait_1_day?.reference_guidance?.recommended_rh_pct}
              </div>
            </div>
          </div>

          {ripenState.data && (
            <div className="market-card" style={{ marginTop: "12px", background: "var(--surface-alt)" }}>
              <div className="row-between" style={{ gap: "8px", flexWrap: "wrap" }}>
                <strong className="inline-icon-heading">
                  <CloudSunIcon size={16} />
                  <span>ML Ripening &amp; Live Weather Predictor ({ripenState.data.model_version})</span>
                </strong>
                <span className={riskBadgeClass(ripenState.data.risk_band)}>
                  {ripenState.data.verdict.replace(/_/g, " ")} •{" "}
                  {Math.round(ripenState.data.safe_to_wait_probability * 100)}% safe
                </span>
              </div>

              <div
                style={{
                  display: "flex",
                  gap: "8px",
                  flexWrap: "wrap",
                  marginTop: "10px",
                  alignItems: "center",
                }}
              >
                <span style={{ fontSize: "0.84rem", fontWeight: 700 }}>Check wait horizon:</span>
                {[
                  [1, "Tomorrow (D+1)"],
                  [2, "Day After Tomorrow (D+2)"],
                ].map(([d, label]) => (
                  <button
                    key={d}
                    type="button"
                    className={waitDays === d ? "btn btn-primary" : "btn btn-ghost"}
                    style={{ width: "auto", minHeight: "34px", padding: "4px 10px", fontSize: "0.82rem" }}
                    onClick={() => setWaitDays(d)}
                  >
                    {label}
                  </button>
                ))}
                <span style={{ fontSize: "0.84rem", fontWeight: 700, marginLeft: "6px" }}>
                  Lot condition:
                </span>
                {[
                  ["normal", "Normal"],
                  ["bruised", "Bruised"],
                  ["wet", "Wet / Rain"],
                ].map(([val, label]) => (
                  <button
                    key={val}
                    type="button"
                    className={handlingCond === val ? "btn btn-secondary" : "btn btn-ghost"}
                    style={{ minHeight: "34px", padding: "4px 10px", fontSize: "0.82rem" }}
                    onClick={() => setHandlingCond(val)}
                  >
                    {label}
                  </button>
                ))}
              </div>

              <p style={{ fontSize: "0.9rem", margin: "10px 0 6px" }}>
                {ripenState.data.spoken_summary}
              </p>

              <div style={{ fontSize: "0.82rem", color: "var(--muted)" }}>
                <strong>Weather ({ripenState.data.forecast_date} • {ripenState.data.weather_source}):</strong>{" "}
                Mean {ripenState.data.weather_snapshot?.temp_mean_c}°C (High{" "}
                {ripenState.data.weather_snapshot?.temp_max_c}°C), Humidity{" "}
                {ripenState.data.weather_snapshot?.humidity_pct}%, Rain{" "}
                {ripenState.data.weather_snapshot?.precip_mm} mm
              </div>

              {ripenState.data.follow_up_questions?.length > 0 && (
                <div style={{ marginTop: "8px", fontSize: "0.84rem", color: "var(--warn-text)" }}>
                  <strong>Follow-up to refine prediction:</strong>{" "}
                  {ripenState.data.follow_up_questions.join(" ")}
                </div>
              )}
            </div>
          )}

          {rec.alternatives?.length > 0 && (
            <div style={{ marginTop: "14px" }}>
              <h3 style={{ marginBottom: "6px", fontSize: "1rem" }}>All Ranked Options</h3>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Market</th>
                      <th>Action</th>
                      <th>Net Return</th>
                      <th>Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {[...(best ? [best] : []), ...rec.alternatives].map((opt) => (
                      <tr key={opt.option_id}>
                        <td>{opt.display_name}</td>
                        <td>{opt.action === "sell_now" ? "Sell Now" : "Wait 1 Day"}</td>
                        <td>
                          {opt.breakdown
                            ? `₹${opt.breakdown.net_realisation_rs.toLocaleString("en-IN")} (₹${opt.breakdown.net_realisation_per_kg.toFixed(2)}/kg)`
                            : "—"}
                        </td>
                        <td className="wrap-cell">
                          {opt.feasible
                            ? "Feasible"
                            : opt.action === "wait_1_day"
                              ? `Not eligible to wait — ${opt.infeasible_reasons?.join("; ") || "Constraint"}`
                              : opt.infeasible_reasons?.join("; ") || "Infeasible"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {(rec.risks?.length > 0 || rec.unknowns?.length > 0) && (
            <div style={{ marginTop: "12px" }}>
              {rec.unknowns?.length > 0 && (
                <WarningBanner
                  variant="warn"
                  title="Unknowns (never assumed zero)"
                  details={rec.unknowns.join(" • ")}
                />
              )}
              {rec.risks?.length > 0 && (
                <WarningBanner
                  variant="info"
                  title="Key Risks & Forecast Caveats"
                  details={rec.risks.join(" • ")}
                />
              )}
            </div>
          )}

          <div style={{ marginTop: "12px" }}>
            <button
              type="button"
              className="btn btn-ghost"
              onClick={() => setShowEvidence((v) => !v)}
            >
              {showEvidence ? "Hide Evidence & Forecast Details" : "Why this recommendation?"}
            </button>
            {showEvidence && (
              <div className="market-card" style={{ marginTop: "8px", fontSize: "0.86rem" }}>
                <div>
                  <strong>Models / Forecast Status:</strong>{" "}
                  {Object.entries(rec.evidence?.forecast_statuses || {})
                    .map(([k, v]) => `${k}: ${v}`)
                    .join(" | ")}
                </div>
                <div style={{ marginTop: "4px" }}>
                  <strong>Report Dates:</strong>{" "}
                  {Object.entries(rec.evidence?.report_dates || {})
                    .map(([k, v]) => `${k}: ${v || "none"}`)
                    .join(" | ")}
                </div>
                <div style={{ marginTop: "4px" }}>
                  <strong>NHB Caveat:</strong>{" "}
                  {rec.perishability_wait_1_day?.reference_guidance?.caveat}
                </div>
              </div>
            )}
          </div>

          <div className="market-card" style={{ marginTop: "12px", cursor: "default" }}>
            <div className="row-between" style={{ marginBottom: "8px" }}>
              <strong className="inline-icon-heading">
                <ChatBubbleIcon size={16} />
                <span>Ask FasalMitra AI (Quick Question)</span>
              </strong>
              {onOpenChat && (
                <button
                  type="button"
                  className="btn btn-secondary"
                  style={{ minHeight: "34px", padding: "4px 12px", fontSize: "0.84rem" }}
                  onClick={onOpenChat}
                >
                  Open Full Chat Screen →
                </button>
              )}
            </div>
            <form onSubmit={handleAskAgent} style={{ display: "flex", gap: "8px" }}>
              <input
                type="text"
                className="input"
                value={agentQuestion}
                onChange={(e) => setAgentQuestion(e.target.value)}
                placeholder="Ask why this market is better, or ask in Kannada/Hindi..."
                style={{ flex: 1 }}
              />
              <button
                type="submit"
                className="btn btn-primary"
                disabled={agentChat.loading || !agentQuestion.trim()}
              >
                {agentChat.loading ? "Asking..." : "Ask"}
              </button>
            </form>
            {agentChat.reply && (
              <div style={{ marginTop: "10px", fontSize: "0.9rem" }}>
                <strong>Reply ({agentChat.source}):</strong> {agentChat.reply}
              </div>
            )}
          </div>

          <div className="market-card" style={{ marginTop: "12px" }}>
            <div className="row-between" style={{ gap: "8px", flexWrap: "wrap" }}>
              <strong className="inline-icon-heading">
                <TruckIcon size={16} />
                <span>Transport, Cold Storage &amp; FPO Directory (Demo)</span>
              </strong>
              <div style={{ display: "flex", gap: "6px", flexWrap: "wrap" }}>
                {[
                  ["all", "All"],
                  ["transport", "Transport"],
                  ["storage", "Storage"],
                  ["fpo", "FPO"],
                ].map(([val, label]) => (
                  <button
                    key={val}
                    type="button"
                    className={serviceFilter === val ? "btn btn-primary" : "btn btn-ghost"}
                    style={{ padding: "4px 10px", fontSize: "0.82rem" }}
                    onClick={() => setServiceFilter(val)}
                  >
                    {label}
                  </button>
                ))}
              </div>
            </div>

            {servicesState.disclaimer && (
              <p className="muted" style={{ fontSize: "0.8rem", margin: "6px 0 8px" }}>
                {servicesState.disclaimer}
              </p>
            )}

            {servicesState.loading && (
              <p className="muted" style={{ fontSize: "0.86rem" }}>
                Loading service options...
              </p>
            )}

            {servicesState.error && (
              <WarningBanner variant="warn" title={servicesState.error} />
            )}

            {!servicesState.loading && visibleServices.length > 0 && (
              <div className="grid-2" style={{ marginTop: "8px" }}>
                {visibleServices.map((opt) => (
                  <div
                    key={opt.contact_id}
                    className="market-card"
                    style={{ background: "var(--surface-alt, #f8faf8)" }}
                  >
                    <div className="row-between" style={{ gap: "6px", alignItems: "flex-start" }}>
                      <strong>{opt.name}</strong>
                      <span className="badge badge-demo">
                        {opt.service_type} • {opt.verification_status}
                      </span>
                    </div>
                    <div className="muted" style={{ fontSize: "0.82rem", marginTop: "4px" }}>
                      {opt.area} • {opt.rate_terms}
                    </div>
                    <div className="muted" style={{ fontSize: "0.78rem", marginTop: "2px" }}>
                      Phone: {opt.phone} • Verified: {opt.last_verified_at} ({opt.verified_by})
                    </div>
                    <div style={{ marginTop: "8px" }}>
                      <button
                        type="button"
                        className="btn btn-secondary"
                        style={{ padding: "5px 10px", fontSize: "0.82rem" }}
                        onClick={() => handleOpenQuote(opt)}
                      >
                        Request a Quote (Demo Only)
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}

            {selectedContact && (
              <div
                className="market-card"
                style={{
                  marginTop: "12px",
                  border: "1px solid var(--primary)",
                  background: "#f6fbf6",
                }}
              >
                <div className="row-between">
                  <strong>
                    Quote Request Preview — {selectedContact.name} ({selectedContact.service_type})
                  </strong>
                  <button
                    type="button"
                    className="btn btn-ghost"
                    style={{ padding: "2px 8px", fontSize: "0.8rem" }}
                    onClick={() => setSelectedContact(null)}
                  >
                    Close
                  </button>
                </div>
                <p style={{ fontSize: "0.84rem", margin: "6px 0" }}>
                  <strong>Details to share:</strong>{" "}
                  {farmerCase?.commodity || "Tomato"} ({farmerCase?.variety || "Tomato"},{" "}
                  {farmerCase?.grade || "Local"}) — {Number(farmerCase.quantity_kg)} kg
                  → Target market: {best?.display_name || farmerCase?.target_market_id || "KOLAR_APMC"}
                  {best?.target_date ? ` on ${best.target_date}` : ""}
                </p>

                <form onSubmit={handleSubmitQuote} style={{ display: "grid", gap: "8px" }}>
                  <label style={{ display: "flex", alignItems: "center", gap: "8px", fontSize: "0.86rem" }}>
                    <input
                      type="checkbox"
                      checked={shareFarmerPhone}
                      onChange={(e) => setShareFarmerPhone(e.target.checked)}
                    />
                    Include my phone number in this enquiry (optional; redacted otherwise)
                  </label>

                  {shareFarmerPhone && (
                    <input
                      type="tel"
                      value={farmerPhone}
                      onChange={(e) => setFarmerPhone(e.target.value)}
                      placeholder="+91 9XXXXXXXXX"
                    />
                  )}

                  <input
                    type="text"
                    value={quoteNotes}
                    onChange={(e) => setQuoteNotes(e.target.value)}
                    placeholder="Optional note (e.g., morning pickup around 6 AM)"
                  />

                  <label style={{ display: "flex", alignItems: "center", gap: "8px", fontSize: "0.86rem" }}>
                    <input
                      type="checkbox"
                      checked={quoteConsent}
                      onChange={(e) => setQuoteConsent(e.target.checked)}
                    />
                    I explicitly consent to prepare this quote request with {selectedContact.name} (no live booking or payment will be sent).
                  </label>

                  <div>
                    <button
                      type="submit"
                      className="btn btn-primary"
                      disabled={!quoteConsent || quoteState.loading}
                    >
                      {quoteState.loading ? "Recording..." : "Submit Demo Quote Request"}
                    </button>
                  </div>
                </form>

                {quoteState.error && (
                  <div style={{ marginTop: "8px" }}>
                    <WarningBanner variant="danger" title={quoteState.error} />
                  </div>
                )}

                {quoteState.result && (
                  <div
                    className="market-card"
                    style={{ marginTop: "10px", background: "#ffffff", fontSize: "0.85rem" }}
                  >
                    <div className="row-between">
                      <strong>{quoteState.result.status_label}</strong>
                      <span className="badge badge-demo">{quoteState.result.enquiry_id}</span>
                    </div>
                    <div style={{ marginTop: "4px" }}>
                      <strong>Recorded:</strong> {quoteState.result.audit_timestamp} •{" "}
                      <strong>Phone shared:</strong>{" "}
                      {String(quoteState.result.shared_details?.farmer_phone || "redacted")}
                    </div>
                    <div className="muted" style={{ marginTop: "4px" }}>
                      {quoteState.result.disclaimer}
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>

          <div className="market-card" style={{ marginTop: "12px", cursor: "default" }}>
            <strong className="inline-icon-heading">
              <BookmarkIcon size={16} />
              <span>Finish &amp; Save Decision ({`approval_required: ${String(rec.approval_required)}`})</span>
            </strong>
            <p style={{ fontSize: "0.88rem", margin: "6px 0" }}>{rec.farmer_next_action}</p>
            <label style={{ display: "flex", alignItems: "center", gap: "8px", fontSize: "0.9rem" }}>
              <input
                type="checkbox"
                checked={farmerApproved}
                onChange={(e) => setFarmerApproved(e.target.checked)}
              />
              I have reviewed the prices, deductions, and unknowns, and want to finalize.
            </label>

            <div style={{ marginTop: "10px", display: "flex", gap: "8px", flexWrap: "wrap", alignItems: "center" }}>
              <input
                type="text"
                className="input"
                value={decisionNote}
                onChange={(e) => setDecisionNote(e.target.value)}
                placeholder="Optional note (e.g., morning truck confirmed for Bangarpet)..."
                style={{ flex: 1, minWidth: "220px" }}
              />
              <button
                type="button"
                className="btn btn-primary"
                disabled={!farmerApproved || saveState.loading || Boolean(saveState.saved)}
                onClick={handleFinishAndSave}
              >
                {saveState.loading
                  ? "Saving..."
                  : saveState.saved
                    ? `Saved (${saveState.saved.decision_id})`
                    : "Finish & Save Decision"}
              </button>
            </div>

            {saveState.error && (
              <div style={{ marginTop: "8px" }}>
                <WarningBanner variant="danger" title={saveState.error} />
              </div>
            )}

            {saveState.saved && (
              <div className="banner banner-info" style={{ marginTop: "10px", marginBottom: 0 }}>
                <div className="row-between">
                  <span>
                    Saved decision <strong>{saveState.saved.decision_id}</strong> at{" "}
                    {saveState.saved.saved_at}.
                  </span>
                  {onOpenSaved && (
                    <button
                      type="button"
                      className="btn btn-secondary"
                      style={{ minHeight: "34px", padding: "4px 12px", fontSize: "0.84rem" }}
                      onClick={onOpenSaved}
                    >
                      View Saved Decisions →
                    </button>
                  )}
                </div>
              </div>
            )}
          </div>
        </>
      )}

      <div className="grid-2" style={{ marginTop: "14px" }}>
        <button type="button" className="btn btn-ghost" onClick={onBackToCalculation}>
          ← Back to Calculation
        </button>
        <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
          <button
            type="button"
            className="btn btn-secondary"
            style={{ flex: 1 }}
            onClick={onEditInputs}
          >
            Edit Inputs (Step 1)
          </button>
          {onClearForm && (
            <button type="button" className="btn btn-ghost" onClick={onClearForm}>
              Clear Form &amp; Start Fresh
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
