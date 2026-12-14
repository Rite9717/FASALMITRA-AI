"""Tests for conversational identity Q&A and persistent saved farmer decisions."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.services import decision_store


class DecisionsAndChatTests(unittest.TestCase):
    def test_who_are_you_returns_fasalmitra_intro_instead_of_lot_summary(self) -> None:
        client = TestClient(app)
        resp = client.post(
            "/api/v1/agent/chat",
            json={
                "session_id": "chat_test_1",
                "message": "who are you",
                "language": "en",
                "recommendation_context": {
                    "summary": "Recommended option: sell today at Bangarpet APMC."
                },
            },
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["source"], "fasalmitra_assistant")
        self.assertIn("FasalMitra AI", body["reply"])
        self.assertNotIn("Recommended option: sell today", body["reply"])

        hi_resp = client.post(
            "/api/v1/agent/chat",
            json={
                "session_id": "chat_test_2",
                "message": "आप कौन हैं?",
                "language": "hi",
                "recommendation_context": {},
            },
        )
        self.assertEqual(hi_resp.status_code, 200)
        self.assertIn("फ़सलमित्र AI", hi_resp.json()["reply"])

    def test_save_and_list_decisions_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_store = Path(tmp) / "saved_decisions.json"
            client = TestClient(app)
            with patch.object(decision_store, "DEFAULT_DECISIONS_PATH", tmp_store):
                saved = decision_store.save_farmer_decision(
                    {
                        "commodity": "Tomato",
                        "quantity_kg": 2000,
                        "recommended_market": "Bangarpet APMC",
                        "recommended_action": "sell_now",
                        "modal_price_rs_per_kg": 13.0,
                        "net_realisation_rs": 26000,
                        "farmer_note": "Morning dispatch",
                    },
                    store_path=tmp_store,
                )
                self.assertTrue(saved["decision_id"].startswith("DEC-"))
                listed = decision_store.list_saved_decisions(store_path=tmp_store)
                self.assertEqual(len(listed), 1)
                self.assertEqual(listed[0]["recommended_market"], "Bangarpet APMC")

                # Verify API route works cleanly too when patched
                with (
                    patch(
                        "backend.app.api.v1.recommendation.save_farmer_decision",
                        side_effect=lambda payload: decision_store.save_farmer_decision(
                            payload, store_path=tmp_store
                        ),
                    ),
                    patch(
                        "backend.app.api.v1.recommendation.list_saved_decisions",
                        side_effect=lambda limit=50: decision_store.list_saved_decisions(
                            store_path=tmp_store, limit=limit
                        ),
                    ),
                ):
                    post_resp = client.post(
                        "/api/v1/decisions",
                        json={
                            "commodity": "Tomato",
                            "quantity_kg": 1500,
                            "recommended_market": "Kolar APMC",
                            "recommended_action": "sell_now",
                        },
                    )
                    self.assertEqual(post_resp.status_code, 200)
                    self.assertTrue(post_resp.json()["saved"])

                    get_resp = client.get("/api/v1/decisions")
                    self.assertEqual(get_resp.status_code, 200)
                    self.assertEqual(get_resp.json()["count"], 2)
                    self.assertEqual(
                        get_resp.json()["decisions"][0]["recommended_market"], "Kolar APMC"
                    )


if __name__ == "__main__":
    unittest.main()
