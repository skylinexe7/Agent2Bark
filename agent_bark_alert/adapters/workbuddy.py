"""WorkBuddy (Tencent CodeBuddy-derived) adapter: project JSONL transcripts."""
from __future__ import annotations

import json
import os
from typing import Any, Mapping

from ..model import Event
from .base import BaseLogAdapter, discover_recent_files

# WorkBuddy does not currently persist permission prompts in the transcript.
# These names are kept as a best-effort hook for versions that may write an
# explicit request record; reliable waiting detection needs WorkBuddy's own
# PermissionRequest hook, which would modify ~/.workbuddy/settings.json.
PERMISSION_REQUEST_TYPES = {
    "permission_request",
    "permission-request",
    "permissionRequest",
    "permission/request",
    "acp-permission-request",
    "acp-permission-requested",
}


class WorkBuddyAdapter(BaseLogAdapter):
    name = "workbuddy"

    def _projects_roots(self) -> list[str]:
        paths = self.config.get("paths") or {}
        return [str(p) for p in paths.get("projects_dirs", [])]

    def _roots(self) -> list[str]:
        return self._projects_roots()

    def candidate_files(self) -> list[str]:
        files = discover_recent_files(
            self._projects_roots(),
            suffixes=(".jsonl",),
            recent_days=self.recent_days,
            max_files=400,
        )
        # Sub-agent transcripts are internal; notify only on main sessions.
        return sorted(path for path in files if f"{os.sep}subagents{os.sep}" not in path)

    def _classify(self, line: str, path: str, now: float) -> list[Event]:
        if not line.lstrip().startswith("{"):
            return []
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            return []
        if not isinstance(record, dict):
            return []

        record_type = str(record.get("type") or "")
        session_id = str(record.get("sessionId") or os.path.splitext(os.path.basename(path))[0])
        events: list[Event] = []

        if record_type == "acp-terminal-state":
            stop_reason = record.get("stopReason") or record.get("stop_reason")
            if stop_reason == "end_turn" and self.matches("done", line):
                events.append(
                    self.make_event(
                        "done",
                        "任务已完成",
                        event_id=str(record.get("id") or f"{session_id}:terminal:{record.get('timestamp')}"),
                        session_id=session_id,
                        source="workbuddy-transcript",
                    )
                )
            elif stop_reason in ("error", "failed", "failure") and self.matches("error", line):
                message = record.get("message") or record.get("error") or "任务报错，已停止"
                if isinstance(message, dict):
                    message = message.get("message") or message.get("code") or "任务报错，已停止"
                events.append(
                    self.make_event(
                        "error",
                        self.safe_summary(message, "任务报错，已停止"),
                        event_id=str(record.get("id") or f"{session_id}:terminal:{record.get('timestamp')}"),
                        session_id=session_id,
                        source="workbuddy-transcript",
                    )
                )
            if self.matches("waiting_clear", line):
                events.append(
                    Event(
                        agent=self.name,
                        kind="waiting",
                        clear=True,
                        session_id=session_id,
                        source="workbuddy-transcript",
                    )
                )
            return events

        if record_type in PERMISSION_REQUEST_TYPES and self.matches("waiting", line):
            tool = (
                record.get("toolName")
                or record.get("tool_name")
                or record.get("name")
                or record.get("tool")
                or "工具"
            )
            reason = record.get("reason") or record.get("description") or ""
            summary = f"正在请求授权：{tool}"
            if reason:
                summary += f"（{reason}）"
            events.append(
                self.make_event(
                    "waiting",
                    self.safe_summary(summary, "有任务在等你确认，回去看一眼"),
                    event_id=str(
                        record.get("requestId")
                        or record.get("request_id")
                        or record.get("id")
                        or ""
                    )
                    or None,
                    session_id=session_id,
                    source="workbuddy-transcript",
                )
            )
            return events

        if self.matches("waiting_clear", line):
            events.append(
                Event(
                    agent=self.name,
                    kind="waiting",
                    clear=True,
                    session_id=session_id,
                    source="workbuddy-transcript",
                )
            )

        if record_type != "message":
            return events

        role = record.get("role")
        provider = record.get("providerData") if isinstance(record.get("providerData"), dict) else {}
        error = provider.get("error")
        if role == "assistant" and error and self.matches("error", line):
            if isinstance(error, dict):
                message = error.get("message") or error.get("code") or "任务报错，已停止"
            else:
                message = str(error)
            events.append(
                self.make_event(
                    "error",
                    self.safe_summary(message, "任务报错，已停止"),
                    event_id=str(record.get("id") or f"{session_id}:error:{record.get('timestamp')}"),
                    session_id=session_id,
                    source="workbuddy-transcript",
                )
            )
        # A completed assistant message is intentionally not treated as the end
        # of a turn: WorkBuddy can emit an intermediate text message and then a
        # function_call. The definitive turn end is acp-terminal-state.
        return events
