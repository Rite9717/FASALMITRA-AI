# FasalMitra AI — Hackathon Video Pitch & Demo Script (3:30–4:00)

- **Startup / Project:** FasalMitra AI — *"Smarter Harvest. Fairer Returns."*
- **Team:** Ritesh Kumar & Ripunjay Kumar
- **Mentor:** Navin Kawal
- **Assets Used in Video:**
  1. **Canva Pitch Deck (14 slides):** https://www.canva.com/d/tLYkUWj0DMLvirw
  2. **Live Working Prototype:** `http://localhost:5173/` (Backend: `http://localhost:8000`)

---

## Pre-Recording Setup Checklist

Run both servers in separate terminals before pressing Record:

```bash
# Terminal 1 — Backend API
./venv/bin/uvicorn backend.app.main:app --reload --port 8000

# Terminal 2 — Frontend UI
npm run dev --prefix frontend
```

- Open two browser windows/tabs side-by-side (or switch smoothly between them):
  - Tab 1: **Canva Presentation** (`FasalMitra AI Pitch`, Slide 1 fullscreen).
  - Tab 2: **FasalMitra AI App** (`http://localhost:5173/`) already loaded on the Welcome page.
- Test your mic, close desktop notifications, and aim for a calm, clear speaking pace (~135 words/min).

---

## Part 1 — Hook, Problem & Identity (`0:00 – 0:45`)

### `[0:00 – 0:15]` `[SHOW SLIDE 1 — Cover]`
> *"Hello judges! I’m **[Ritesh / Ripunjay]**, and together with my teammate **[Ripunjay / Ritesh]**, under the mentorship of **Navin Kawal**, we built **FasalMitra AI** — a decision assistant for tomato farmers in Kolar, Karnataka."*

### `[0:15 – 0:45]` `[SHOW SLIDE 2 & SLIDE 3 — The Problem & Broken Chain]`
> *"Every harvest morning, a Kolar tomato farmer faces a blind gamble. Tomatoes perish within hours, yet farmers don't know which nearby mandi—Kolar, Bangarpet, Srinivasapur, or Mulbagal—will actually give them the best take-home return after lorry rent and mandi fees.*
>
> *Most mandi dashboards are in English and full of jargon, forcing farmers to rely on middlemen or guesswork. As a result, farmers sell under distress, produce spoils in transit, and end consumers still pay high retail prices."*

---

## Part 2 — What FasalMitra AI Does (`0:45 – 1:25`)

### `[0:45 – 1:05]` `[SHOW SLIDE 4, 5 & 6 — Meet FasalMitra AI & Fair Net Return]`
> *"FasalMitra AI flips that around with one simple promise: **Know When. Know Where. Sell Better.***
>
> *First, it cuts through middleman opacity by letting farmers compare markets side by side and discover direct buyer and FPO demand—with zero forced sales.*
>
> *Second, it doesn't just show a raw market price. It deducts real transport costs and mandi fees to rank options by **honest net profit**—and explicitly flags anything that is unknown instead of hiding assumptions."*

### `[1:05 – 1:25]` `[SHOW SLIDE 7, 8 & 9 — Ripeness Guard, End-User Impact & Simplicity]`
> *"Third, our **Smart Ripeness & Weather Guard** checks how ripe the tomatoes are along with live local weather forecasts to warn the farmer whether waiting tomorrow or the day after tomorrow risks spoilage.*
>
> *And because small farmers shouldn’t have to type complex forms, it starts in everyday **Hindi, Kannada, Telugu, or English voice**—resulting in higher farmer savings, lower spoilage, and fresher, lower-cost tomatoes for buyers and families."*

---

## Part 3 — Live Working Prototype Demo (`1:25 – 2:55`)

### `[1:25 – 1:55]` `[SWITCH TO APP — Welcome Screen & Voice Agent]`
> *"Let’s see our working prototype live.*
>
> *On the Welcome screen, a farmer can switch languages cleanly—English, Kannada, or Hindi—and either fill details manually or click **'Talk to Voice Agent'**.*
>
> *(Click **Talk to Voice Agent** — show live in-app Lyzr Voice Call or quick-tap multilingual conversation)*
> *The assistant speaks in simple everyday words—no confusing jargon—asking just the essentials: which mandi near Kolar, local or hybrid variety, quantity, ripeness, storage, and transport cost. Once answered, clicking **Sync Latest Lyzr Call Into App** automatically carries those details straight into the market comparison."*

### `[1:55 – 2:20]` `[IN APP — Step 2 Market Comparison & Step 3 Net Calculation]`
> *"Here in **Step 2**, backed by 37,511 historical AGMARKNET records across Kolar district markets, we compare nearby mandis honestly—showing the exact report date for every market, a 30-day price trend chart, and our D+1 forecast uncertainty band (~₹1.84/kg MAE) without faking live ticks.*
>
> *(Click next to **Step 3 — Net Calculation**)*
> *In **Step 3**, we subtract real transport and market fees so the farmer sees net take-home cash, while highlighting any missing costs clearly."*

### `[2:20 – 2:55]` `[IN APP — Step 4 Final Decision, ML Ripeness & Weather Guard, Consent Directory]`
> *(Click next to **Step 4 — Recommendation**)*
> *"In **Step 4**, the farmer gets a clear **Sell Now vs. Wait 1 Day** decision card paired with our interactive **ML Ripening & Live Weather Predictor**.*
>
> *(Toggle **Tomorrow (D+1)** vs **Day After Tomorrow (D+2)** and **Normal / Bruised / Wet**)*
> *Notice how changing the target sell day or fruit condition pulls live Open-Meteo weather forecasts and updates the spoilage risk dynamically so a farmer can verify whether holding a day is safe or risky.*
>
> *They can also ask follow-up questions to **Ask FasalMitra AI**, or explore the **Transport, Cold Storage & FPO Directory**—where submitting a quote clearly stays a **consent-only demo request** until the farmer checks the final confirmation box. **The farmer always stays in control.**"*

---

## Part 4 — Impact, Business Model & Closing (`2:55 – 3:45`)

### `[2:55 – 3:20]` `[SWITCH BACK TO SLIDE 11 & SLIDE 12 — Impact & Financial Viability]`
> *"Why does this matter? Farmers avoid distress sales and save wastage, FPOs and buyers get fresher sorted lots directly, and Kolar’s tomato supply chain becomes transparent.*
>
> *And our model is financially viable from day one: core price and ripeness guidance stays **free for small farmers**, while revenue comes from verified FPO subscriptions, cold-chain and transport marketplace partnerships, and regional market analytics."*

### `[3:20 – 3:45]` `[SHOW SLIDE 13 & SLIDE 14 — Key Questions & Thank You]`
> *"Before we wrap up, two things judges often ask:*
> - *Does it force farmers to sell? **Never.** It shows ranges, unknowns, and keeps every confirmation strictly in the farmer's hands.*
> - *What about poor connectivity? **Offline-safe fallback snapshots** still deliver clear net-profit guidance even when networks drop.*
>
> *Thank you to the judges and to our mentor **Navin Kawal**. We are **Ritesh Kumar** and **Ripunjay Kumar** — **FasalMitra AI**: Fairer decisions, stronger farms, a fresher future."*

---

## Optional: 60-Second Lightning Pitch (If Time-Capped)

> *"Every morning in Kolar, tomato farmers face a blind gamble: tomatoes spoil fast, mandi tables are full of jargon, and middlemen take the margin. I’m **[Name]**, with **[Teammate]**, mentored by **Navin Kawal**, presenting **FasalMitra AI**.*
>
> *A farmer simply speaks in everyday **Hindi, Kannada, Telugu, or English** to our voice assistant. FasalMitra AI compares nearby mandis by **real net return** after lorry and market fees, then runs our **Smart Ripeness & Live Weather Guard**—using tomato condition and Open-Meteo weather forecasts for tomorrow and day-after-tomorrow—to warn before spoilage hits.*
>
> *Free for small farmers, consent-only for FPO and transport links, and ready as a working prototype today. **Know when, know where, sell better — FasalMitra AI.**"*
