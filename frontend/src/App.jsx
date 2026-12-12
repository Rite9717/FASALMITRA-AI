import React, { useState } from "react";
import { SAMPLE_FARMER_CASE } from "./data/sampleFarmerCase";
import { SUPPORTED_LANGUAGES, TRANSLATIONS } from "./i18n/translations";
import IntakePage from "./pages/IntakePage";
import MarketComparisonPage from "./pages/MarketComparisonPage";
import NetCalculationPage from "./pages/NetCalculationPage";
import RecommendationPage from "./pages/RecommendationPage";
import VoiceAgentPage from "./pages/VoiceAgentPage";
import WelcomePage from "./pages/WelcomePage";

export default function App() {
  const [lang, setLang] = useState("en");
  const [step, setStep] = useState("welcome");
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

  const handleVoiceCompleted = (builtCase) => {
    setFormState(builtCase);
    setConfirmedCase(builtCase);
  };

  const navItems = [
    { id: "welcome", label: `⌂ ${t.steps.welcome}` },
    { id: "voice", label: `🎙️ ${t.steps.voice}` },
    { id: "intake", label: t.steps.intake },
    { id: "markets", label: t.steps.markets },
    { id: "calculation", label: t.steps.calculation },
    { id: "recommendation", label: t.steps.recommendation },
  ];

  return (
    <div className="app-shell">
      <header className="top-bar">
        <button
          type="button"
          className="brand-home-btn"
          onClick={() => setStep("welcome")}
          title={t.steps.welcome}
        >
          <span className="brand-dot" aria-hidden="true">🍅</span>
          <span>
            <h1>{t.appTitle}</h1>
            <p>{t.appSubtitle}</p>
          </span>
        </button>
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

      {step !== "welcome" && (
        <nav className="step-nav step-nav-6" aria-label="Workflow steps">
          {navItems.map((item) => (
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
      )}

      {step === "welcome" && (
        <WelcomePage
          t={t}
          onChooseVoice={() => setStep("voice")}
          onChooseManual={() => setStep("intake")}
        />
      )}

      {step === "voice" && (
        <VoiceAgentPage
          lang={lang}
          t={t}
          onVoiceCompleted={handleVoiceCompleted}
          onGoMarkets={() => setStep("markets")}
          onGoAdvice={() => setStep("recommendation")}
          onGoManual={() => setStep("intake")}
        />
      )}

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
        <NetCalculationPage
          farmerCase={confirmedCase}
          onBackToMarkets={() => setStep("markets")}
          onProceedNext={() => setStep("recommendation")}
        />
      )}

      {step === "recommendation" && (
        <RecommendationPage
          farmerCase={confirmedCase}
          lang={lang}
          onBackToCalculation={() => setStep("calculation")}
          onEditInputs={() => setStep("intake")}
        />
      )}
    </div>
  );
}
