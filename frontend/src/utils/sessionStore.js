export const SESSION_STORAGE_KEY = "fasalmitra_session_v1";

export function createEmptyStepUi() {
  return {
    markets: {
      varietyFilter: null,
      selectedMarketId: null,
    },
    calculation: {
      marketCosts: null,
    },
    recommendation: {
      waitDays: 1,
      handlingCond: "normal",
      decisionNote: "",
      farmerApproved: false,
    },
  };
}

export function createDefaultVoiceSession(
  lang = "en",
  emptySlots = {},
  emptyCaptured = {},
  initialPromptMap = {}
) {
  return {
    slots: { ...emptySlots },
    captured: { ...emptyCaptured },
    callLang: lang,
    backendSynced: false,
    syncedAdvice: null,
    baselineCapturedAt: null,
    messages: [
      {
        role: "agent",
        text: initialPromptMap[lang] || initialPromptMap.en || "",
      },
    ],
  };
}

export function createFreshAppState({
  lang = "en",
  step = "welcome",
  createEmptyCase,
  emptySlots,
  emptyCaptured,
  initialPromptMap,
}) {
  return {
    lang,
    step,
    formState: createEmptyCase(),
    confirmedCase: null,
    latestRecommendation: null,
    voiceSession: createDefaultVoiceSession(
      lang,
      emptySlots,
      emptyCaptured,
      initialPromptMap
    ),
    stepUi: createEmptyStepUi(),
  };
}

function getSafeStorage(storageOverride) {
  if (storageOverride) return storageOverride;
  try {
    if (typeof window !== "undefined" && window.sessionStorage) {
      return window.sessionStorage;
    }
  } catch {
    return null;
  }
  return null;
}

export function loadAppSession(defaultsConfig, storageOverride = null) {
  const defaults = createFreshAppState(defaultsConfig);
  const storage = getSafeStorage(storageOverride);
  if (!storage) return defaults;

  try {
    const raw = storage.getItem(SESSION_STORAGE_KEY);
    if (!raw) return defaults;
    const parsed = JSON.parse(raw);
    if (!parsed || typeof parsed !== "object") return defaults;

    const validLang = ["en", "kn", "hi"].includes(parsed.lang)
      ? parsed.lang
      : defaults.lang;
    const validSteps = new Set([
      "welcome",
      "voice",
      "intake",
      "markets",
      "calculation",
      "recommendation",
      "chat",
      "saved",
    ]);
    const validStep = validSteps.has(parsed.step) ? parsed.step : defaults.step;

    const baseForm = defaultsConfig.createEmptyCase();
    const mergedForm =
      parsed.formState && typeof parsed.formState === "object"
        ? {
            ...baseForm,
            ...parsed.formState,
            transport_quotes: Array.isArray(parsed.formState.transport_quotes)
              ? parsed.formState.transport_quotes
              : baseForm.transport_quotes,
          }
        : baseForm;

    const defaultVoice = createDefaultVoiceSession(
      validLang,
      defaultsConfig.emptySlots,
      defaultsConfig.emptyCaptured,
      defaultsConfig.initialPromptMap
    );
    const parsedVoice =
      parsed.voiceSession && typeof parsed.voiceSession === "object"
        ? {
            ...defaultVoice,
            ...parsed.voiceSession,
            slots: {
              ...defaultVoice.slots,
              ...(parsed.voiceSession.slots || {}),
            },
            captured: {
              ...defaultVoice.captured,
              ...(parsed.voiceSession.captured || {}),
            },
            messages:
              Array.isArray(parsed.voiceSession.messages) &&
              parsed.voiceSession.messages.length > 0
                ? parsed.voiceSession.messages
                : defaultVoice.messages,
          }
        : defaultVoice;

    const defaultStepUi = createEmptyStepUi();
    const parsedStepUi =
      parsed.stepUi && typeof parsed.stepUi === "object"
        ? {
            markets: {
              ...defaultStepUi.markets,
              ...(parsed.stepUi.markets || {}),
            },
            calculation: {
              ...defaultStepUi.calculation,
              ...(parsed.stepUi.calculation || {}),
            },
            recommendation: {
              ...defaultStepUi.recommendation,
              ...(parsed.stepUi.recommendation || {}),
            },
          }
        : defaultStepUi;

    return {
      lang: validLang,
      step: validStep,
      formState: mergedForm,
      confirmedCase:
        parsed.confirmedCase && typeof parsed.confirmedCase === "object"
          ? parsed.confirmedCase
          : null,
      latestRecommendation:
        parsed.latestRecommendation &&
        typeof parsed.latestRecommendation === "object"
          ? parsed.latestRecommendation
          : null,
      voiceSession: parsedVoice,
      stepUi: parsedStepUi,
    };
  } catch {
    return defaults;
  }
}

export function saveAppSession(state, storageOverride = null) {
  const storage = getSafeStorage(storageOverride);
  if (!storage || !state) return false;
  try {
    storage.setItem(SESSION_STORAGE_KEY, JSON.stringify(state));
    return true;
  } catch {
    return false;
  }
}

export function clearAppSession(storageOverride = null) {
  const storage = getSafeStorage(storageOverride);
  if (!storage) return false;
  try {
    storage.removeItem(SESSION_STORAGE_KEY);
    return true;
  } catch {
    return false;
  }
}
