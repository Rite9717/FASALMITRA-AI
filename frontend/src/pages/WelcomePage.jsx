import React from "react";
import {
  BookmarkIcon,
  ChatBubbleIcon,
  ClipboardIcon,
  MicIcon,
} from "../components/Icons";

export default function WelcomePage({
  t,
  onChooseVoice,
  onChooseManual,
  onChooseChat,
  onChooseSaved,
}) {
  const w = t.welcome;

  return (
    <div className="welcome-wrap">
      <section className="hero-banner">
        <div className="hero-split">
          <div>
            <div className="hero-eyebrow">{w.badge}</div>
            <h2 className="hero-title">{w.heroTitle}</h2>
            <p className="hero-subtitle" style={{ marginBottom: 0 }}>
              {w.heroSubtitle}
            </p>
          </div>
          <div className="hero-photo-frame">
            <img
              src="/images/farmer-crate.jpg"
              alt="Kolar tomato farmer holding harvested tomato crate"
            />
            <div className="hero-photo-caption">
              Kolar Tomato Harvest • Direct APMC Decision Support
            </div>
          </div>
        </div>

        <div className="hero-summary-strip">
          <div className="hero-metric-item">
            <span className="hero-metric-kicker">Market Data</span>
            <span className="hero-metric-text">{w.pillarPrices}</span>
          </div>
          <div className="hero-metric-item">
            <span className="hero-metric-kicker">Net Return</span>
            <span className="hero-metric-text">{w.pillarNet}</span>
          </div>
          <div className="hero-metric-item">
            <span className="hero-metric-kicker">Spoilage Guard</span>
            <span className="hero-metric-text">{w.pillarSafety}</span>
          </div>
        </div>
      </section>

      <section className="photo-strip" aria-label="Workflow overview">
        <div className="photo-strip-card">
          <img src="/images/kolar-farm.jpg" alt="Tomato farm rows in Kolar district" />
          <div className="photo-strip-meta">
            <strong>1. Field &amp; Ripeness Check</strong>
            <span>Record variety, harvest volume &amp; overnight storage</span>
          </div>
        </div>
        <div className="photo-strip-card">
          <img src="/images/apmc-mandi.jpg" alt="Morning tomato trading at Kolar APMC mandi" />
          <div className="photo-strip-meta">
            <strong>2. Mandi Net Comparison</strong>
            <span>Compare Kolar, Bangarpet, Srinivasapur &amp; Mulbagal</span>
          </div>
        </div>
        <div className="photo-strip-card">
          <img src="/images/farmer-phone.jpg" alt="Farmer checking tomato market rates on mobile" />
          <div className="photo-strip-meta">
            <strong>3. Voice &amp; Weather Guidance</strong>
            <span>Ask in Kannada, Hindi, or English before selling</span>
          </div>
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
            <span className="entry-icon-box" aria-hidden="true">
              <MicIcon size={18} />
            </span>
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
            <span className="entry-icon-box" aria-hidden="true">
              <ClipboardIcon size={18} />
            </span>
            <span className="badge badge-recent">{w.manualTag}</span>
          </div>
          <h4>{w.manualTitle}</h4>
          <p>{w.manualDesc}</p>
          <span className="entry-cta entry-cta-manual">{w.manualCta}</span>
        </button>
      </section>

      <div className="grid-2">
        <button type="button" className="btn btn-secondary" onClick={onChooseChat}>
          <ChatBubbleIcon size={16} />
          <span>Chat with FasalMitra AI →</span>
        </button>
        <button type="button" className="btn btn-ghost" onClick={onChooseSaved}>
          <BookmarkIcon size={16} />
          <span>View Saved Decisions →</span>
        </button>
      </div>

      <p className="welcome-footnote">{w.demoShortcut}</p>
    </div>
  );
}
