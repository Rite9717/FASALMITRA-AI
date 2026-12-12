import React from "react";

export default function WelcomePage({ t, onChooseVoice, onChooseManual }) {
  const w = t.welcome;

  return (
    <div className="welcome-wrap">
      <section className="hero-banner">
        <div className="hero-content">
          <span className="hero-pill">{w.badge}</span>
          <h2 className="hero-title">{w.heroTitle}</h2>
          <p className="hero-subtitle">{w.heroSubtitle}</p>

          <div className="hero-pillars">
            <div className="pillar-chip">
              <span className="pillar-dot pillar-dot-green" />
              <span>{w.pillarPrices}</span>
            </div>
            <div className="pillar-chip">
              <span className="pillar-dot pillar-dot-gold" />
              <span>{w.pillarNet}</span>
            </div>
            <div className="pillar-chip">
              <span className="pillar-dot pillar-dot-tomato" />
              <span>{w.pillarSafety}</span>
            </div>
          </div>
        </div>

        <div className="hero-emblem" aria-hidden="true">
          <svg viewBox="0 0 120 120" className="tomato-svg">
            <defs>
              <radialGradient id="tomatoGrad" cx="38%" cy="32%" r="65%">
                <stop offset="0%" stopColor="#ff6b52" />
                <stop offset="58%" stopColor="#c83a2b" />
                <stop offset="100%" stopColor="#8d1e13" />
              </radialGradient>
            </defs>
            <circle cx="60" cy="66" r="42" fill="url(#tomatoGrad)" />
            <ellipse cx="47" cy="48" rx="11" ry="6" transform="rotate(-24 47 48)" fill="rgba(255,255,255,0.28)" />
            <path
              d="M60 26 C52 18, 40 20, 35 28 C44 30, 52 29, 60 32 C68 29, 76 30, 85 28 C80 20, 68 18, 60 26 Z"
              fill="#2e8b47"
            />
            <path d="M58 28 C58 18, 62 12, 68 10" stroke="#1c6b3a" strokeWidth="4" strokeLinecap="round" fill="none" />
          </svg>
          <span className="emblem-caption">Kolar Mandi Pilot</span>
        </div>
      </section>

      <div className="welcome-choose-head">
        <h3>{w.chooseTitle}</h3>
      </div>

      <section className="entry-grid">
        <button
          type="button"
          className="entry-card entry-card-voice"
          onClick={onChooseVoice}
        >
          <div className="entry-top">
            <span className="entry-icon" aria-hidden="true">🎙️</span>
            <span className="badge badge-tomato">{w.voiceTag}</span>
          </div>
          <h4>{w.voiceTitle}</h4>
          <p>{w.voiceDesc}</p>
          <span className="entry-cta entry-cta-voice">{w.voiceCta}</span>
        </button>

        <button
          type="button"
          className="entry-card entry-card-manual"
          onClick={onChooseManual}
        >
          <div className="entry-top">
            <span className="entry-icon" aria-hidden="true">📝</span>
            <span className="badge badge-recent">{w.manualTag}</span>
          </div>
          <h4>{w.manualTitle}</h4>
          <p>{w.manualDesc}</p>
          <span className="entry-cta entry-cta-manual">{w.manualCta}</span>
        </button>
      </section>

      <p className="welcome-footnote">{w.demoShortcut}</p>
    </div>
  );
}
