# FasalMitra AI — Hackathon Demo Script & Release Checklist

This guide gives a repeatable **3–4 minute hackathon demo** flow, a quick pre-demo verification checklist, and an **offline fallback** plan so the live demonstration never breaks if venue Wi-Fi drops.

---

## 1. Pre-Demo Startup Checklist

Run in two terminal tabs from the project root (`FASALMITRA-AI`):

### Terminal 1 — FastAPI Backend
```bash
source venv/bin/activate
uvicorn backend.app.main:app --reload --port 8000
```
- Swagger UI: `http://localhost:8000/docs`
- Health check: `http://localhost:8000/health`

### Terminal 2 — React Frontend
```bash
npm run dev --prefix frontend
```
- Web App: `http://localhost:5173/`

### Optional — Live Lyzr Multilingual Voice Demo
1. Expose local backend with HTTPS:
   ```bash
   ngrok http 8000
   ```
2. Update the `servers[0].url` in your Lyzr OpenAPI custom tools (or webhook URL) to the live `https://...ngrok-free.dev` forwarding URL.
3. Open **Lyzr Agent Studio -> Voice Agent -> Preview** to place a live Hindi / Kannada / Telugu / English voice call.

---

## 2. 3–4 Minute Live Stage Demo Script

### Scene 1 — Welcome Screen & Lot Setup (`0:00 – 0:45`)
- **Action:** Open `http://localhost:5173/` to show the **Welcome Screen** (`Talk to Voice Agent` vs `Fill Crop Details Manually` + EN/ಕನ್ನಡ/हिंदी switcher), then open Step 1 (**Crop & Costs**) or use **Fill Demo Case**.
- **Inputs:** District `Kolar`, Commodity `Tomato` (`Local`), Quantity `2000 kg`, Maturity `Firm Ripe`, Cold Storage `No`, Cash Urgency `Today`.
- **Key talking point:**
  > "Farmers don't just ask *where is the modal price highest?* They need to know net profit after transport, mandi fees, and whether tomatoes will ripen or spoil if they wait."

### Scene 2 — Live Mandis, Historical Trends & Forecast (`0:45 – 1:45`)
- **Action:** Advance to Step 2 (**Market Prices & Forecast**).
- **Show:** Side-by-side comparison of **Kolar APMC**, **Bangarpet**, and **Srinivasapur** with exact `report_date` badges, 30-day trend chart, and next-day point + 80% uncertainty band.
- **Key talking point:**
  > "Notice every price shows its exact Agmarknet report date and forecast model status—no fake live claims when data is delayed."

### Scene 3 — Net Realisation & Cost Transparency (`1:45 – 2:30`)
- **Action:** Advance to Step 3 (**Transport & Net Profit**). Enter transport quote for Kolar (`₹1000`), leave Bangarpet or handling fee as **Unknown** to demonstrate guardrails.
- **Show:** How FasalMitra computes net realisation (`Gross − Transport − Handling − Spoilage Loss`) and explicitly lists **Unknowns (never assumed zero)**.

### Scene 4 — Final Decision, Ripening ML & Quote Demo (`2:30 – 3:20`)
- **Action:** Advance to Step 4 (**Advice / Recommendation**).
- **Show:**
  1. Top **Sell Now vs Wait 1 Day** decision card with exact `₹/kg` and total `₹` breakdown.
  2. **Perishability & Wait-1-Day Risk** badge referencing NHB post-harvest storage guidance.
  3. **🤖 ML Ripening & Live Weather Predictor** (`rf_ripening_nhb_weather_v2`): toggle **`Tomorrow (D+1)`** vs **`Day After Tomorrow (D+2)`** and **`Normal` / `Bruised` / `Wet`** to show live **Open-Meteo** Kolar temperature/humidity/rain, spoilage risk score (`OK_TO_WAIT` vs `SELL_TODAY`), and follow-up check questions.
  4. **Transport, Cold Storage & FPO Directory (Demo)** -> click **Request a Quote (Demo Only)**, review shared details, toggle explicit consent, submit -> shows **`Demo request — not sent`** audit confirmation.
  5. **Ask FasalMitra AI** (Lyzr Manager Chat Q&A) & **Farmer Confirmation** checkbox (`approval_required: true`) — the app advises, the farmer decides.

### Scene 5 — Live Multilingual Voice Agent Inside the App (`3:20 – 4:00`)
- **Action:** Click **Home -> Talk to Voice Agent** in `http://localhost:5173/` and either click **Start Live Lyzr Voice Call (In App)** (WebRTC audio in Hindi/Kannada/English) or use the built-in mic / quick chips, then click **Sync Latest Lyzr Call Into App** to carry the voice inputs straight into Steps 1–4.
- **Key talking point:**
  > "A farmer doesn't need to type English forms—our multilingual voice assistant gathers lot details in everyday Hindi or Kannada, checks live weather & ripening risk, and syncs directly into the market & net-profit screens."

---

## 3. Offline Fallback Plan (No Internet Needed)

All core web features work **100% locally without internet**:
- Market prices, trends, and Baseline A / Delta-CatBoost forecasts load from local Parquet/CSV data under `data/processed/` and `data/reference/`.
- Perishability, Net Realisation Optimiser, Recommendation Engine, Service Directory (`data/reference/service_registry.csv`), and Quote Audit Logs work locally.
- If `LYZR_API_KEY` / `LYZR_AGENT_ID` are unavailable or offline, **Ask FasalMitra AI** and `/api/v1/voice-advice` automatically fall back to a deterministic grounded response built from the current recommendation JSON.

---

## 4. Pre-Freeze Verification Commands

- **Run full backend unit & API test suite (`52` tests):**
```bash
./venv/bin/python -m pytest tests/ -v
npm run build --prefix frontend
```
