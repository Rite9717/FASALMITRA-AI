import React, { useEffect, useRef, useState } from "react";
import { Room, RoomEvent, Track } from "livekit-client";
import { MicIcon, RefreshIcon } from "../components/Icons";
import WarningBanner from "../components/WarningBanner";
import {
  CANDIDATE_MARKETS,
  createEmptyFarmerCase,
  EMPTY_VOICE_SLOTS,
  MARKET_DISPLAY_MAP,
} from "../data/sampleFarmerCase";
import {
  endLyzrVoiceSession,
  fetchLatestVoiceSession,
  startLyzrVoiceSession,
} from "../services/api";
import { extractLiveSlotsFromTranscript } from "../utils/voiceSlotParser";

export const INITIAL_CALL_PROMPT = {
  en: "Ready for your live voice call. Click 'Start Live Lyzr Voice Call (In App)' on the right and speak naturally in English, Hindi, Kannada, Telugu, or Tamil — your live conversation and captured details will update automatically here.",
  hi: "लाइव वॉइस कॉल के लिए तैयार। दाईं ओर 'Start Live Lyzr Voice Call (In App)' पर क्लिक करें और अपनी भाषा में बोलें — पूरी बातचीत और जानकारी यहाँ लाइव अपडेट होगी।",
  kn: "ಲೈವ್ ಧ್ವನಿ ಕರೆಗೆ ಸಿದ್ಧವಾಗಿದೆ. ಬಲಭಾಗದಲ್ಲಿರುವ 'Start Live Lyzr Voice Call (In App)' ಬಟನ್ ಕ್ಲಿಕ್ ಮಾಡಿ ಮತ್ತು ನಿಮ್ಮ ಭಾಷೆಯಲ್ಲಿ ಮಾತನಾಡಿ — ಸಂಭಾಷಣೆ ಮತ್ತು ವಿವರಗಳು ಇಲ್ಲಿ ಲೈವ್ ಆಗಿ ನವೀಕರಣಗೊಳ್ಳುತ್ತವೆ.",
};

export const EMPTY_CAPTURED = {
  language: false,
  market_id: false,
  variety: false,
  grade: false,
  quantity_kg: false,
  maturity_stage: false,
  cash_urgency: false,
  storage_available: false,
  transport_cost_rs: false,
  loading_unloading_rs: false,
  market_fee_rs: false,
  commission_pct: false,
  other_known_costs_rs: false,
};

function addDaysISO(baseIso, days) {
  const dt = new Date(`${baseIso}T00:00:00Z`);
  dt.setUTCDate(dt.getUTCDate() + days);
  return dt.toISOString().slice(0, 10);
}

function buildFarmerCaseFromSlots(slots) {
  const baseEmpty = createEmptyFarmerCase();
  const resolvedMarketId = slots.market_id || "KOLAR_APMC";
  const allMarketIds = new Set(CANDIDATE_MARKETS.map((m) => m.market_id));
  const marketList = [...CANDIDATE_MARKETS];
  if (resolvedMarketId && !allMarketIds.has(resolvedMarketId)) {
    marketList.push({
      market_id: resolvedMarketId,
      display_name: MARKET_DISPLAY_MAP[resolvedMarketId] || resolvedMarketId,
    });
  }

  const hasNumeric = (val) => val !== null && val !== undefined && val !== "" && !Number.isNaN(Number(val));
  const hasSpokenTransport = hasNumeric(slots.transport_cost_rs);
  const hasLoading = hasNumeric(slots.loading_unloading_rs);
  const hasMarketFee = hasNumeric(slots.market_fee_rs);
  const hasCommission = hasNumeric(slots.commission_pct);
  const hasOtherCosts = hasNumeric(slots.other_known_costs_rs);

  const quotes = marketList.map((m) => {
    const isTarget = m.market_id === resolvedMarketId;
    const knownAmt = isTarget && hasSpokenTransport ? String(slots.transport_cost_rs) : "";
    return {
      market_id: m.market_id,
      display_name: m.display_name,
      amount_rs: knownAmt,
      source: knownAmt !== "" ? "farmer_quote" : "unknown",
    };
  });

  const urgency = slots.cash_urgency || "tomorrow";
  const sellByOffset = urgency === "today" ? 0 : urgency === "flexible" ? 2 : 1;
  const sellByDate = addDaysISO(baseEmpty.harvest_date, sellByOffset);
  const qty =
    slots.quantity_kg !== null && slots.quantity_kg !== undefined && Number(slots.quantity_kg) > 0
      ? Number(slots.quantity_kg)
      : null;

  const unknownCosts = [];
  if (!hasCommission) unknownCosts.push("commission");
  if (!hasMarketFee) unknownCosts.push("market_fee");
  if (!hasLoading) unknownCosts.push("handling");

  return {
    ...baseEmpty,
    isDemoData: false,
    farmer_alias: "Live Voice Farmer",
    request_id: `voice_${Date.now()}`,
    target_market_id: slots.market_id || "",
    variety: slots.variety || "Tomato",
    grade: slots.grade || "Local",
    quantityValue: qty !== null ? String(qty) : "",
    quantityUnit: "kg",
    quantity_kg: qty,
    maturity_stage: slots.maturity_stage || "unknown",
    sell_by_date: sellByDate,
    cash_urgency: urgency,
    cash_needed_by: urgency === "today" ? baseEmpty.harvest_date : sellByDate,
    storage_available: Boolean(slots.storage_available),
    transport_quotes: quotes,
    spoken_transport_cost_rs: hasSpokenTransport ? String(slots.transport_cost_rs) : "",
    handling_fees_known: hasLoading,
    handling_fees_rs: hasLoading ? String(slots.loading_unloading_rs) : "",
    loading_unloading_rs: hasLoading ? String(slots.loading_unloading_rs) : "",
    market_fee_rs: hasMarketFee ? String(slots.market_fee_rs) : "",
    commission_pct: hasCommission ? String(slots.commission_pct) : "",
    other_known_costs_rs: hasOtherCosts ? String(slots.other_known_costs_rs) : "",
    unknown_costs: unknownCosts,
  };
}

export default function VoiceAgentPage({
  lang = "en",
  t,
  voiceSession,
  setVoiceSession,
  onVoiceCompleted,
  onClearForm,
  onGoMarkets,
  onGoAdvice,
  onGoManual,
}) {
  const v = t.voice;

  const [localSession, setLocalSession] = useState(() => ({
    slots: { ...EMPTY_VOICE_SLOTS },
    captured: { ...EMPTY_CAPTURED },
    callLang: lang,
    backendSynced: false,
    syncedAdvice: null,
    messages: [{ role: "agent", text: INITIAL_CALL_PROMPT[lang] || INITIAL_CALL_PROMPT.en }],
  }));

  const activeSession = voiceSession || localSession;
  const updateSession = setVoiceSession || setLocalSession;
  const { slots, captured, callLang, backendSynced, syncedAdvice, messages } = activeSession;

  const setSlots = (updater) =>
    updateSession((prev) => ({
      ...prev,
      slots: typeof updater === "function" ? updater(prev.slots) : updater,
    }));
  const setCaptured = (updater) =>
    updateSession((prev) => ({
      ...prev,
      captured: typeof updater === "function" ? updater(prev.captured) : updater,
    }));
  const setCallLang = (val) =>
    updateSession((prev) => ({
      ...prev,
      callLang: typeof val === "function" ? val(prev.callLang) : val,
    }));
  const setBackendSynced = (val) =>
    updateSession((prev) => ({
      ...prev,
      backendSynced: typeof val === "function" ? val(prev.backendSynced) : val,
    }));
  const setSyncedAdvice = (val) =>
    updateSession((prev) => ({
      ...prev,
      syncedAdvice: typeof val === "function" ? val(prev.syncedAdvice) : val,
    }));
  const setMessages = (updater) =>
    updateSession((prev) => ({
      ...prev,
      messages: typeof updater === "function" ? updater(prev.messages) : updater,
    }));

  const [lyzrSync, setLyzrSync] = useState({ loading: false, info: null });
  const [liveCall, setLiveCall] = useState({ status: "idle", roomName: null, error: null });
  const [agentJoined, setAgentJoined] = useState(false);

  const roomRef = useRef(null);
  const audioContainerRef = useRef(null);
  const transcriptRef = useRef(null);
  const baselineCapturedAtRef = useRef(activeSession.baselineCapturedAt || null);
  const backendSyncedRef = useRef(backendSynced);
  const agentJoinTimerRef = useRef(null);
  const slotsRef = useRef(slots);
  const capturedRef = useRef(captured);
  const buildTranscriptSig = (msgs) =>
    (msgs || []).map((m) => `${m.role}:${m.text || ""}`).join("\n");
  const lastTranscriptSigRef = useRef(
    messages.length > 1 ? buildTranscriptSig(messages) : ""
  );
  slotsRef.current = slots;
  capturedRef.current = captured;
  backendSyncedRef.current = backendSynced;

  // Auto-scroll live call chat window smoothly as speech transcripts arrive.
  useEffect(() => {
    const el = transcriptRef.current;
    if (el) {
      el.scrollTop = el.scrollHeight;
    }
  }, [messages, syncedAdvice]);

  // Live-extract slots directly from ongoing speech transcripts so the right panel updates in real time.
  // Live-spoken values always take precedence over defaults or omitted backend fields.
  useEffect(() => {
    if (messages.length <= 1) {
      lastTranscriptSigRef.current = "";
      return;
    }
    const sig = buildTranscriptSig(messages);
    if (sig === lastTranscriptSigRef.current) return;
    lastTranscriptSigRef.current = sig;

    const { slots: parsedSlots, captured: parsedCaptured, detectedLang } =
      extractLiveSlotsFromTranscript(messages, EMPTY_VOICE_SLOTS, lang);
    if (!Object.values(parsedCaptured).some(Boolean)) return;

    const mergedSlots = {
      market_id: parsedCaptured.market_id ? parsedSlots.market_id : slotsRef.current.market_id,
      variety: parsedCaptured.variety ? parsedSlots.variety : slotsRef.current.variety,
      grade: parsedCaptured.grade ? parsedSlots.grade : slotsRef.current.grade,
      quantity_kg: parsedCaptured.quantity_kg ? parsedSlots.quantity_kg : slotsRef.current.quantity_kg,
      maturity_stage: parsedCaptured.maturity_stage ? parsedSlots.maturity_stage : slotsRef.current.maturity_stage,
      cash_urgency: parsedCaptured.cash_urgency ? parsedSlots.cash_urgency : slotsRef.current.cash_urgency,
      storage_available: parsedCaptured.storage_available
        ? parsedSlots.storage_available
        : slotsRef.current.storage_available,
      transport_cost_rs: parsedCaptured.transport_cost_rs
        ? parsedSlots.transport_cost_rs
        : slotsRef.current.transport_cost_rs,
      loading_unloading_rs: parsedCaptured.loading_unloading_rs
        ? parsedSlots.loading_unloading_rs
        : slotsRef.current.loading_unloading_rs,
      market_fee_rs: parsedCaptured.market_fee_rs
        ? parsedSlots.market_fee_rs
        : slotsRef.current.market_fee_rs,
      commission_pct: parsedCaptured.commission_pct
        ? parsedSlots.commission_pct
        : slotsRef.current.commission_pct,
      other_known_costs_rs: parsedCaptured.other_known_costs_rs
        ? parsedSlots.other_known_costs_rs
        : slotsRef.current.other_known_costs_rs,
    };
    const mergedCaptured = {
      language: parsedCaptured.language || capturedRef.current.language,
      market_id: parsedCaptured.market_id || capturedRef.current.market_id,
      variety: parsedCaptured.variety || capturedRef.current.variety,
      grade: parsedCaptured.grade || capturedRef.current.grade,
      quantity_kg: parsedCaptured.quantity_kg || capturedRef.current.quantity_kg,
      maturity_stage: parsedCaptured.maturity_stage || capturedRef.current.maturity_stage,
      cash_urgency: parsedCaptured.cash_urgency || capturedRef.current.cash_urgency,
      storage_available: parsedCaptured.storage_available || capturedRef.current.storage_available,
      transport_cost_rs: parsedCaptured.transport_cost_rs || capturedRef.current.transport_cost_rs,
      loading_unloading_rs:
        parsedCaptured.loading_unloading_rs || capturedRef.current.loading_unloading_rs,
      market_fee_rs: parsedCaptured.market_fee_rs || capturedRef.current.market_fee_rs,
      commission_pct: parsedCaptured.commission_pct || capturedRef.current.commission_pct,
      other_known_costs_rs:
        parsedCaptured.other_known_costs_rs || capturedRef.current.other_known_costs_rs,
    };

    updateSession((prev) => ({
      ...prev,
      slots: mergedSlots,
      captured: mergedCaptured,
      callLang: parsedCaptured.language ? detectedLang : prev.callLang,
    }));
    onVoiceCompleted?.(buildFarmerCaseFromSlots(mergedSlots));
  }, [messages, lang]);

  const applyBackendSession = (session, { announceInChat = true } = {}) => {
    if (!session?.parsed_request) return;
    if (
      baselineCapturedAtRef.current &&
      session.captured_at &&
      session.captured_at === baselineCapturedAtRef.current
    ) {
      return;
    }

    const p = session.parsed_request;
    const prevSlots = slotsRef.current;
    const prevCap = capturedRef.current;

    const keepLiveIfUnsetOrDefault = (key, backendVal, defaultVals = []) => {
      if (prevCap[key] && prevSlots[key] !== null && prevSlots[key] !== undefined) {
        if (
          backendVal === null ||
          backendVal === undefined ||
          defaultVals.includes(backendVal)
        ) {
          return prevSlots[key];
        }
      }
      return backendVal;
    };

    const backendQty = p.quantity_kg !== null && p.quantity_kg !== undefined ? Number(p.quantity_kg) : null;
    const resolvedQty = keepLiveIfUnsetOrDefault("quantity_kg", backendQty, [2000]);
    const numOrNull = (val) => (val !== null && val !== undefined && val !== "" ? Number(val) : null);
    const resolvedTransport = keepLiveIfUnsetOrDefault(
      "transport_cost_rs",
      numOrNull(p.transport_cost_rs),
      [null]
    );
    const resolvedLoading = keepLiveIfUnsetOrDefault(
      "loading_unloading_rs",
      numOrNull(p.loading_unloading_rs ?? p.handling_fees_rs),
      [null]
    );
    const resolvedMarketFee = keepLiveIfUnsetOrDefault(
      "market_fee_rs",
      numOrNull(p.market_fee_rs),
      [null]
    );
    const backendCommPct =
      p.commission_pct !== null && p.commission_pct !== undefined && p.commission_pct !== ""
        ? Number(p.commission_pct)
        : p.commission_rate !== null && p.commission_rate !== undefined && p.commission_rate !== ""
          ? Number((Number(p.commission_rate) * 100).toFixed(2))
          : null;
    const resolvedCommissionPct = keepLiveIfUnsetOrDefault("commission_pct", backendCommPct, [null]);
    const resolvedOtherCosts = keepLiveIfUnsetOrDefault(
      "other_known_costs_rs",
      numOrNull(p.other_known_costs_rs),
      [null]
    );

    const syncedSlots = {
      market_id: keepLiveIfUnsetOrDefault("market_id", p.market_id || null, ["KOLAR_APMC"]),
      variety: keepLiveIfUnsetOrDefault("variety", p.variety || null, ["Tomato"]),
      grade: keepLiveIfUnsetOrDefault("grade", p.grade || null, ["Local"]),
      quantity_kg: resolvedQty,
      maturity_stage: keepLiveIfUnsetOrDefault("maturity_stage", p.maturity_stage || null, ["firm_ripe", "unknown"]),
      cash_urgency: keepLiveIfUnsetOrDefault("cash_urgency", p.cash_urgency || null, ["tomorrow"]),
      storage_available: keepLiveIfUnsetOrDefault(
        "storage_available",
        p.storage_available !== undefined ? Boolean(p.storage_available) : null,
        [false]
      ),
      transport_cost_rs: resolvedTransport,
      loading_unloading_rs: resolvedLoading,
      market_fee_rs: resolvedMarketFee,
      commission_pct: resolvedCommissionPct,
      other_known_costs_rs: resolvedOtherCosts,
    };

    const isSet = (val) => val !== null && val !== undefined && val !== "";
    const nextCaptured = {
      language: prevCap.language || Boolean(p.language),
      market_id: prevCap.market_id || Boolean(syncedSlots.market_id),
      variety: prevCap.variety || Boolean(syncedSlots.variety),
      grade: prevCap.grade || Boolean(syncedSlots.grade),
      quantity_kg:
        prevCap.quantity_kg ||
        (syncedSlots.quantity_kg !== null && syncedSlots.quantity_kg !== 2000),
      maturity_stage:
        prevCap.maturity_stage ||
        Boolean(syncedSlots.maturity_stage && syncedSlots.maturity_stage !== "unknown"),
      cash_urgency: prevCap.cash_urgency || Boolean(syncedSlots.cash_urgency),
      storage_available: prevCap.storage_available || syncedSlots.storage_available !== null,
      transport_cost_rs: prevCap.transport_cost_rs || isSet(syncedSlots.transport_cost_rs),
      loading_unloading_rs: prevCap.loading_unloading_rs || isSet(syncedSlots.loading_unloading_rs),
      market_fee_rs: prevCap.market_fee_rs || isSet(syncedSlots.market_fee_rs),
      commission_pct: prevCap.commission_pct || isSet(syncedSlots.commission_pct),
      other_known_costs_rs: prevCap.other_known_costs_rs || isSet(syncedSlots.other_known_costs_rs),
    };

    updateSession((prev) => ({
      ...prev,
      slots: syncedSlots,
      captured: nextCaptured,
      callLang: p.language && !prevCap.language ? p.language : prev.callLang,
      backendSynced: true,
      syncedAdvice: {
        recommended_market: session.recommended_market,
        wait_1_day_risk: session.wait_1_day_risk,
        summary: session.recommendation_summary,
      },
      messages:
        announceInChat && session.recommendation_summary
          ? [
              ...prev.messages,
              {
                role: "agent",
                text: `Synced recommendation (${session.captured_at}): ${session.recommendation_summary}`,
              },
            ]
          : prev.messages,
    }));

    baselineCapturedAtRef.current = session.captured_at || baselineCapturedAtRef.current;
    updateSession((prev) => ({
      ...prev,
      baselineCapturedAt: session.captured_at || prev.baselineCapturedAt || null,
    }));

    const builtCase = buildFarmerCaseFromSlots(syncedSlots);
    onVoiceCompleted?.(builtCase);
    setLyzrSync({
      loading: false,
      info: `Synced ${syncedSlots.quantity_kg || ""} kg @ ${session.recommended_market || MARKET_DISPLAY_MAP[syncedSlots.market_id] || "Kolar APMC"}!`,
    });
  };

  // Poll /api/v1/voice-latest while live call is connected so backend tool calls reflect immediately.
  useEffect(() => {
    if (liveCall.status !== "connected") return undefined;
    const timer = setInterval(async () => {
      try {
        const res = await fetchLatestVoiceSession();
        if (
          res?.has_session &&
          res.session?.captured_at &&
          res.session.captured_at !== baselineCapturedAtRef.current
        ) {
          applyBackendSession(res.session, { announceInChat: false });
        }
      } catch {
        // Ignore transient poll errors during call
      }
    }, 3000);
    return () => clearInterval(timer);
  }, [liveCall.status]);

  const upsertStreamMessage = ({ segmentId, role, text, isFinal }) => {
    const cleaned = (text || "").trim();
    if (!cleaned) return;
    setMessages((prev) => {
      if (!segmentId) {
        return [...prev, { role, text: cleaned, interim: !isFinal }];
      }
      const existingIdx = prev.findIndex((m) => m.segmentId === segmentId);
      if (existingIdx >= 0) {
        const next = [...prev];
        next[existingIdx] = {
          ...next[existingIdx],
          role,
          text: cleaned,
          interim: !isFinal,
        };
        return next;
      }
      return [...prev, { segmentId, role, text: cleaned, interim: !isFinal }];
    });
  };

  const clearAgentJoinTimer = () => {
    if (agentJoinTimerRef.current) {
      clearTimeout(agentJoinTimerRef.current);
      agentJoinTimerRef.current = null;
    }
  };

  const disconnectLiveRoom = async (roomNameToClose) => {
    clearAgentJoinTimer();
    setAgentJoined(false);
    try {
      roomRef.current?.disconnect();
    } catch {
      // Ignore disconnect errors
    }
    roomRef.current = null;
    if (audioContainerRef.current) {
      audioContainerRef.current.innerHTML = "";
    }
    if (roomNameToClose) {
      try {
        await endLyzrVoiceSession(roomNameToClose);
      } catch {
        // Ignore cleanup errors
      }
    }
  };

  const startLiveLyzrCall = async () => {
    if (liveCall.status === "connecting" || liveCall.status === "connected") return;
    clearAgentJoinTimer();
    setAgentJoined(false);
    setLiveCall({ status: "connecting", roomName: null, error: null });
    backendSyncedRef.current = false;
    setBackendSynced(false);
    setSyncedAdvice(null);
    setSlots({ ...EMPTY_VOICE_SLOTS });
    setCaptured({ ...EMPTY_CAPTURED });
    setCallLang(lang);
    setLyzrSync({ loading: false, info: null });

    try {
      try {
        const existing = await fetchLatestVoiceSession();
        const existingTs = existing?.session?.captured_at || null;
        baselineCapturedAtRef.current = existingTs;
        updateSession((prev) => ({ ...prev, baselineCapturedAt: existingTs }));
      } catch {
        baselineCapturedAtRef.current = null;
      }

      const session = await startLyzrVoiceSession({
        userIdentity: `farmer_${lang}_${Date.now()}`,
      });
      if (!session?.livekitUrl || !session?.userToken) {
        throw new Error("Missing LiveKit connection token from Lyzr Voice server.");
      }

      const room = new Room({ adaptiveStream: true, dynacast: true });
      roomRef.current = room;

      const markAgentJoined = () => {
        clearAgentJoinTimer();
        setAgentJoined(true);
        setLiveCall((prev) => ({ ...prev, error: null }));
      };

      room.on(RoomEvent.ParticipantConnected, () => {
        markAgentJoined();
      });

      room.on(RoomEvent.TrackSubscribed, (track) => {
        markAgentJoined();
        if (track.kind === Track.Kind.Audio && audioContainerRef.current) {
          const el = track.attach();
          el.autoplay = true;
          audioContainerRef.current.appendChild(el);
        }
      });

      room.on(RoomEvent.TrackUnsubscribed, (track) => {
        track.detach().forEach((el) => el.remove());
      });

      room.on(RoomEvent.TranscriptionReceived, (segments, participant) => {
        const role = participant?.isLocal ? "user" : "agent";
        for (const seg of segments || []) {
          if (seg?.text?.trim()) {
            upsertStreamMessage({
              segmentId: seg.id ? `${role}_${seg.id}` : null,
              role,
              text: seg.text,
              isFinal: Boolean(seg.final),
            });
          }
        }
      });

      room.on(RoomEvent.ChatMessage, (chatMsg, participant) => {
        if (chatMsg?.message?.trim()) {
          upsertStreamMessage({
            segmentId: chatMsg.id ? `chat_${chatMsg.id}` : null,
            role: participant?.isLocal ? "user" : "agent",
            text: chatMsg.message,
            isFinal: true,
          });
        }
      });

      room.on(RoomEvent.DataReceived, (payload, participant) => {
        try {
          const raw = new TextDecoder().decode(payload);
          const parsed = JSON.parse(raw);
          const msgText = parsed?.text || parsed?.transcript || parsed?.message;
          if (typeof msgText === "string" && msgText.trim()) {
            const role =
              parsed?.role === "user" || participant?.isLocal ? "user" : "agent";
            upsertStreamMessage({
              segmentId: parsed?.id ? `data_${parsed.id}` : null,
              role,
              text: msgText,
              isFinal: parsed?.is_final ?? parsed?.final ?? true,
            });
          }
        } catch {
          // Ignore non-JSON or control data frames
        }
      });

      room.on(RoomEvent.Disconnected, () => {
        clearAgentJoinTimer();
        setAgentJoined(false);
        setLiveCall((prev) => ({ status: "idle", roomName: prev.roomName, error: null }));
        handleSyncLyzrCall({ onlyIfNew: true });
      });

      await room.connect(session.livekitUrl, session.userToken);
      try {
        await room.startAudio();
      } catch {
        // Browser may require a user interaction if autoplay is restricted
      }
      await room.localParticipant.setMicrophoneEnabled(true);

      const remoteAlreadyPresent = room.remoteParticipants?.size > 0;
      if (remoteAlreadyPresent) {
        markAgentJoined();
      } else {
        agentJoinTimerRef.current = setTimeout(() => {
          setLiveCall((prev) =>
            prev.status === "connected"
              ? {
                  ...prev,
                  error:
                    "Lyzr Voice Agent did not join the room within 20s (no remote audio subscriber). Check your Lyzr credits or open the agent in Lyzr Studio and click 'Update'.",
                }
              : prev
          );
        }, 20000);
      }

      setLiveCall({
        status: "connected",
        roomName: session.roomName || null,
        error: null,
      });
      setMessages([
        {
          role: "agent",
          text: remoteAlreadyPresent
            ? "Connected live to FasalMitra Lyzr Voice Agent. Speak directly into your mic — both the chat and captured lot details update live."
            : "Connected to voice room — waiting for Lyzr Voice Agent to join...",
        },
      ]);
    } catch (err) {
      await disconnectLiveRoom(null);
      setLiveCall({
        status: "error",
        roomName: null,
        error: err.message || "Could not start live Lyzr WebRTC call.",
      });
    }
  };

  const endLiveLyzrCall = async () => {
    const activeRoom = liveCall.roomName;
    await disconnectLiveRoom(activeRoom);
    setLiveCall({ status: "idle", roomName: null, error: null });
    await handleSyncLyzrCall({ onlyIfNew: true });
  };

  const handleSyncLyzrCall = async ({ onlyIfNew = true } = {}) => {
    setLyzrSync({ loading: true, info: null });
    try {
      const res = await fetchLatestVoiceSession();
      const isStalePreCallSession =
        onlyIfNew &&
        baselineCapturedAtRef.current &&
        res?.session?.captured_at &&
        res.session.captured_at === baselineCapturedAtRef.current;
      if (!res?.has_session || !res?.session?.parsed_request || isStalePreCallSession) {
        setLyzrSync({
          loading: false,
          info: null,
        });
        return;
      }
      applyBackendSession(res.session, { announceInChat: true });
    } catch (err) {
      setLyzrSync({
        loading: false,
        info: err.message || "Could not check latest Lyzr voice session.",
      });
    }
  };

  useEffect(() => {
    if (liveCall.status === "connected" || liveCall.status === "connecting") {
      return;
    }
    if (messages.length <= 1 && !Object.values(captured).some(Boolean)) {
      setCallLang(lang);
      setMessages([{ role: "agent", text: INITIAL_CALL_PROMPT[lang] || INITIAL_CALL_PROMPT.en }]);
    }
  }, [lang]);

  useEffect(() => {
    return () => {
      clearAgentJoinTimer();
      try {
        roomRef.current?.disconnect();
      } catch {
        // Ignore cleanup errors
      }
    };
  }, []);

  const handleRestart = () => {
    clearAgentJoinTimer();
    setAgentJoined(false);
    backendSyncedRef.current = false;
    setBackendSynced(false);
    setSyncedAdvice(null);
    setSlots({ ...EMPTY_VOICE_SLOTS });
    setCaptured({ ...EMPTY_CAPTURED });
    setCallLang(lang);
    setLyzrSync({ loading: false, info: null });
    setMessages([{ role: "agent", text: INITIAL_CALL_PROMPT[lang] || INITIAL_CALL_PROMPT.en }]);
  };

  const isLiveConnected = liveCall.status === "connected";
  const anyCaptured = Object.values(captured).some(Boolean);
  const renderSlotVal = (isCaptured, formattedValue) => {
    if (!isCaptured) {
      return <span className="muted">{isLiveConnected ? "Waiting..." : "—"}</span>;
    }
    return <strong style={{ color: "var(--primary-dark)" }}>{formattedValue}</strong>;
  };

  return (
    <div className="card voice-card">
      <div className="page-media-banner">
        <img
          src="/images/farmer-phone.jpg"
          alt="Farmer using FasalMitra voice assistant beside tomato crates"
          className="page-media-thumb"
        />
        <div className="row-between" style={{ flex: 1 }}>
          <div>
            <h2 className="inline-icon-heading" style={{ margin: 0 }}>
              <MicIcon size={18} />
              <span>{v.heading}</span>
            </h2>
            <p className="field-help" style={{ marginTop: "2px" }}>
              Speak directly with our multilingual Lyzr Voice Assistant — your live transcript and collected lot details update in real time.
            </p>
          </div>
          <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
            <button type="button" className="btn btn-ghost" onClick={handleRestart}>
              <RefreshIcon size={15} />
              <span>{v.restartBtn}</span>
            </button>
            {onClearForm && (
              <button type="button" className="btn btn-ghost" onClick={onClearForm}>
                {t.intake.clearFormBtn}
              </button>
            )}
          </div>
        </div>
      </div>

      <div className="voice-layout" style={{ marginTop: "12px" }}>
        <div className="voice-chat-pane">
          <div ref={transcriptRef} className="voice-transcript" aria-live="polite">
            {messages.map((m, idx) => (
              <div
                key={m.segmentId || idx}
                className={`chat-bubble ${m.role === "user" ? "chat-user" : "chat-agent"} ${
                  m.interim ? "chat-interim" : ""
                }`}
              >
                <span className="chat-role">
                  {m.role === "user" ? "Farmer" : "FasalMitra AI"}
                  {m.interim ? " • speaking..." : ""}
                </span>
                <div>{m.text}</div>
              </div>
            ))}
          </div>

          {isLiveConnected && (
            <div className="banner banner-info" style={{ marginTop: "4px", marginBottom: "0" }}>
              <span className={`status-dot ${agentJoined ? "status-dot-live" : "status-dot-wait"}`} />
              {agentJoined ? (
                <>
                  Live Lyzr Voice Call active — speak freely; captions &amp; lot details update automatically. Click{" "}
                  <strong>End Live Call &amp; Sync Advice</strong> on the right when done.
                </>
              ) : (
                <>Connected to LiveKit room — waiting for Lyzr Voice Agent to join...</>
              )}
            </div>
          )}

          {liveCall.error && (
            <div style={{ marginTop: "10px" }}>
              <WarningBanner variant="danger" title={liveCall.error} />
            </div>
          )}

          {(syncedAdvice || anyCaptured) && (
            <div className="voice-result-actions">
              {syncedAdvice && (
                <div className="banner banner-info">
                  <strong>{v.adviceReadyTitle}:</strong>{" "}
                  {syncedAdvice.recommended_market || MARKET_DISPLAY_MAP[slots.market_id]}
                  {syncedAdvice.wait_1_day_risk
                    ? ` • Wait-1-Day Risk: ${syncedAdvice.wait_1_day_risk.toUpperCase()}`
                    : ""}
                </div>
              )}
              <div className="grid-2">
                <button type="button" className="btn btn-primary" onClick={onGoMarkets}>
                  {v.goMarketsBtn}
                </button>
                <button type="button" className="btn btn-secondary" onClick={onGoAdvice}>
                  {v.goAdviceBtn}
                </button>
              </div>
              <button
                type="button"
                className="btn btn-ghost"
                style={{ width: "100%", marginTop: "8px" }}
                onClick={onGoManual}
              >
                {v.editFormBtn}
              </button>
            </div>
          )}
        </div>

        <aside className="voice-slots-pane">
          <div className="row-between">
            <strong>{v.collectingLabel}</strong>
            {isLiveConnected && <span className="badge badge-recent">LIVE</span>}
          </div>
          <ul className="slot-list">
            <li>
              <span>Language</span>
              {renderSlotVal(captured.language, callLang.toUpperCase())}
            </li>
            <li>
              <span>Mandi</span>
              {renderSlotVal(captured.market_id, MARKET_DISPLAY_MAP[slots.market_id] || slots.market_id)}
            </li>
            <li>
              <span>Variety / Grade</span>
              {renderSlotVal(
                captured.variety || captured.grade,
                `${slots.variety || "Tomato"} (${slots.grade || "Local"})`
              )}
            </li>
            <li>
              <span>Quantity</span>
              {renderSlotVal(captured.quantity_kg, slots.quantity_kg ? `${slots.quantity_kg} kg` : "—")}
            </li>
            <li>
              <span>Maturity</span>
              {renderSlotVal(captured.maturity_stage, (slots.maturity_stage || "").replace("_", " "))}
            </li>
            <li>
              <span>Cash Urgency</span>
              {renderSlotVal(captured.cash_urgency, slots.cash_urgency || "—")}
            </li>
            <li>
              <span>Storage</span>
              {renderSlotVal(captured.storage_available, slots.storage_available ? "Available" : "None")}
            </li>
            <li>
              <span>Transport</span>
              {renderSlotVal(
                captured.transport_cost_rs,
                slots.transport_cost_rs !== null && slots.transport_cost_rs !== undefined
                  ? `₹${slots.transport_cost_rs}`
                  : "Unknown"
              )}
            </li>
            <li>
              <span>Loading / Handling</span>
              {renderSlotVal(
                captured.loading_unloading_rs,
                slots.loading_unloading_rs !== null && slots.loading_unloading_rs !== undefined
                  ? `₹${slots.loading_unloading_rs}`
                  : "Unknown"
              )}
            </li>
            <li>
              <span>Market Fee</span>
              {renderSlotVal(
                captured.market_fee_rs,
                slots.market_fee_rs !== null && slots.market_fee_rs !== undefined
                  ? `₹${slots.market_fee_rs}`
                  : "Unknown"
              )}
            </li>
            <li>
              <span>Commission</span>
              {renderSlotVal(
                captured.commission_pct,
                slots.commission_pct !== null && slots.commission_pct !== undefined
                  ? `${slots.commission_pct}%`
                  : "Unknown"
              )}
            </li>
            <li>
              <span>Other Charges</span>
              {renderSlotVal(
                captured.other_known_costs_rs,
                slots.other_known_costs_rs !== null && slots.other_known_costs_rs !== undefined
                  ? `₹${slots.other_known_costs_rs}`
                  : "Unknown"
              )}
            </li>
          </ul>

          <div className="lyzr-note-box">
            <div
              ref={audioContainerRef}
              style={{
                position: "absolute",
                width: 0,
                height: 0,
                overflow: "hidden",
                opacity: 0,
                pointerEvents: "none",
              }}
            />
            <strong>Lyzr Voice Agent Linked (Live WebRTC)</strong>
            <p style={{ marginBottom: "8px" }}>
              ID: <code>6b1c0e18493709a478c8910f</code> • Status:{" "}
              <strong>
                <span
                  className={`status-dot ${
                    liveCall.status === "connected"
                      ? agentJoined
                        ? "status-dot-live"
                        : "status-dot-wait"
                      : liveCall.status === "connecting"
                        ? "status-dot-wait"
                        : "status-dot-idle"
                  }`}
                />
                {liveCall.status === "connected"
                  ? agentJoined
                    ? "Live Call Connected"
                    : "Waiting for Agent..."
                  : liveCall.status === "connecting"
                    ? "Connecting..."
                    : "Ready"}
              </strong>
            </p>
            <div style={{ display: "grid", gap: "6px" }}>
              {liveCall.status === "connected" ? (
                <button
                  type="button"
                  className="mic-btn listening"
                  style={{ minHeight: "40px", padding: "8px 12px", fontSize: "0.86rem", width: "100%" }}
                  onClick={endLiveLyzrCall}
                >
                  End Live Call &amp; Sync Advice
                </button>
              ) : (
                <button
                  type="button"
                  className="btn btn-primary"
                  style={{ minHeight: "40px", padding: "8px 12px", fontSize: "0.86rem" }}
                  onClick={startLiveLyzrCall}
                  disabled={liveCall.status === "connecting"}
                >
                  {liveCall.status === "connecting"
                    ? "Connecting Audio..."
                    : "Start Live Lyzr Voice Call (In App)"}
                </button>
              )}
            </div>
            {lyzrSync.info && (
              <p style={{ marginTop: "6px", color: "var(--primary-dark)", fontWeight: 600 }}>
                {lyzrSync.info}
              </p>
            )}
          </div>

          <button
            type="button"
            className="btn btn-ghost"
            style={{ width: "100%", marginTop: "10px" }}
            onClick={onGoManual}
          >
            {v.skipManualBtn}
          </button>
        </aside>
      </div>
    </div>
  );
}
