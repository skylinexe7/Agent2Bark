"""Trae CN adapter: renderer.log confirm-modal state and request_fail events."""
from __future__ import annotations

import json
import re
from typing import Any

from ..model import Event
from .base import BaseLogAdapter, discover_recent_files

SESSION_RE = re.compile(r'"sessionId"\s*:\s*"([^"]+)"')
REASON_RE = re.compile(r'"reason"\s*:\s*"([^"]+)"')
PARAMS_JSON_RE = re.compile(r"params:\s*(\{.*\})\s*$")


class TraeAdapter(BaseLogAdapter):
    name = "trae"

    def _logs_dir(self) -> str:
        return str((self.config.get("paths") or {}).get("logs_dir", ""))

    def _roots(self) -> list[str]:
        return [self._logs_dir()] if self._logs_dir() else []

    def candidate_files(self) -> list[str]:
        logs_dir = self._logs_dir()
        if not logs_dir:
            return []
        return discover_recent_files(
            [logs_dir],
            names={"renderer.log"},
            recent_days=self.recent_days,
            max_files=300,
        )

    def _classify(self, line: str, path: str, now: float) -> list[Event]:
        if "[MessageInput][input-bar-state]" in line:
            session_match = SESSION_RE.search(line)
            session_id = session_match.group(1) if session_match else None
            if '"hasAnyConfirmModal":true' in line.replace(" ", "") and self.matches("waiting", line):
                return [
                    self.make_event(
                        "waiting",
                        "有任务在等你确认，回去看一眼",
                        event_id=session_id,
                        session_id=session_id,
                        source="trae-renderer-log",
                    )
                ]
            if '"hasAnyConfirmModal":false' in line.replace(" ", "") and self.matches("waiting_clear", line):
                return [
                    Event(
                        agent=self.name,
                        kind="waiting",
                        clear=True,
                        event_id=session_id,
                        session_id=session_id,
                        source="trae-renderer-log",
                    )
                ]
        if "request_fail" in line and self.matches("error", line):
            reason_match = REASON_RE.search(line)
            reason = reason_match.group(1) if reason_match else "unknown"
            summary = "任务没有返回结果，已停止" if reason == "empty_result" else f"任务请求失败：{reason}"
            session_match = SESSION_RE.search(line)
            session_id = session_match.group(1) if session_match else None
            payload = self._params_payload(line)
            event_id = None
            if isinstance(payload, dict):
                event_id = payload.get("agent_message_id") or payload.get("user_message_id")
            return [
                self.make_event(
                    "error",
                    summary,
                    event_id=event_id,
                    session_id=session_id,
                    source="trae-renderer-log",
                )
            ]
        if self.matches("done", line):
            return [self.make_event("done", "任务已完成", source="trae-renderer-log")]
        return []

    @staticmethod
    def _params_payload(line: str) -> Any:
        match = PARAMS_JSON_RE.search(line)
        if not match:
            return None
        try:
            return json.loads(match.group(1))
        except json.JSONDecodeError:
            return None
