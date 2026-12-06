import React, { useState } from "react";
import WarningBanner from "./components/WarningBanner";
import { SAMPLE_FARMER_CASE } from "./data/sampleFarmerCase";
import { SUPPORTED_LANGUAGES, TRANSLATIONS } from "./i18n/translations";
import IntakePage from "./pages/IntakePage";
import MarketComparisonPage from "./pages/MarketComparisonPage";

export default function App() {
  const [lang, setLang] = useState("en");
  const [step, setStep] = useState("intake");
  const [formState, setFormState] = useState({ ...SAMPLE_FARMER_CASE });
  const [confirmedCase, setConfirmedCase] = useState({
    ...SAMPLE_FARMER_CASE,
    quantity_kg: 2000,
  });

  const t = TRANSLATIONS[lang] || TRANSLATIONS.en;

  const handleCaseConfirmed = (payload) => {
    setConfirmedCase(payload);
    setStep("markets");
  };

  return (
    <div className="app-shell">
      <header className="top-bar">
        <div>
          <h1>{t.appTitle}</h1>
          <p>{t.appSubtitle}</p>
        </div>
        <div className="lang-switcher" role="group" aria-label={t.languageLabel}>
          {SUPPORTED_LANGUAGES.map((item) => (
            <button
              key={item.code}
              type="button"
              className={`lang-btn ${lang === item.code ? "active" : ""}`}
              onClick={() => setLang(item.code)}
            >
              {item.label}
            </button>
          ))}
        </div>
      </header>

      <nav className="step-nav" aria-label="Workflow steps">
        {[
          { id: "intake", label: t.steps.intake },
          { id: "markets", label: t.steps.markets },
          { id: "calculation", label: t.steps.calculation },
          { id: "recommendation", label: t.steps.recommendation },
        ].map((item) => (
          <button
            key={item.id}
            type="button"
            className={`step-tab ${step === item.id ? "active" : ""}`}
            onClick={() => setStep(item.id)}
          >
            {item.label}
          </button>
        ))}
      </nav>

      {step === "intake" && (
        <IntakePage
          formState={formState}
          setFormState={setFormState}
          onConfirmed={handleCaseConfirmed}
          t={t}
        />
      )}

      {step === "markets" && (
        <MarketComparisonPage
          farmerCase={confirmedCase}
          onProceedNext={() => setStep("calculation")}
          t={t}
        />
      )}

      {step === "calculation" && (
        <div className="card">
          <div className="row-between">
            <h2 style={{ margin: 0 }}>{t.wireframe.calcTitle}</h2>
            <span className="badge badge-demo">WIREFRAME PREVIEW</span>
          </div>
          <WarningBanner variant="info" title={t.wireframe.calcNote} />
          <table>
            <thead>
              <tr>
                <th>Cost Line Item</th>
                <th>Source / Status</th>
                <th>Amount</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td>Quantity</td>
                <td>Farmer confirmed</td>
                <td>{confirmedCase.quantity_kg.toLocaleString()} kg</td>
              </tr>
              <tr>
                <td>Transport quotes</td>
                <td>{confirmedCase.is_demo_data ? "Synthetic demo quote" : "Farmer quote"}</td>
                <td>
                  {confirmedCase.transport_quotes?.length > 0
                    ? `${confirmedCase.transport_quotes.length} markets entered`
                    : "Unknown"}
                </td>
              </tr>
              <tr>
                <td>Commission &amp; market fees</td>
                <td>Explicit unknown check</td>
                <td>
                  {confirmedCase.unknown_costs?.includes("commission")
                    ? "Not verified (not set to ₹0)"
                    : "Entered"}
                </td>
              </tr>
              <tr>
                <td>Net realisation (₹ &amp; ₹/kg)</td>
                <td>Day 6 backend service</td>
                <td>Pending Day 6 calculation</td>
              </tr>
            </tbody>
          </table>
          <div className="grid-2" style={{ marginTop: "12px" }}>
            <button type="button" className="btn btn-ghost" onClick={() => setStep("markets")}>
              {t.wireframe.backToMarkets}
            </button>
            <button type="button" className="btn btn-primary" onClick={() => setStep("recommendation")}>
              Next: Recommendation Preview →
            </button>
          </div>
        </div>
      )}

      {step === "recommendation" && (
        <div className="card">
          <div className="row-between">
            <h2 style={{ margin: 0 }}>{t.wireframe.recTitle}</h2>
            <span className="badge badge-demo">WIREFRAME PREVIEW</span>
          </div>
          <WarningBanner variant="info" title={t.wireframe.recNote} />
          <table>
            <tbody>
              <tr>
                <th>Recommended Action</th>
                <td>Computed in Day 10–11 from net return + constraints</td>
              </tr>
              <tr>
                <th>Forecast Status</th>
                <td>Will show ML accepted / baseline only / forecast unavailable</td>
              </tr>
              <tr>
                <th>Perishability Risk</th>
                <td>
                  Maturity: {confirmedCase.maturity_stage} • Storage:{" "}
                  {confirmedCase.storage_available ? "Declared" : "None"} (NHB rules in Day 9)
                </td>
              </tr>
              <tr>
                <th>Farmer Approval</th>
                <td>
                  <code>approval_required: true</code> — explicit confirmation before any enquiry
                </td>
              </tr>
            </tbody>
          </table>
          <div className="grid-2" style={{ marginTop: "12px" }}>
            <button type="button" className="btn btn-ghost" onClick={() => setStep("calculation")}>
              ← Back to Calculation
            </button>
            <button type="button" className="btn btn-secondary" onClick={() => setStep("intake")}>
              Start Over / Edit Inputs
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
