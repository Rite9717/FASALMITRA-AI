import React, { useEffect, useMemo, useRef, useState } from "react";
import { Room, RoomEvent, Track } from "livekit-client";
import WarningBanner from "../components/WarningBanner";
import { CANDIDATE_MARKETS, SAMPLE_FARMER_CASE } from "../data/sampleFarmerCase";
import {
  endLyzrVoiceSession,
  fetchLatestVoiceSession,
  postVoiceWebhook,
  startLyzrVoiceSession,
} from "../services/api";

const DEFAULT_LYZR_VOICE_URL =
  import.meta.env.VITE_LYZR_VOICE_URL ||
  "https://studio.lyzr.ai/voice-new-create/6b1c0e18493709a478c8910f?tab=playground";

const VOICE_QUESTIONS = [
  {
    key: "market_id",
    prompts: {
      en: "Namaskara! Which mandi near Kolar are you planning to sell at today?",
      hi: "नमस्ते! आज आप कोलार के पास किस मंडी में अपने टमाटर बेचने की सोच रहे हैं?",
      kn: "ನಮಸ್ಕಾರ! ಇಂದು ನೀವು ಕೋಲಾರ ಸಮೀಪದ ಯಾವ ಮಂಡಿಯಲ್ಲಿ ಟೊಮೆಟೊ ಮಾರಲು ಬಯಸುತ್ತೀರಿ?",
    },
    chips: [
      { label: "Kolar APMC", value: "Kolar" },
      { label: "Bangarpet APMC", value: "Bangarpet" },
      { label: "Srinivasapur APMC", value: "Srinivasapur" },
      { label: "Mulbagal APMC", value: "Mulbagal" },
    ],
  },
  {
    key: "variety_grade",
    prompts: {
      en: "Are your tomatoes Local or Hybrid, and what is the grade?",
      hi: "आपके टमाटर देसी/लोकल हैं या हाइब्रिड, और इनकी क्वालिटी या साइज़ कैसी है — छोटा, मीडियम, या बड़ा?",
      kn: "ನಿಮ್ಮ ಟೊಮೆಟೊ ಲೋಕಲ್ ಅಥವಾ ಹೈಬ್ರಿಡ್, ಮತ್ತು ಗ್ರೇಡ್ ಯಾವುದು?",
    },
    chips: [
      { label: "Local (Tomato)", value: "Local" },
      { label: "Hybrid (FAQ)", value: "Hybrid FAQ" },
      { label: "Tomato (FAQ)", value: "Tomato FAQ" },
    ],
  },
  {
    key: "quantity_kg",
    prompts: {
      en: "Roughly how many kg or crates do you have ready to sell?",
      hi: "आपके पास बेचने के लिए लगभग कितने किलो, क्विंटल या क्रेट टमाटर हैं?",
      kn: "ಮಾರಾಟಕ್ಕೆ ಸುಮಾರು ಎಷ್ಟು ಕೆ.ಜಿ ಅಥವಾ ಕ್ವಿಂಟಾಲ್ ಟೊಮೆಟೊ ಇದೆ?",
    },
    chips: [
      { label: "500 kg (20 crates)", value: "500 kg" },
      { label: "1000 kg (10 qtl)", value: "1000 kg" },
      { label: "2000 kg (20 qtl)", value: "2000 kg" },
      { label: "3000 kg (30 qtl)", value: "3000 kg" },
    ],
  },
  {
    key: "maturity_stage",
    prompts: {
      en: "How ripe are the tomatoes right now — mature green, turning, firm ripe, or overripe?",
      hi: "आपके टमाटर की स्थिति अभी कैसी है — क्या वे अभी कच्चे/हरे हैं, हल्के लाल हो रहे हैं, पक्के और सख्त हैं, या ज़्यादा नरम हो गए हैं?",
      kn: "ಟೊಮೆಟೊ ಎಷ್ಟು ಹಣ್ಣಾಗಿದೆ — ಹಸಿರು-ಪಕ್ವ, ತಿಳಿ ಕೆಂಪು, ಗಟ್ಟಿ ಹಣ್ಣು, ಅಥವಾ ಹೆಚ್ಚು ಹಣ್ಣಾಗಿದೆ?",
    },
    chips: [
      { label: "Mature-Green", value: "mature_green" },
      { label: "Turning", value: "turning" },
      { label: "Firm-Ripe", value: "firm_ripe" },
      { label: "Overripe", value: "overripe" },
    ],
  },
  {
    key: "urgency_storage",
    prompts: {
      en: "Do you need cash today or can you wait till tomorrow, and do you have cool storage?",
      hi: "क्या आपको आज ही बेचना है या कल-परसों तक रुक सकते हैं, और क्या आपके पास ठंडी या छाँव वाली जगह है?",
      kn: "ನಿಮಗೆ ಇಂದೇ ಹಣ ಬೇಕೇ ಅಥವಾ ನಾಳೆ ತನಕ ಕಾಯಬಹುದೇ, ಮತ್ತು ತಂಪಾದ ಸಂಗ್ರಹಣೆ ಇದೆಯೇ?",
    },
    chips: [
      { label: "Sell Today • No Storage", value: "today no storage" },
      { label: "Tomorrow • No Storage", value: "tomorrow no storage" },
      { label: "Flexible • Have Cool Storage", value: "flexible storage yes" },
    ],
  },
  {
    key: "transport_cost_rs",
    prompts: {
      en: "What is your estimated transport cost to the mandi (₹), or say unknown?",
      hi: "मंडी ले जाने में गाड़ी/किराया का खर्च लगभग कितना आ जाएगा (₹), या अगर अभी नहीं पता तो 'नहीं पता' बता दें?",
      kn: "ಮಂಡಿಗೆ ಸಾಗಣೆ ವೆಚ್ಚ ಸುಮಾರು ಎಷ್ಟು (₹), ಅಥವಾ ತಿಳಿದಿಲ್ಲ ಎಂದು ಹೇಳಿ?",
    },
    chips: [
      { label: "₹250", value: "250" },
      { label: "₹650", value: "650" },
      { label: "₹1000", value: "1000" },
      { label: "Unknown", value: "unknown" },
    ],
  },
];

const MARKET_DISPLAY_MAP = {
  KOLAR_APMC: "Kolar APMC",
  BANGARPET_APMC: "Bangarpet APMC",
  SRINIVASAPUR_APMC: "Srinivasapur APMC",
  MULBAGAL_APMC: "Mulbagal APMC",
};

function parseAnswerForStep(stepKey, rawText) {
  const txt = (rawText || "").trim();
  const lower = txt.toLowerCase();

  if (stepKey === "market_id") {
    if (lower.includes("bangar") || lower.includes("बंगार") || lower.includes("ಬಂಗಾರ")) {
      return { market_id: "BANGARPET_APMC" };
    }
    if (lower.includes("srinivas") || lower.includes("श्रीनिवास") || lower.includes("ಶ್ರೀನಿವಾಸ")) {
      return { market_id: "SRINIVASAPUR_APMC" };
    }
    if (lower.includes("mulbag") || lower.includes("मुलबाग") || lower.includes("ಮುಳಬಾಗಿ")) {
      return { market_id: "MULBAGAL_APMC" };
    }
    return { market_id: "KOLAR_APMC" };
  }

  if (stepKey === "variety_grade") {
    const isHybrid = lower.includes("hybrid") || lower.includes("हाइब्रिड") || lower.includes("ಹೈಬ್ರಿಡ್");
    const isFaq = lower.includes("faq") || lower.includes("first");
    return {
      variety: isHybrid ? "Hybrid" : "Tomato",
      grade: isFaq ? "FAQ" : "Local",
    };
  }

  if (stepKey === "quantity_kg") {
    const numMatch = txt.replace(/,/g, "").match(/(\d+(?:\.\d+)?)/);
    let qty = numMatch ? Number(numMatch[1]) : 2000;
    if (lower.includes("quintal") || lower.includes("qtl") || lower.includes("क्विंटल") || lower.includes("ಕ್ವಿಂಟಾಲ್")) {
      qty = qty * 100;
    } else if (lower.includes("crate") || lower.includes("क्रेट") || lower.includes("ಕ್ರೇಟ್")) {
      qty = qty * 25;
    } else if (lower.includes("ton")) {
      qty = qty * 1000;
    }
    if (!Number.isFinite(qty) || qty <= 0) qty = 2000;
    return { quantity_kg: Math.round(qty) };
  }

  if (stepKey === "maturity_stage") {
    if (lower.includes("green") || lower.includes("हर") || lower.includes("ಹಸಿರು")) {
      return { maturity_stage: "mature_green" };
    }
    if (lower.includes("turn") || lower.includes("पलट") || lower.includes("ತಿಳಿ")) {
      return { maturity_stage: "turning" };
    }
    if (lower.includes("over") || lower.includes("ज़्यादा") || lower.includes("अधिक") || lower.includes("ಹೆಚ್ಚು")) {
      return { maturity_stage: "overripe" };
    }
    return { maturity_stage: "firm_ripe" };
  }

  if (stepKey === "urgency_storage") {
    const hasStorage =
      lower.includes("storage yes") ||
      lower.includes("yes") ||
      lower.includes("available") ||
      lower.includes("cold") ||
      lower.includes("हाँ") ||
      lower.includes("ಹೌದು");
    const noStorageExplicit =
      lower.includes("no storage") ||
      lower.includes("नहीं") ||
      lower.includes("ಇಲ್ಲ");
    let cashUrgency = "tomorrow";
    if (lower.includes("today") || lower.includes("आज") || lower.includes("ಇಂದೇ") || lower.includes("ಇಂದು")) {
      cashUrgency = "today";
    } else if (lower.includes("flex") || lower.includes("wait") || lower.includes("रुक") || lower.includes("ಕಾಯ")) {
      cashUrgency = "flexible";
    }
    return {
      cash_urgency: cashUrgency,
      storage_available: noStorageExplicit ? false : hasStorage,
    };
  }

  if (stepKey === "transport_cost_rs") {
    if (lower.includes("unknown") || lower.includes("अज्ञात") || lower.includes("नहीं पता") || lower.includes("ತಿಳಿದಿಲ್ಲ")) {
      return { transport_cost_rs: null };
    }
    const numMatch = txt.replace(/,/g, "").match(/(\d+(?:\.\d+)?)/);
    return { transport_cost_rs: numMatch ? Number(numMatch[1]) : null };
  }

  return {};
}

function buildFarmerCaseFromSlots(slots) {
  const quotes = CANDIDATE_MARKETS.map((m) => {
    const isTarget = m.market_id === slots.market_id;
    const knownAmt =
      isTarget && slots.transport_cost_rs !== null && slots.transport_cost_rs !== undefined
        ? String(slots.transport_cost_rs)
        : "";
    return {
      market_id: m.market_id,
      display_name: m.display_name,
      amount_rs: knownAmt,
      source: knownAmt !== "" ? "farmer_quote" : "unknown",
    };
  });

  return {
    ...SAMPLE_FARMER_CASE,
    isDemoData: false,
    farmer_alias: "Voice Intake Farmer",
    request_id: `voice_${Date.now()}`,
    target_market_id: slots.market_id,
    variety: slots.variety || "Tomato",
    grade: slots.grade || "Local",
    quantityValue: slots.quantity_kg || 2000,
    quantityUnit: "kg",
    quantity_kg: slots.quantity_kg || 2000,
    maturity_stage: slots.maturity_stage || "firm_ripe",
    harvest_date: "",
    sell_by_date: "",
    cash_urgency: slots.cash_urgency || "tomorrow",
    cash_needed_by: "",
    storage_available: Boolean(slots.storage_available),
    transport_quotes: quotes,
    handling_fees_known: false,
    handling_fees_rs: "",
    unknown_costs: ["commission", "market_fee"],
  };
}

export default function VoiceAgentPage({
  lang = "en",
  t,
  onVoiceCompleted,
  onGoMarkets,
  onGoAdvice,
  onGoManual,
}) {
  const v = t.voice;
  const SpeechRec = useMemo(
    () => (typeof window !== "undefined" ? window.SpeechRecognition || window.webkitSpeechRecognition : null),
    []
  );

  const [stepIdx, setStepIdx] = useState(0);
  const [speakerOn, setSpeakerOn] = useState(true);
  const [listening, setListening] = useState(false);
  const [textInput, setTextInput] = useState("");
  const [slots, setSlots] = useState({
    market_id: "KOLAR_APMC",
    variety: "Tomato",
    grade: "Local",
    quantity_kg: 2000,
    maturity_stage: "firm_ripe",
    cash_urgency: "tomorrow",
    storage_available: false,
    transport_cost_rs: null,
  });
  const [messages, setMessages] = useState(() => [
    {
      role: "agent",
      text: VOICE_QUESTIONS[0].prompts[lang] || VOICE_QUESTIONS[0].prompts.en,
    },
  ]);
  const [webhookState, setWebhookState] = useState({ loading: false, error: null, data: null });
  const [lyzrSync, setLyzrSync] = useState({ loading: false, info: null });
  const [liveCall, setLiveCall] = useState({ status: "idle", roomName: null, error: null });
  const recognitionRef = useRef(null);
  const roomRef = useRef(null);
  const audioContainerRef = useRef(null);
  const seenSegmentsRef = useRef(new Set());

  const disconnectLiveRoom = async (roomNameToClose) => {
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
    setLiveCall({ status: "connecting", roomName: null, error: null });
    seenSegmentsRef.current = new Set();
    try {
      const session = await startLyzrVoiceSession({
        userIdentity: `farmer_${lang}_${Date.now()}`,
      });
      if (!session?.livekitUrl || !session?.userToken) {
        throw new Error("Missing LiveKit connection token from Lyzr Voice server.");
      }

      const room = new Room({ adaptiveStream: true, dynacast: true });
      roomRef.current = room;

      room.on(RoomEvent.TrackSubscribed, (track) => {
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
        const finals = [];
        for (const seg of segments || []) {
          if (seg?.final && seg.text?.trim() && !seenSegmentsRef.current.has(seg.id)) {
            seenSegmentsRef.current.add(seg.id);
            finals.push({
              role: participant?.isLocal ? "user" : "agent",
              text: seg.text.trim(),
            });
          }
        }
        if (finals.length > 0) {
          setMessages((prev) => [...prev, ...finals]);
        }
      });

      room.on(RoomEvent.Disconnected, () => {
        setLiveCall((prev) => ({ status: "idle", roomName: prev.roomName, error: null }));
        handleSyncLyzrCall();
      });

      await room.connect(session.livekitUrl, session.userToken);
      await room.localParticipant.setMicrophoneEnabled(true);

      setLiveCall({
        status: "connected",
        roomName: session.roomName || null,
        error: null,
      });
      setMessages((prev) => [
        ...prev,
        {
          role: "agent",
          text: "Connected live to FasalMitra Lyzr Voice Agent (AssemblyAI + ElevenLabs). Start speaking now!",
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
    await handleSyncLyzrCall();
  };

  const handleSyncLyzrCall = async () => {
    setLyzrSync({ loading: true, info: null });
    try {
      const res = await fetchLatestVoiceSession();
      if (!res?.has_session || !res?.session?.parsed_request) {
        setLyzrSync({
          loading: false,
          info: "No live Lyzr call captured yet. Start a call in Lyzr Studio (with ngrok running), then click Sync.",
        });
        return;
      }
      const p = res.session.parsed_request;
      const syncedSlots = {
        market_id: p.market_id || "KOLAR_APMC",
        variety: p.variety || "Tomato",
        grade: p.grade || "Local",
        quantity_kg: Number(p.quantity_kg || 2000),
        maturity_stage: p.maturity_stage || "firm_ripe",
        cash_urgency: p.cash_urgency || "tomorrow",
        storage_available: Boolean(p.storage_available),
        transport_cost_rs:
          p.transport_cost_rs !== null && p.transport_cost_rs !== undefined
            ? Number(p.transport_cost_rs)
            : null,
      };
      setSlots(syncedSlots);
      const builtCase = buildFarmerCaseFromSlots(syncedSlots);
      onVoiceCompleted(builtCase);
      setStepIdx(VOICE_QUESTIONS.length);
      setWebhookState({
        loading: false,
        error: null,
        data: {
          voice_reply: res.session.recommendation_summary,
          recommendation: {
            recommended_option: { display_name: res.session.recommended_market },
            perishability_wait_1_day: { risk_band: res.session.wait_1_day_risk },
          },
        },
      });
      setMessages((prev) => [
        ...prev,
        {
          role: "agent",
          text: `Synced from Lyzr Voice (${res.session.captured_at}): ${res.session.recommendation_summary}`,
        },
      ]);
      setLyzrSync({
        loading: false,
        info: `Synced ${syncedSlots.quantity_kg} kg @ ${res.session.recommended_market || syncedSlots.market_id}!`,
      });
    } catch (err) {
      setLyzrSync({
        loading: false,
        info: err.message || "Could not check latest Lyzr voice session.",
      });
    }
  };

  const speakText = (text) => {
    if (!speakerOn || typeof window === "undefined" || !("speechSynthesis" in window)) return;
    try {
      window.speechSynthesis.cancel();
      const utter = new SpeechSynthesisUtterance(text);
      utter.lang = lang === "kn" ? "kn-IN" : lang === "hi" ? "hi-IN" : "en-IN";
      utter.rate = 0.96;
      window.speechSynthesis.speak(utter);
    } catch {
      // Ignore browser TTS restriction errors
    }
  };

  useEffect(() => {
    const q = VOICE_QUESTIONS[0];
    const prompt = q.prompts[lang] || q.prompts.en;
    setStepIdx(0);
    setWebhookState({ loading: false, error: null, data: null });
    setMessages([{ role: "agent", text: prompt }]);
  }, [lang]);

  useEffect(() => {
    return () => {
      try {
        recognitionRef.current?.stop();
        window.speechSynthesis?.cancel();
        roomRef.current?.disconnect();
      } catch {
        // Ignore cleanup errors
      }
    };
  }, []);

  const submitFinalVoice = async (finalSlots) => {
    setWebhookState({ loading: true, error: null, data: null });
    const builtCase = buildFarmerCaseFromSlots(finalSlots);
    try {
      const res = await postVoiceWebhook({
        collected_data: {
          market_id: finalSlots.market_id,
          variety: finalSlots.variety,
          grade: finalSlots.grade,
          quantity_kg: finalSlots.quantity_kg,
          maturity_stage: finalSlots.maturity_stage,
          cash_urgency: finalSlots.cash_urgency,
          storage_available: finalSlots.storage_available,
          transport_cost_rs: finalSlots.transport_cost_rs,
          language: lang,
        },
      });
      setWebhookState({ loading: false, error: null, data: res });
      onVoiceCompleted(builtCase);
      const replyText = res.voice_reply || res.recommendation?.summary || "";
      if (replyText) {
        setMessages((prev) => [...prev, { role: "agent", text: replyText }]);
        speakText(replyText);
      }
    } catch (err) {
      setWebhookState({
        loading: false,
        error: err.message || "Could not reach voice backend endpoint.",
        data: null,
      });
    }
  };

  const handleUserReply = async (rawValue) => {
    const cleaned = (rawValue || "").trim();
    if (!cleaned || stepIdx >= VOICE_QUESTIONS.length) return;

    const currentQ = VOICE_QUESTIONS[stepIdx];
    const parsedPatch = parseAnswerForStep(currentQ.key, cleaned);
    const nextSlots = { ...slots, ...parsedPatch };
    setSlots(nextSlots);
    setTextInput("");

    const updatedMsgs = [...messages, { role: "user", text: cleaned }];
    const nextIdx = stepIdx + 1;
    setStepIdx(nextIdx);

    if (nextIdx < VOICE_QUESTIONS.length) {
      const nextPrompt =
        VOICE_QUESTIONS[nextIdx].prompts[lang] || VOICE_QUESTIONS[nextIdx].prompts.en;
      setMessages([...updatedMsgs, { role: "agent", text: nextPrompt }]);
      speakText(nextPrompt);
    } else {
      setMessages(updatedMsgs);
      await submitFinalVoice(nextSlots);
    }
  };

  const toggleMic = () => {
    if (!SpeechRec) return;
    if (listening) {
      recognitionRef.current?.stop();
      setListening(false);
      return;
    }
    try {
      const rec = new SpeechRec();
      rec.lang = lang === "kn" ? "kn-IN" : lang === "hi" ? "hi-IN" : "en-IN";
      rec.interimResults = false;
      rec.maxAlternatives = 1;
      rec.onstart = () => setListening(true);
      rec.onend = () => setListening(false);
      rec.onerror = () => setListening(false);
      rec.onresult = (event) => {
        const transcript = event.results?.[0]?.[0]?.transcript || "";
        if (transcript) {
          handleUserReply(transcript);
        }
      };
      recognitionRef.current = rec;
      rec.start();
    } catch {
      setListening(false);
    }
  };

  const handleRestart = () => {
    const firstPrompt = VOICE_QUESTIONS[0].prompts[lang] || VOICE_QUESTIONS[0].prompts.en;
    setStepIdx(0);
    setWebhookState({ loading: false, error: null, data: null });
    setMessages([{ role: "agent", text: firstPrompt }]);
    speakText(firstPrompt);
  };

  const currentQuestion = stepIdx < VOICE_QUESTIONS.length ? VOICE_QUESTIONS[stepIdx] : null;

  return (
    <div className="card voice-card">
      <div className="row-between">
        <div>
          <h2>🎙️ {v.heading}</h2>
          <p className="field-help" style={{ marginTop: 0 }}>{v.subtitle}</p>
        </div>
        <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
          <button
            type="button"
            className="btn btn-ghost"
            onClick={() => setSpeakerOn((s) => !s)}
          >
            {speakerOn ? `🔊 ${v.speakerOn}` : `🔇 ${v.speakerOff}`}
          </button>
          <button type="button" className="btn btn-ghost" onClick={handleRestart}>
            ↻ {v.restartBtn}
          </button>
        </div>
      </div>

      {!SpeechRec && (
        <div style={{ marginTop: "10px" }}>
          <WarningBanner variant="info" title={v.noSpeechWarn} />
        </div>
      )}

      <div className="voice-layout" style={{ marginTop: "12px" }}>
        <div className="voice-chat-pane">
          <div className="voice-transcript" aria-live="polite">
            {messages.map((m, idx) => (
              <div
                key={idx}
                className={`chat-bubble ${m.role === "user" ? "chat-user" : "chat-agent"}`}
              >
                <span className="chat-role">{m.role === "user" ? "Farmer" : "FasalMitra AI"}</span>
                <div>{m.text}</div>
              </div>
            ))}
          </div>

          {currentQuestion && (
            <div className="voice-controls">
              <div className="mic-row">
                <button
                  type="button"
                  className={`mic-btn ${listening ? "listening" : ""}`}
                  onClick={toggleMic}
                  disabled={!SpeechRec}
                >
                  {listening ? `⏹ ${v.listeningBtn}` : `🎙️ ${v.speakBtn}`}
                </button>
              </div>

              <div className="quick-chips">
                {currentQuestion.chips.map((c) => (
                  <button
                    key={c.label}
                    type="button"
                    className="chip-btn"
                    onClick={() => handleUserReply(c.value)}
                  >
                    {c.label}
                  </button>
                ))}
              </div>

              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  handleUserReply(textInput);
                }}
                style={{ display: "flex", gap: "8px", marginTop: "8px" }}
              >
                <input
                  type="text"
                  className="input"
                  value={textInput}
                  onChange={(e) => setTextInput(e.target.value)}
                  placeholder={v.inputPlaceholder}
                />
                <button
                  type="submit"
                  className="btn btn-secondary"
                  disabled={!textInput.trim()}
                >
                  {v.sendBtn}
                </button>
              </form>
            </div>
          )}

          {webhookState.loading && (
            <div className="banner banner-info" style={{ marginTop: "12px" }}>
              Computing live market prices, perishability & net return...
            </div>
          )}

          {webhookState.error && (
            <div style={{ marginTop: "12px" }}>
              <WarningBanner variant="danger" title={webhookState.error} />
            </div>
          )}

          {webhookState.data && (
            <div className="voice-result-actions">
              <div className="banner banner-info">
                <strong>✅ {v.adviceReadyTitle}:</strong>{" "}
                {webhookState.data.recommendation?.recommended_option?.display_name || MARKET_DISPLAY_MAP[slots.market_id]}
                {" • "}
                {webhookState.data.recommendation?.perishability_wait_1_day?.risk_band
                  ? `Wait-1-Day Risk: ${webhookState.data.recommendation.perishability_wait_1_day.risk_band.toUpperCase()}`
                  : ""}
              </div>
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
          <strong>{v.collectingLabel}</strong>
          <ul className="slot-list">
            <li><span>Mandi</span><strong>{MARKET_DISPLAY_MAP[slots.market_id] || slots.market_id}</strong></li>
            <li><span>Variety / Grade</span><strong>{slots.variety} ({slots.grade})</strong></li>
            <li><span>Quantity</span><strong>{slots.quantity_kg} kg</strong></li>
            <li><span>Maturity</span><strong>{slots.maturity_stage.replace("_", " ")}</strong></li>
            <li><span>Cash Urgency</span><strong>{slots.cash_urgency}</strong></li>
            <li><span>Storage</span><strong>{slots.storage_available ? "Available" : "None"}</strong></li>
            <li>
              <span>Transport</span>
              <strong>
                {slots.transport_cost_rs !== null && slots.transport_cost_rs !== undefined
                  ? `₹${slots.transport_cost_rs}`
                  : "Unknown"}
              </strong>
            </li>
          </ul>

          <div className="lyzr-note-box">
            <div ref={audioContainerRef} style={{ display: "none" }} />
            <strong>Lyzr Voice Agent Linked (Live WebRTC)</strong>
            <p style={{ marginBottom: "8px" }}>
              ID: <code>6b1c0e18493709a478c8910f</code> • Status:{" "}
              <strong>
                {liveCall.status === "connected"
                  ? "🟢 Live Call Connected"
                  : liveCall.status === "connecting"
                    ? "🟡 Connecting..."
                    : "Ready"}
              </strong>
            </p>
            <div style={{ display: "grid", gap: "6px" }}>
              {liveCall.status === "connected" ? (
                <button
                  type="button"
                  className="mic-btn listening"
                  style={{ minHeight: "42px", padding: "8px 12px", fontSize: "0.88rem" }}
                  onClick={endLiveLyzrCall}
                >
                  ⏹ End Live Call & Sync Advice
                </button>
              ) : (
                <button
                  type="button"
                  className="btn btn-primary"
                  style={{ minHeight: "42px", padding: "8px 12px", fontSize: "0.88rem" }}
                  onClick={startLiveLyzrCall}
                  disabled={liveCall.status === "connecting"}
                >
                  {liveCall.status === "connecting"
                    ? "Connecting Audio..."
                    : "📞 Start Live Lyzr Voice Call (In App)"}
                </button>
              )}
              <button
                type="button"
                className="btn btn-secondary"
                style={{ minHeight: "40px", padding: "8px 10px", fontSize: "0.84rem" }}
                onClick={handleSyncLyzrCall}
                disabled={lyzrSync.loading}
              >
                {lyzrSync.loading ? "Syncing..." : "🔄 Sync Latest Lyzr Call Into App"}
              </button>
              <a
                href={DEFAULT_LYZR_VOICE_URL}
                target="_blank"
                rel="noreferrer"
                className="btn btn-ghost"
                style={{
                  textAlign: "center",
                  textDecoration: "none",
                  minHeight: "36px",
                  padding: "6px 10px",
                  fontSize: "0.8rem",
                }}
              >
                Open Lyzr Studio Playground ↗
              </a>
            </div>
            {liveCall.error && (
              <p style={{ marginTop: "6px", color: "var(--danger-text)", fontWeight: 600 }}>
                {liveCall.error}
              </p>
            )}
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
