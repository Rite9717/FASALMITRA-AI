"""Persistent local store for finalized farmer decisions."""

from __future__ import annotations

import datetime as dt
import json
import os
import threading
import uuid
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_DECISIONS_PATH = Path(
    os.getenv("DECISIONS_STORE_PATH")
    or str(PROJECT_ROOT / "data" / "processed" / "saved_decisions.json")
)
IST = ZoneInfo("Asia/Kolkata")
_STORE_LOCK = threading.Lock()


def _read_store(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _write_store(path: Path, items: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(f".{path.name}.tmp")
    tmp_path.write_text(json.dumps(items, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp_path, path)


def save_farmer_decision(
    payload: dict[str, Any],
    *,
    store_path: Path = DEFAULT_DECISIONS_PATH,
) -> dict[str, Any]:
    """Append a finalized farmer selling decision to disk and return the saved record."""
    now_iso = dt.datetime.now(tz=IST).isoformat(timespec="seconds")
    record = {
        "decision_id": f"DEC-{uuid.uuid4().hex[:8].upper()}",
        "saved_at": now_iso,
        **payload,
    }
    with _STORE_LOCK:
        items = _read_store(store_path)
        items.insert(0, record)
        _write_store(store_path, items[:200])
    return record


def list_saved_decisions(
    *,
    store_path: Path = DEFAULT_DECISIONS_PATH,
    limit: int = 50,
) -> list[dict[str, Any]]:
    """Return saved farmer decisions newest-first."""
    with _STORE_LOCK:
        items = _read_store(store_path)
    return items[: max(1, limit)]
