import React, { useState } from "react";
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

export default function App() {
  const [lang, setLang] = useState("en");
  const [step, setStep] = useState("welcome");
  const [formState, setFormState] = useState(() => createEmptyFarmerCase());
  const [confirmedCase, setConfirmedCase] = useState(null);
  const [latestRecommendation, setLatestRecommendation] = useState(null);
  const [voiceSession, setVoiceSession] = useState(() => ({
    slots: { ...EMPTY_VOICE_SLOTS },
    captured: { ...EMPTY_CAPTURED },
    callLang: "en",
    backendSynced: false,
    syncedAdvice: null,
    messages: [{ role: "agent", text: INITIAL_CALL_PROMPT.en }],
  }));

  const t = TRANSLATIONS[lang] || TRANSLATIONS.en;

  const handleCaseConfirmed = (payload) => {
    setConfirmedCase(payload);
    setStep("markets");
  };

  const handleVoiceCompleted = (builtCase) => {
    if (!builtCase) return;
    setFormState(builtCase);
    setConfirmedCase(builtCase);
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
          onGoVoice={() => setStep("voice")}
          onGoIntake={() => setStep("intake")}
        />
      )}

      {step === "recommendation" && (
        <RecommendationPage
          farmerCase={confirmedCase}
          lang={lang}
          onBackToCalculation={() => setStep("calculation")}
          onEditInputs={() => setStep("intake")}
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
          onStartNew={() => setStep("intake")}
          onOpenChat={() => setStep("chat")}
        />
      )}
    </div>
  );
}
