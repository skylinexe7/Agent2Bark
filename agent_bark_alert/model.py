"""Data model shared by adapters and the notification engine."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Event:
    agent: str
    kind: str  # error | waiting | done
    summary: str = ""
    event_id: str | None = None
    clear: bool = False
    session_id: str | None = None
    timestamp: float | None = None
    source: str = ""
    extra: dict[str, Any] = field(default_factory=dict)
