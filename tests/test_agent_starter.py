"""Tests for Person B Lyzr agent starter configuration and prompt contract."""

from __future__ import annotations

import os
import unittest
from unittest.mock import patch

from backend.app.agents.lyzr_client import LyzrConfig, LyzrConfigError
from backend.app.agents.prompts import MANAGER_AGENT_SYSTEM_PROMPT, REQUIRED_OUTPUT_FIELDS


class AgentStarterTests(unittest.TestCase):
    def test_missing_lyzr_credentials_raises_clear_error(self) -> None:
        with patch.dict(os.environ, {"LYZR_API_KEY": "", "LYZR_AGENT_ID": ""}, clear=False):
            with self.assertRaises(LyzrConfigError):
                LyzrConfig.from_env()

    def test_reads_lyzr_credentials_from_env(self) -> None:
        with patch.dict(
            os.environ,
            {"LYZR_API_KEY": "test_key", "LYZR_AGENT_ID": "agent_123"},
            clear=False,
        ):
            cfg = LyzrConfig.from_env()
            self.assertEqual(cfg.api_key, "test_key")
            self.assertEqual(cfg.agent_id, "agent_123")

    def test_prompt_contains_core_guardrails(self) -> None:
        self.assertIn("Never invent prices", MANAGER_AGENT_SYSTEM_PROMPT)
        self.assertIn("approval_required", REQUIRED_OUTPUT_FIELDS)


if __name__ == "__main__":
    unittest.main()
