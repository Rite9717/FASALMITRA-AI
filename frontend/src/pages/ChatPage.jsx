import React, { useEffect, useRef, useState } from "react";
import { ChatBubbleIcon, SendIcon } from "../components/Icons";
import WarningBanner from "../components/WarningBanner";
import { postAgentChat } from "../services/api";

const STARTER_PROMPTS = {
  en: [
    "Who are you?",
    "Why is this mandi better than the others?",
    "Is it safe to wait until tomorrow in this weather?",
    "What costs or risks are still unknown?",
  ],
  hi: [
    "आप कौन हैं?",
    "यह मंडी बाकी मंडियों से बेहतर क्यों है?",
    "क्या इस मौसम में कल तक रुकना सुरक्षित है?",
    "कौन से खर्च या जोखिम अभी अज्ञात हैं?",
  ],
  kn: [
    "ನೀವು ಯಾರು?",
    "ಉಳಿದ ಮಂಡಿಗಳಿಗಿಂತ ಈ ಮಂಡಿ ಏಕೆ ಉತ್ತಮ?",
    "ಈ ಹವಾಮಾನದಲ್ಲಿ ನಾಳೆ ತನಕ ಕಾಯುವುದು ಸುರಕ್ಷಿತವೇ?",
    "ಯಾವ ವೆಚ್ಚಗಳು ಅಥವಾ ಅಪಾಯಗಳು ಇನ್ನೂ ತಿಳಿದಿಲ್ಲ?",
  ],
};

const WELCOME_MSG = {
  en: "Hello! I am FasalMitra AI. Ask me anything about nearby Kolar tomato mandis, transport deductions, weather & spoilage risk, or how your recommendation was calculated.",
  hi: "नमस्ते! मैं फ़सलमित्र AI हूँ। मुझसे कोलार की टमाटर मंडियों, किराया व शुद्ध कमाई, मौसम व खराब होने के जोखिम, या अपनी सलाह के बारे में कोई भी सवाल पूछें।",
  kn: "ನಮಸ್ಕಾರ! ನಾನು ಫಸಲ್‌ಮಿತ್ರ AI. ಕೋಲಾರ ಟೊಮೆಟೊ ಮಂಡಿ ದರಗಳು, ಸಾಗಣೆ ನಂತರದ ನಿವ್ವಳ ಆದಾಯ, ಹವಾಮಾನ ಹಾಗೂ ಹಾಳಾಗುವ ಅಪಾಯದ ಬಗ್ಗೆ ಏನನ್ನಾದರೂ ಕೇಳಿ.",
};

export default function ChatPage({
  lang = "en",
  farmerCase,
  recommendation,
  onBack,
  hasRecommendation,
}) {
  const [messages, setMessages] = useState(() => [
    {
      role: "agent",
      text: WELCOME_MSG[lang] || WELCOME_MSG.en,
    },
  ]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const transcriptRef = useRef(null);

  useEffect(() => {
    const el = transcriptRef.current;
    if (el) {
      el.scrollTop = el.scrollHeight;
    }
  }, [messages, loading]);

  const sendQuestion = async (rawText) => {
    const question = (rawText || "").trim();
    if (!question || loading) return;

    setInput("");
    setError(null);
    setMessages((prev) => [...prev, { role: "user", text: question }]);
    setLoading(true);

    try {
      const res = await postAgentChat({
        session_id: recommendation?.request_id || farmerCase?.request_id || "fasalmitra_chat",
        message: question,
        language: ["en", "kn", "hi"].includes(lang) ? lang : "en",
        recommendation_context: recommendation || {
          district: farmerCase?.district || "Kolar",
          commodity: farmerCase?.commodity || "Tomato",
          variety: farmerCase?.variety || "Tomato",
          ...(farmerCase?.quantity_kg ? { quantity_kg: Number(farmerCase.quantity_kg) } : {}),
        },
      });
      setMessages((prev) => [
        ...prev,
        {
          role: "agent",
          text: res.reply,
          source: res.source,
        },
      ]);
    } catch (err) {
      setError(err.message || "Could not reach FasalMitra AI.");
    } finally {
      setLoading(false);
    }
  };

  const starters = STARTER_PROMPTS[lang] || STARTER_PROMPTS.en;
  const bestOpt = recommendation?.recommended_option;

  return (
    <div className="card">
      <div className="page-media-banner">
        <img
          src="/images/farmer-phone.jpg"
          alt="Farmer consulting FasalMitra AI on smartphone"
          className="page-media-thumb"
        />
        <div className="row-between" style={{ flex: 1 }}>
          <div>
            <h2 className="inline-icon-heading" style={{ margin: 0 }}>
              <ChatBubbleIcon size={18} />
              <span>Chat with FasalMitra AI</span>
            </h2>
            <p className="field-help" style={{ marginTop: "2px" }}>
              {bestOpt
                ? `Context active: ${bestOpt.display_name} (${bestOpt.action === "sell_now" ? "Sell Today" : "Wait 1 Day"})${farmerCase?.quantity_kg ? ` • ${Number(farmerCase.quantity_kg).toLocaleString()} kg` : ""}`
                : "Ask general questions about FasalMitra AI, Kolar mandis, or how decisions are calculated."}
            </p>
          </div>
          <button type="button" className="btn btn-ghost" onClick={onBack}>
            ← {hasRecommendation ? "Back to Advice" : "Back to Home"}
          </button>
        </div>
      </div>

      <div
        ref={transcriptRef}
        className="voice-transcript"
        style={{ minHeight: "460px", maxHeight: "560px" }}
        aria-live="polite"
      >
        {messages.map((m, idx) => (
          <div
            key={idx}
            className={`chat-bubble ${m.role === "user" ? "chat-user" : "chat-agent"}`}
          >
            <span className="chat-role">
              {m.role === "user" ? "Farmer" : "FasalMitra AI"}
              {m.source ? ` • ${m.source}` : ""}
            </span>
            <div style={{ whiteSpace: "pre-wrap" }}>{m.text}</div>
          </div>
        ))}
        {loading && (
          <div className="chat-bubble chat-agent chat-interim">
            <span className="chat-role">FasalMitra AI</span>
            <div>Thinking...</div>
          </div>
        )}
      </div>

      <div className="quick-chips" style={{ marginBottom: "10px" }}>
        {starters.map((prompt) => (
          <button
            key={prompt}
            type="button"
            className="chip-btn"
            disabled={loading}
            onClick={() => sendQuestion(prompt)}
          >
            {prompt}
          </button>
        ))}
      </div>

      {error && (
        <div style={{ marginBottom: "10px" }}>
          <WarningBanner variant="danger" title={error} />
        </div>
      )}

      <form
        onSubmit={(e) => {
          e.preventDefault();
          sendQuestion(input);
        }}
        style={{ display: "flex", gap: "8px" }}
      >
        <input
          type="text"
          className="input"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask FasalMitra AI a question in English, Hindi, or Kannada..."
          style={{ flex: 1 }}
        />
        <button
          type="submit"
          className="btn btn-primary"
          disabled={loading || !input.trim()}
        >
          <SendIcon size={15} />
          <span>{loading ? "Sending..." : "Send"}</span>
        </button>
      </form>
    </div>
  );
}
