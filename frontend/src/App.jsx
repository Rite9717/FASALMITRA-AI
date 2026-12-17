import React, { useEffect, useState } from "react";
import {
  BookmarkIcon,
  CalculatorIcon,
  ChartBarIcon,
  ChatBubbleIcon,
  CheckShieldIcon,
  ClipboardIcon,
  HomeIcon,
  MicIcon,
} from "./components/Icons";
import {
  createEmptyFarmerCase,
  EMPTY_VOICE_SLOTS,
} from "./data/sampleFarmerCase";
import { SUPPORTED_LANGUAGES, TRANSLATIONS } from "./i18n/translations";
import ChatPage from "./pages/ChatPage";
import IntakePage from "./pages/IntakePage";
import MarketComparisonPage from "./pages/MarketComparisonPage";
import NetCalculationPage from "./pages/NetCalculationPage";
import RecommendationPage from "./pages/RecommendationPage";
import SavedDecisionsPage from "./pages/SavedDecisionsPage";
import VoiceAgentPage, {
  EMPTY_CAPTURED,
  INITIAL_CALL_PROMPT,
} from "./pages/VoiceAgentPage";
import WelcomePage from "./pages/WelcomePage";
import {
  clearAppSession,
  createDefaultVoiceSession,
  createEmptyStepUi,
  loadAppSession,
  saveAppSession,
} from "./utils/sessionStore";

const SESSION_DEFAULTS_CONFIG = {
  lang: "en",
  step: "welcome",
  createEmptyCase: createEmptyFarmerCase,
  emptySlots: EMPTY_VOICE_SLOTS,
  emptyCaptured: EMPTY_CAPTURED,
  initialPromptMap: INITIAL_CALL_PROMPT,
};

export default function App() {
  const [initialSession] = useState(() => loadAppSession(SESSION_DEFAULTS_CONFIG));
  const [lang, setLang] = useState(initialSession.lang);
  const [step, setStep] = useState(initialSession.step);
  const [formState, setFormState] = useState(initialSession.formState);
  const [confirmedCase, setConfirmedCase] = useState(initialSession.confirmedCase);
  const [latestRecommendation, setLatestRecommendation] = useState(
    initialSession.latestRecommendation
  );
  const [voiceSession, setVoiceSession] = useState(initialSession.voiceSession);
  const [stepUi, setStepUi] = useState(initialSession.stepUi);
  const [resetNonce, setResetNonce] = useState(0);

  useEffect(() => {
    saveAppSession({
      lang,
      step,
      formState,
      confirmedCase,
      latestRecommendation,
      voiceSession,
      stepUi,
    });
  }, [lang, step, formState, confirmedCase, latestRecommendation, voiceSession, stepUi]);

  const t = TRANSLATIONS[lang] || TRANSLATIONS.en;

  const updateStepUi = (section, patch) => {
    setStepUi((prev) => ({
      ...prev,
      [section]: {
        ...(prev[section] || {}),
        ...patch,
      },
    }));
  };

  const handleCaseConfirmed = (payload) => {
    setConfirmedCase(payload);
    setLatestRecommendation(null);
    updateStepUi("calculation", { marketCosts: null });
    setStep("markets");
  };

  const handleLiveSyncConfirmed = (payload) => {
    if (!payload) return;
    setConfirmedCase(payload);
    updateStepUi("calculation", { marketCosts: null });
  };

  const handleVoiceCompleted = (builtCase) => {
    if (!builtCase) return;
    setFormState(builtCase);
    setConfirmedCase(builtCase);
    setLatestRecommendation(null);
    updateStepUi("calculation", { marketCosts: null });
  };

  const handleSaveCosts = (updatedCase, marketCostsSnapshot = null) => {
    if (marketCostsSnapshot) {
      updateStepUi("calculation", { marketCosts: marketCostsSnapshot });
    }
    if (!updatedCase) return;
    setConfirmedCase(updatedCase);
    setFormState((prev) => {
      const updatedQuoteMap = new Map(
        (updatedCase.transport_quotes || []).map((q) => [q.market_id, q])
      );
      const mergedQuotes = (prev.transport_quotes || []).map((q) => {
        const uq = updatedQuoteMap.get(q.market_id);
        return uq ? { ...q, amount_rs: uq.amount_rs ?? "", source: uq.source || "unknown" } : q;
      });
      return {
        ...prev,
        isDemoData: false,
        transport_quotes: mergedQuotes,
        handling_fees_known: Boolean(updatedCase.handling_fees_known),
        handling_fees_rs:
          updatedCase.handling_fees_rs !== null && updatedCase.handling_fees_rs !== undefined
            ? String(updatedCase.handling_fees_rs)
            : "",
        loading_unloading_rs:
          updatedCase.loading_unloading_rs !== null &&
          updatedCase.loading_unloading_rs !== undefined
            ? String(updatedCase.loading_unloading_rs)
            : "",
        market_fee_rs:
          updatedCase.market_fee_rs !== null && updatedCase.market_fee_rs !== undefined
            ? String(updatedCase.market_fee_rs)
            : "",
        commission_pct:
          updatedCase.commission_pct !== null && updatedCase.commission_pct !== undefined
            ? String(updatedCase.commission_pct)
            : "",
        other_known_costs_rs:
          updatedCase.other_known_costs_rs !== null &&
          updatedCase.other_known_costs_rs !== undefined
            ? String(updatedCase.other_known_costs_rs)
            : "",
        unknown_costs: Array.isArray(updatedCase.unknown_costs)
          ? updatedCase.unknown_costs
          : prev.unknown_costs,
      };
    });
  };

  const handleClearForm = (targetStep = null) => {
    clearAppSession();
    setFormState(createEmptyFarmerCase());
    setConfirmedCase(null);
    setLatestRecommendation(null);
    setVoiceSession((prev) => ({
      ...createDefaultVoiceSession(
        lang,
        EMPTY_VOICE_SLOTS,
        EMPTY_CAPTURED,
        INITIAL_CALL_PROMPT
      ),
      baselineCapturedAt: prev?.baselineCapturedAt || null,
    }));
    setStepUi(createEmptyStepUi());
    setResetNonce((n) => n + 1);
    if (typeof targetStep === "string" && targetStep) {
      setStep(targetStep);
    }
  };

  const navItems = [
    { id: "welcome", label: t.steps.welcome, Icon: HomeIcon },
    { id: "voice", label: t.steps.voice, Icon: MicIcon },
    { id: "intake", label: t.steps.intake, Icon: ClipboardIcon },
    { id: "markets", label: t.steps.markets, Icon: ChartBarIcon },
    { id: "calculation", label: t.steps.calculation, Icon: CalculatorIcon },
    { id: "recommendation", label: t.steps.recommendation, Icon: CheckShieldIcon },
    { id: "chat", label: "AI Chat", Icon: ChatBubbleIcon },
    { id: "saved", label: "Saved", Icon: BookmarkIcon },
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
          <span className="brand-mark" aria-hidden="true">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
              <circle cx="12" cy="14" r="7" />
              <path d="M12 7V4" />
              <path d="M9 6.5C10.5 7.5 13.5 7.5 15 6.5" />
            </svg>
          </span>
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
        <>
          <nav className="step-nav step-nav-6" aria-label="Workflow steps">
            {navItems.map((item) => {
              const Icon = item.Icon;
              return (
                <button
                  key={item.id}
                  type="button"
                  className={`step-tab ${step === item.id ? "active" : ""}`}
                  onClick={() => setStep(item.id)}
                >
                  <Icon size={14} />
                  <span>{item.label}</span>
                </button>
              );
            })}
          </nav>

          {step !== "saved" && (
            <div className="session-bar">
              <span className="session-bar-status">
                {confirmedCase && Number(confirmedCase.quantity_kg) > 0
                  ? `Session saved: ${Number(confirmedCase.quantity_kg).toLocaleString("en-IN")} kg (${confirmedCase.variety || "Tomato"} / ${confirmedCase.grade || "Local"})${confirmedCase.is_demo_data || formState.isDemoData ? " • Demo Example" : ""}`
                  : formState.quantityValue
                    ? `Draft saved in session (${formState.quantityValue} ${formState.quantityUnit || "kg"}) — navigate freely across steps`
                    : "Session storage active — your entries stay saved while switching steps."}
              </span>
              <button
                type="button"
                className="btn btn-ghost session-clear-btn"
                onClick={() =>
                  handleClearForm(step === "recommendation" ? "intake" : step)
                }
              >
                {t.intake.clearFormBtn}
              </button>
            </div>
          )}
        </>
      )}

      {step === "welcome" && (
        <WelcomePage
          t={t}
          onChooseVoice={() => setStep("voice")}
          onChooseManual={() => setStep("intake")}
          onChooseChat={() => setStep("chat")}
          onChooseSaved={() => setStep("saved")}
        />
      )}

      {step === "voice" && (
        <VoiceAgentPage
          lang={lang}
          onChangeLang={setLang}
          t={t}
          voiceSession={voiceSession}
          setVoiceSession={setVoiceSession}
          onVoiceCompleted={handleVoiceCompleted}
          onClearForm={() => handleClearForm("voice")}
          onGoMarkets={() => setStep("markets")}
          onGoAdvice={() => setStep("recommendation")}
          onGoManual={() => setStep("intake")}
        />
      )}

      {step === "intake" && (
        <IntakePage
          formState={formState}
          setFormState={setFormState}
          hasConfirmedCase={Boolean(confirmedCase)}
          resetNonce={resetNonce}
          onSyncConfirmed={handleLiveSyncConfirmed}
          onConfirmed={handleCaseConfirmed}
          onClearForm={() => handleClearForm("intake")}
          t={t}
        />
      )}

      {step === "markets" && (
        <MarketComparisonPage
          farmerCase={confirmedCase}
          savedUiState={stepUi.markets}
          onUiStateChange={(patch) => updateStepUi("markets", patch)}
          onProceedNext={() => setStep("calculation")}
          onClearForm={() => handleClearForm("intake")}
          t={t}
        />
      )}

      {step === "calculation" && (
        <NetCalculationPage
          farmerCase={confirmedCase}
          savedMarketCosts={stepUi.calculation?.marketCosts}
          onBackToMarkets={() => setStep("markets")}
          onSaveCosts={handleSaveCosts}
          onProceedNext={() => setStep("recommendation")}
          onClearForm={() => handleClearForm("intake")}
          onGoVoice={() => setStep("voice")}
          onGoIntake={() => setStep("intake")}
        />
      )}

      {step === "recommendation" && (
        <RecommendationPage
          farmerCase={confirmedCase}
          lang={lang}
          savedUiState={stepUi.recommendation}
          onUiStateChange={(patch) => updateStepUi("recommendation", patch)}
          onBackToCalculation={() => setStep("calculation")}
          onEditInputs={() => setStep("intake")}
          onClearForm={() => handleClearForm("intake")}
          onGoVoice={() => setStep("voice")}
          onRecommendationLoaded={setLatestRecommendation}
          onOpenChat={() => setStep("chat")}
          onOpenSaved={() => setStep("saved")}
        />
      )}

      {step === "chat" && (
        <ChatPage
          lang={lang}
          farmerCase={confirmedCase}
          recommendation={latestRecommendation}
          hasRecommendation={Boolean(latestRecommendation)}
          onBack={() => setStep(latestRecommendation ? "recommendation" : "welcome")}
        />
      )}

      {step === "saved" && (
        <SavedDecisionsPage
          onStartNew={() => handleClearForm("intake")}
          onOpenChat={() => setStep("chat")}
        />
      )}
    </div>
  );
}
