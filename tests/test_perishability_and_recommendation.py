"""Unit and API tests for Day 9 perishability rules, Day 10-11 recommendation, and voice webhook."""

from __future__ import annotations

import datetime as dt
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd
from fastapi.testclient import TestClient

from backend.app.core.config import Settings, get_settings
from backend.app.main import create_app
from backend.app.repositories.market_repository import clear_repository_cache


def _build_synthetic_prices_parquet(path: Path) -> None:
    """Create a small deterministic price dataset for Kolar and Bangarpet."""
    rows: list[dict[str, object]] = []
    start = dt.date(2026, 11, 1)
    for i in range(26):
        d = start + dt.timedelta(days=i)
        rows.append(
            {
                "report_date": d,
                "state": "Karnataka",
                "district": "Kolar",
                "market": "Kolar",
                "market_id": "KOLAR_APMC",
                "commodity": "Tomato",
                "variety": "Tomato",
                "grade": "Local",
                "min_price_rs_qtl": 1200.0,
                "modal_price_rs_qtl": 1500.0 + i * 10.0,
                "max_price_rs_qtl": 1800.0,
                "min_price_rs_per_kg": 12.0,
                "modal_price_rs_per_kg": 15.0 + i * 0.10,
                "max_price_rs_per_kg": 18.0,
                "price_unit": "Rs/Quintal",
                "source_name": "data.gov.in / AGMARKNET",
                "source_fetched_at": "2026-11-26T18:00:00+05:30",
                "source_file": "test.csv",
                "source_row_id": f"k_{i}",
                "is_valid": True,
                "quality_flags": "[]",
            }
        )
        rows.append(
            {
                "report_date": d,
                "state": "Karnataka",
                "district": "Kolar",
                "market": "Bangarpet",
                "market_id": "BANGARPET_APMC",
                "commodity": "Tomato",
                "variety": "Tomato",
                "grade": "Local",
                "min_price_rs_qtl": 1100.0,
                "modal_price_rs_qtl": 1400.0,
                "max_price_rs_qtl": 1700.0,
                "min_price_rs_per_kg": 11.0,
                "modal_price_rs_per_kg": 14.0,
                "max_price_rs_per_kg": 17.0,
                "price_unit": "Rs/Quintal",
                "source_name": "data.gov.in / AGMARKNET",
                "source_fetched_at": "2026-11-26T18:00:00+05:30",
                "source_file": "test.csv",
                "source_row_id": f"b_{i}",
                "is_valid": True,
                "quality_flags": "[]",
            }
        )
    pd.DataFrame(rows).to_parquet(path, index=False)


class PerishabilityAndRecommendationTests(unittest.TestCase):
    def setUp(self) -> None:
        clear_repository_cache()
        self.temp_dir = tempfile.TemporaryDirectory()
        self.parquet_path = Path(self.temp_dir.name) / "market_prices.parquet"
        _build_synthetic_prices_parquet(self.parquet_path)

        app = create_app()
        test_settings = Settings(
            app_env="test",
            market_prices_path=self.parquet_path,
            freshness_recent_max_days=2,
            freshness_stale_after_days=7,
        )
        app.dependency_overrides[get_settings] = lambda: test_settings
        self.client = TestClient(app)

    def tearDown(self) -> None:
        clear_repository_cache()
        self.temp_dir.cleanup()

    def test_perishability_rules_cover_high_unknown_and_temperature_mismatch(self) -> None:
        # 1. firm_ripe + no storage + wait 1 day -> high
        r1 = self.client.post(
            "/api/v1/perishability",
            json={"maturity_stage": "firm_ripe", "wait_days": 1, "storage_available": False},
        )
        self.assertEqual(r1.status_code, 200)
        b1 = r1.json()
        self.assertEqual(b1["risk_band"], "high")
        self.assertIn("nhb.gov.in", b1["reference_guidance"]["source_url"])

        # 2. storage declared, temperature unverified -> unknown
        r2 = self.client.post(
            "/api/v1/perishability",
            json={
                "maturity_stage": "turning",
                "wait_days": 1,
                "storage_available": True,
                "storage_temp_verified": False,
            },
        )
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r2.json()["risk_band"], "unknown")

        # 3. verified temp outside NHB range -> flag guidance mismatch
        r3 = self.client.post(
            "/api/v1/perishability",
            json={
                "maturity_stage": "firm_ripe",
                "wait_days": 1,
                "storage_available": True,
                "storage_temp_verified": True,
                "storage_temp_c": 22.0,
            },
        )
        self.assertEqual(r3.status_code, 200)
        b3 = r3.json()
        self.assertEqual(b3["risk_band"], "high")
        self.assertTrue(any("outside NHB" in x for x in b3["reasons"]))

    def test_recommendation_and_voice_webhook_return_grounded_advice(self) -> None:
        rec_resp = self.client.post(
            "/api/v1/recommendation",
            json={
                "request_id": "test_rec_01",
                "quantity_kg": 2000,
                "maturity_stage": "firm_ripe",
                "harvest_date": "2026-11-26",
                "sell_by_date": "2026-11-27",
                "cash_urgency": "tomorrow",
                "storage_available": False,
                "as_of_date": "2026-11-26",
                "transport_quotes": [
                    {"market_id": "KOLAR_APMC", "amount_rs": 250, "source": "farmer_quote"},
                    {"market_id": "BANGARPET_APMC", "amount_rs": 650, "source": "farmer_quote"},
                ],
                "unknown_costs": ["commission", "market_fee"],
            },
        )
        self.assertEqual(rec_resp.status_code, 200)
        body = rec_resp.json()
        self.assertTrue(body["approval_required"])
        self.assertEqual(body["recommended_option"]["market_id"], "KOLAR_APMC")
        self.assertEqual(body["recommended_option"]["action"], "sell_now")
        self.assertEqual(body["perishability_wait_1_day"]["risk_band"], "high")
        self.assertTrue(len(body["unknowns"]) > 0)

        # LiveKit nested payload test (Kannada reply)
        voice_resp = self.client.post(
            "/api/v1/voice-webhook",
            json={
                "collected_data": {
                    "market_id": "Kolar",
                    "variety": "Tomato",
                    "grade": "Local",
                    "quantity_kg": 1500,
                    "cash_urgency": "today",
                    "storage_available": False,
                    "transport_cost_rs": 300,
                    "language": "kn",
                }
            },
        )
        self.assertEqual(voice_resp.status_code, 200)
        vbody = voice_resp.json()
        self.assertEqual(vbody["parsed_request"]["target_market_id"], "KOLAR_APMC")
        self.assertEqual(vbody["parsed_request"]["language"], "kn")
        self.assertIn("Kolar", vbody["voice_reply"])

        # Compact flat-query endpoint for voice tool calling
        va_resp = self.client.get(
            "/api/v1/voice-advice",
            params={
                "market_id": "KOLAR_APMC",
                "variety": "Tomato",
                "grade": "Local",
                "quantity_kg": 2000,
                "maturity_stage": "firm_ripe",
                "cash_urgency": "today",
                "storage_available": False,
                "transport_cost_rs": 1000,
                "language": "hi",
            },
        )
        self.assertEqual(va_resp.status_code, 200)
        va = va_resp.json()
        self.assertEqual(va["recommended_market"], "Kolar")
        self.assertEqual(va["transport_cost_rs"], 1000.0)
        self.assertEqual(va["wait_1_day_risk"], "high")
        self.assertTrue(va["approval_required"])

        latest_resp = self.client.get("/api/v1/voice-latest")
        self.assertEqual(latest_resp.status_code, 200)
        latest = latest_resp.json()
        self.assertTrue(latest["has_session"])
        self.assertEqual(latest["session"]["source_endpoint"], "/api/v1/voice-advice")
        self.assertEqual(latest["session"]["parsed_request"]["quantity_kg"], 2000.0)
        self.assertEqual(latest["session"]["parsed_request"]["transport_cost_rs"], 1000.0)

    def test_agent_chat_fallback_and_mocked_lyzr_reply(self) -> None:
        # 1. Missing LYZR_AGENT_ID -> graceful fallback_unconfigured response
        with patch.dict(os.environ, {"LYZR_API_KEY": "", "LYZR_AGENT_ID": ""}, clear=False):
            r_unconf = self.client.post(
                "/api/v1/agent/chat",
                json={"session_id": "s1", "message": "Why sell at Kolar?", "language": "en"},
            )
            self.assertEqual(r_unconf.status_code, 200)
            b_unconf = r_unconf.json()
            self.assertFalse(b_unconf["configured"])
            self.assertEqual(b_unconf["source"], "fallback_unconfigured")

        # 2. Mocked LyzrAgentClient -> returns lyzr_manager_agent reply
        with patch(
            "backend.app.services.recommendation.LyzrAgentClient"
        ) as mock_client_cls:
            mock_client_cls.return_value.chat.return_value = {
                "response": "Sell at Kolar APMC today to avoid ripening loss."
            }
            r_ok = self.client.post(
                "/api/v1/agent/chat",
                json={"session_id": "s2", "message": "Should I wait?", "language": "en"},
            )
            self.assertEqual(r_ok.status_code, 200)
            b_ok = r_ok.json()
            self.assertTrue(b_ok["configured"])
            self.assertEqual(b_ok["source"], "lyzr_manager_agent")
            self.assertIn("Kolar APMC", b_ok["reply"])

    def test_service_options_and_consent_gated_quote_requests(self) -> None:
        # 1. List all service options and filter by service_type
        all_resp = self.client.get("/api/v1/service-options")
        self.assertEqual(all_resp.status_code, 200)
        all_body = all_resp.json()
        self.assertGreaterEqual(all_body["count"], 3)
        self.assertTrue(all_body["options"][0]["is_demo_placeholder"])

        tr_resp = self.client.get("/api/v1/service-options", params={"service_type": "transport"})
        self.assertEqual(tr_resp.status_code, 200)
        tr_body = tr_resp.json()
        self.assertGreaterEqual(tr_body["count"], 1)
        self.assertTrue(all(o["service_type"] == "transport" for o in tr_body["options"]))
        sample_cid = tr_body["options"][0]["contact_id"]

        # 2. Submitting without explicit consent -> 400
        no_consent = self.client.post(
            "/api/v1/quote-requests",
            json={
                "contact_id": sample_cid,
                "market_id": "KOLAR_APMC",
                "quantity_kg": 1000,
                "farmer_consent": False,
            },
        )
        self.assertEqual(no_consent.status_code, 400)
        self.assertEqual(no_consent.json()["detail"]["error"], "consent_required")

        # 3. Unknown contact -> 404
        missing_cid = self.client.post(
            "/api/v1/quote-requests",
            json={
                "contact_id": "NON_EXISTENT_ID",
                "market_id": "KOLAR_APMC",
                "quantity_kg": 1000,
                "farmer_consent": True,
            },
        )
        self.assertEqual(missing_cid.status_code, 404)

        # 4. Consent granted + phone redacted when share_farmer_phone=False
        tmp_log = Path(self.temp_dir.name) / "test_quote_requests.jsonl"
        with patch("backend.app.services.service_registry.DEFAULT_QUOTE_LOG_PATH", tmp_log):
            ok_resp = self.client.post(
                "/api/v1/quote-requests",
                json={
                    "request_id": "req_demo_test",
                    "contact_id": sample_cid,
                    "market_id": "KOLAR_APMC",
                    "quantity_kg": 1500,
                    "farmer_consent": True,
                    "share_farmer_phone": False,
                    "farmer_phone": "+91 9876543210",
                },
            )
        self.assertEqual(ok_resp.status_code, 200)
        ok_body = ok_resp.json()
        self.assertEqual(ok_body["status"], "demo_request_not_sent")
        self.assertEqual(ok_body["status_label"], "Demo request — not sent")
        self.assertTrue(ok_body["consent_recorded"])
        self.assertFalse(ok_body["shared_details"]["farmer_phone_shared"])
        self.assertIn("REDACTED", ok_body["shared_details"]["farmer_phone"])
        self.assertTrue(tmp_log.is_file())

    def test_voice_livekit_proxy_handles_missing_key_and_session(self) -> None:
        with patch.dict(os.environ, {"LYZR_API_KEY": ""}, clear=False):
            missing = self.client.post("/api/v1/voice-livekit/start", json={})
            self.assertEqual(missing.status_code, 400)

        with patch.dict(os.environ, {"LYZR_API_KEY": "test_key"}, clear=False):
            with patch("backend.app.api.v1.recommendation.httpx.Client") as mock_httpx:
                ctx = mock_httpx.return_value.__enter__.return_value
                ctx.post.return_value.status_code = 200
                ctx.post.return_value.json.return_value = {
                    "livekitUrl": "wss://demo.livekit.cloud",
                    "userToken": "tok_123",
                    "roomName": "room_abc",
                    "sessionId": "sess_1",
                    "agentDispatched": True,
                }
                ok_start = self.client.post("/api/v1/voice-livekit/start", json={})
                self.assertEqual(ok_start.status_code, 200)
                self.assertEqual(ok_start.json()["roomName"], "room_abc")

                ok_end = self.client.post(
                    "/api/v1/voice-livekit/end",
                    json={"roomName": "room_abc"},
                )
                self.assertEqual(ok_end.status_code, 200)
                self.assertTrue(ok_end.json()["ended"])

    def test_ripening_ml_model_and_weather_endpoint(self) -> None:
        # Mock Open-Meteo response so test works offline cleanly
        mock_weather = {
            "daily": {
                "time": ["2026-12-12", "2026-12-13", "2026-12-14", "2026-12-15"],
                "temperature_2m_max": [27.0, 28.0, 29.5, 28.5],
                "temperature_2m_min": [17.0, 17.5, 18.0, 17.5],
                "temperature_2m_mean": [22.0, 23.0, 24.5, 23.0],
                "relative_humidity_2m_mean": [65.0, 68.0, 72.0, 70.0],
                "precipitation_sum": [0.0, 0.0, 1.2, 0.0],
            }
        }
        with patch("backend.app.services.weather_live.httpx.Client") as mock_http:
            ctx = mock_http.return_value.__enter__.return_value
            ctx.get.return_value.status_code = 200
            ctx.get.return_value.json.return_value = mock_weather

            # 1. Overripe / firm_ripe without storage wait=2 -> SELL_TODAY
            r_sell = self.client.post(
                "/api/v1/ripening-risk",
                json={
                    "market_id": "KOLAR_APMC",
                    "maturity_stage": "firm_ripe",
                    "wait_days": 2,
                    "storage_available": False,
                    "language": "hi",
                },
            )
            self.assertEqual(r_sell.status_code, 200)
            b_sell = r_sell.json()
            self.assertEqual(b_sell["verdict"], "SELL_TODAY")
            self.assertEqual(b_sell["weather_source"], "open_meteo_live")

            # 2. Mature green + verified cool storage (13 C) wait=1 -> OK_TO_WAIT
            r_wait = self.client.get(
                "/api/v1/ripening-risk",
                params={
                    "market_id": "KOLAR_APMC",
                    "maturity_stage": "mature_green",
                    "wait_days": 1,
                    "storage_available": True,
                    "storage_temp_c": 13.0,
                    "language": "en",
                },
            )
            self.assertEqual(r_wait.status_code, 200)
            b_wait = r_wait.json()
            self.assertEqual(b_wait["verdict"], "OK_TO_WAIT")
            self.assertGreater(b_wait["safe_to_wait_probability"], 0.7)

            # 3. Unknown maturity triggers follow-up question in simple Hindi
            r_unk = self.client.get(
                "/api/v1/ripening-risk",
                params={"maturity_stage": "unknown", "wait_days": 1, "language": "hi"},
            )
            self.assertEqual(r_unk.status_code, 200)
            self.assertTrue(len(r_unk.json()["follow_up_questions"]) >= 1)

    def test_voice_advice_and_recommendation_propagate_all_charges(self) -> None:
        va_resp = self.client.get(
            "/api/v1/voice-advice",
            params={
                "market_id": "KOLAR_APMC",
                "variety": "Tomato",
                "grade": "Local",
                "quantity_kg": 1500,
                "maturity_stage": "firm_ripe",
                "cash_urgency": "today",
                "storage_available": False,
                "transport_cost_rs": 1500,
                "loading_unloading_rs": 300,
                "market_fee_rs": 150,
                "commission_pct": 8,
                "other_known_costs_rs": 250,
                "language": "en",
            },
        )
        self.assertEqual(va_resp.status_code, 200)

        latest = self.client.get("/api/v1/voice-latest").json()
        parsed = latest["session"]["parsed_request"]
        self.assertEqual(parsed["quantity_kg"], 1500.0)
        self.assertEqual(parsed["transport_cost_rs"], 1500.0)
        self.assertEqual(parsed["loading_unloading_rs"], 300.0)
        self.assertEqual(parsed["market_fee_rs"], 150.0)
        self.assertEqual(parsed["commission_pct"], 8.0)
        self.assertEqual(parsed["other_known_costs_rs"], 250.0)

        rec_resp = self.client.post(
            "/api/v1/recommendation",
            json={
                "request_id": "charges_propagation_test",
                "district": "Kolar",
                "state": "Karnataka",
                "commodity": "Tomato",
                "variety": "Tomato",
                "grade": "Local",
                "quantity_kg": 1500,
                "maturity_stage": "firm_ripe",
                "cash_urgency": "today",
                "storage_available": False,
                "target_market_id": "KOLAR_APMC",
                "transport_quotes": [
                    {"market_id": "KOLAR_APMC", "amount_rs": 1500, "source": "farmer_quote"},
                    {"market_id": "BANGARPET_APMC", "amount_rs": 1500, "source": "partner_estimate"},
                ],
                "loading_unloading_rs": 300,
                "market_fee_rs": 150,
                "commission_rate": 0.08,
                "other_known_costs_rs": 250,
                "unknown_costs": [],
                "language": "en",
            },
        )
        self.assertEqual(rec_resp.status_code, 200)
        bd = rec_resp.json()["calculation_breakdown"]
        self.assertEqual(bd["loading_unloading_rs"], 300.0)
        self.assertEqual(bd["market_fee_rs"], 150.0)
        self.assertEqual(bd["other_known_costs_rs"], 250.0)
        expected_total = (
            (bd["transport_cost_rs"] or 0.0)
            + bd["loading_unloading_rs"]
            + bd["market_fee_rs"]
            + (bd["commission_rs"] or 0.0)
            + bd["other_known_costs_rs"]
        )
        self.assertAlmostEqual(bd["known_deductions_total_rs"], expected_total, places=2)
