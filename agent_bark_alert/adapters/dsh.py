"""DSH NEXT adapter: session v4 zstd JSONL approval/turn events."""
from __future__ import annotations

import json
import os
from typing import Any

from ..model import Event
from .base import BaseLogAdapter, discover_recent_files


class DshAdapter(BaseLogAdapter):
    name = "dsh"

    def _sessions_dir(self) -> str:
        return str((self.config.get("paths") or {}).get("sessions_dir", ""))

    def _roots(self) -> list[str]:
        return [self._sessions_dir()] if self._sessions_dir() else []

    def candidate_files(self) -> list[str]:
        sessions_dir = self._sessions_dir()
        if not sessions_dir:
            return []
        files = discover_recent_files(
            [sessions_dir],
            names={"session.v4.jsonl.zstd", "session.v4.jsonl", "session.v3.jsonl.zstd"},
            recent_days=self.recent_days,
            max_files=300,
        )
        return files

    def _classify(self, line: str, path: str, now: float) -> list[Event]:
        if not line.lstrip().startswith("{"):
            return []
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            return []
        event_type = record.get("type")
        data = record.get("data") if isinstance(record.get("data"), dict) else {}
        session_id = self._session_id(path)
        events: list[Event] = []

        if event_type == "approval/asked" and self.matches("waiting", line):
            approval_id = data.get("id")
            tool_name = data.get("toolName") or data.get("tool_name") or "工具"
            reason = data.get("reason") or data.get("description") or ""
            summary = f"正在请求授权：{tool_name}"
            if reason:
                summary += f"（{reason}）"
            events.append(
                self.make_event(
                    "waiting",
                    self.safe_summary(summary, "有任务在等你确认，回去看一眼"),
                    event_id=str(approval_id) if approval_id is not None else None,
                    session_id=session_id,
                    source="dsh-session",
                )
            )
            return events

        if event_type == "approval/decided" and self.matches("waiting_clear", line):
            approval_id = data.get("id")
            events.append(
                Event(
                    agent=self.name,
                    kind="waiting",
                    clear=True,
                    event_id=str(approval_id) if approval_id is not None else None,
                    session_id=session_id,
                    source="dsh-session",
                )
            )
            return events

        if event_type == "turn/end":
            reason = data.get("reason") if isinstance(data.get("reason"), dict) else {}
            kind = reason.get("kind")
            if kind == "error" and self.matches("error", line):
                error = reason.get("error") if isinstance(reason.get("error"), dict) else {}
                message = error.get("message") or error.get("code") or "任务报错，已停止"
                events.append(
                    self.make_event(
                        "error",
                        self.safe_summary(message, "任务报错，已停止"),
                        event_id=f"{session_id}:{record.get('seq')}",
                        session_id=session_id,
                        source="dsh-session",
                    )
                )
            elif kind == "completed" and self.matches("done", line):
                events.append(
                    self.make_event(
                        "done",
                        "任务已完成",
                        event_id=f"{session_id}:{record.get('seq')}",
                        session_id=session_id,
                        source="dsh-session",
                    )
                )
            if self.matches("waiting_clear", line):
                events.append(
                    Event(
                        agent=self.name,
                        kind="waiting",
                        clear=True,
                        session_id=session_id,
                        source="dsh-session",
                    )
                )
        return events

    @staticmethod
    def _session_id(path: str) -> str:
        session_dir = os.path.basename(os.path.dirname(path))
        if session_dir.startswith("session-"):
            return session_dir[len("session-"):]
        return session_dir or os.path.basename(path)
