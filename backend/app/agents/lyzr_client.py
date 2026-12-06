"""Lyzr Manager Agent REST client (Person B Day 1/10 scaffold).

Reads LYZR_API_KEY, LYZR_AGENT_ID, and LYZR_API_URL from environment variables.
Never hardcodes credentials in source control.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

import httpx


class LyzrConfigError(RuntimeError):
    """Raised when required Lyzr credentials are missing from environment."""


@dataclass(frozen=True)
class LyzrConfig:
    api_key: str
    agent_id: str
    api_url: str = "https://agent-prod.studio.lyzr.ai/v3/inference/chat/"

    @classmethod
    def from_env(cls) -> "LyzrConfig":
        api_key = os.getenv("LYZR_API_KEY", "").strip()
        agent_id = os.getenv("LYZR_AGENT_ID", "").strip()
        api_url = os.getenv(
            "LYZR_API_URL",
            "https://agent-prod.studio.lyzr.ai/v3/inference/chat/",
        ).strip()
        if not api_key or not agent_id:
            raise LyzrConfigError(
                "LYZR_API_KEY and LYZR_AGENT_ID must be set in .env before calling Lyzr."
            )
        return cls(api_key=api_key, agent_id=agent_id, api_url=api_url)


class LyzrAgentClient:
    """Thin HTTP client for invoking the FasalMitra Manager Agent."""

    def __init__(self, config: LyzrConfig | None = None, timeout: float = 30.0) -> None:
        self.config = config or LyzrConfig.from_env()
        self.timeout = timeout

    def chat(self, message: str, *, session_id: str, user_id: str = "farmer_session") -> dict[str, object]:
        payload = {
            "user_id": user_id,
            "agent_id": self.config.agent_id,
            "session_id": session_id,
            "message": message,
        }
        headers = {
            "Content-Type": "application/json",
            "x-api-key": self.config.api_key,
        }
        with httpx.Client(timeout=self.timeout) as client:
            response = client.post(self.config.api_url, json=payload, headers=headers)
            response.raise_for_status()
            return response.json()
