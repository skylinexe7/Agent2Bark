"""Codex (ChatGPT desktop) adapter: rollout JSONL + desktop log responses."""
from __future__ import annotations

import json
import os
import re
from typing import Any, Mapping

from ..model import Event
from .base import BaseLogAdapter, discover_recent_files

WAITING_TYPES = {"exec_approval_request", "apply_patch_approval_request", "request_permissions"}
CLEAR_TYPES = {"exec_command_begin", "patch_apply_begin", "task_complete", "turn_aborted"}
PERMISSION_METHOD_RE = re.compile(r"item/(commandExecution|fileChange|permissions)/requestApproval")
METHOD_RE = re.compile(r"method=([^\s]+)")


class CodexAdapter(BaseLogAdapter):
    name = "codex"

    def _sessions_roots(self) -> list[str]:
        paths = self.config.get("paths") or {}
        return [str(p) for p in paths.get("sessions_dirs", [])]

    def _desktop_root(self) -> str:
        return str((self.config.get("paths") or {}).get("desktop_logs_dir", ""))

    def _roots(self) -> list[str]:
        roots = self._sessions_roots()
        desktop = self._desktop_root()
        if desktop:
            roots.append(desktop)
        return roots

    def candidate_files(self) -> list[str]:
        files = discover_recent_files(
            self._sessions_roots(),
            suffixes=(".jsonl", ".jsonl.zst"),
            recent_days=self.recent_days,
            max_files=400,
        )
        desktop = self._desktop_root()
        if desktop:
            files.extend(
                discover_recent_files(
                    [desktop],
                    suffixes=(".log",),
                    recent_days=min(self.recent_days, 2),
                    max_files=150,
                )
            )
        return sorted(set(files))

    def watch_paths(self) -> list[str]:
        paths = set(super().watch_paths())
        # 桌面日志按 年/月/日 分目录，把最近目录也纳入 watch，避免新日期目录出现时延迟发现。
        for root in self._roots():
            root = os.path.expanduser(root)
            if not os.path.isdir(root):
                continue
            try:
                for directory, dirs, _files in os.walk(root):
                    depth = directory[len(root):].count(os.sep)
                    if depth >= 4:
                        dirs[:] = []
                        continue
                    paths.add(directory)
            except OSError:
                continue
        return sorted(paths)

    def _classify(self, line: str, path: str, now: float) -> list[Event]:
        if path.endswith(".log"):
            return self._classify_desktop_log(line, path)
        return self._classify_json_line(line, path)

    def _classify_json_line(self, line: str, path: str) -> list[Event]:
        if not line.lstrip().startswith("{"):
            return []
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            return []
        if record.get("type") != "event_msg":
            return []
        payload = record.get("payload")
        if not isinstance(payload, dict):
            return []
        payload_type = payload.get("type")
        events: list[Event] = []
        session_id = payload.get("thread_id") or record.get("thread_id")

        if payload_type == "task_complete":
            error = payload.get("error")
            if error and self.matches("error", line):
                if isinstance(error, dict):
                    message = error.get("message") or error.get("codex_error_info") or "任务报错"
                else:
                    message = str(error)
                events.append(
                    self.make_event(
                        "error",
                        self.safe_summary(message, "任务报错，已停止"),
                        event_id=payload.get("turn_id"),
                        session_id=session_id,
                        source="codex-rollout",
                    )
                )
            elif not error and self.matches("done", line):
                events.append(
                    self.make_event(
                        "done",
                        "任务已完成",
                        event_id=payload.get("turn_id"),
                        session_id=session_id,
                        source="codex-rollout",
                    )
                )
            if self.matches("waiting_clear", line):
                events.append(Event(agent=self.name, kind="waiting", clear=True, session_id=session_id, source="codex-rollout"))
            return events

        if payload_type in WAITING_TYPES and self.matches("waiting", line):
            summary = self._approval_summary(payload_type, payload)
            events.append(
                self.make_event(
                    "waiting",
                    summary,
                    event_id=(
                        payload.get("approval_id")
                        or payload.get("approvalId")
                        or payload.get("call_id")
                        or payload.get("item_id")
                    ),
                    session_id=session_id,
                    source="codex-rollout",
                )
            )
            return events

        if payload_type in CLEAR_TYPES and self.matches("waiting_clear", line):
            events.append(Event(agent=self.name, kind="waiting", clear=True, session_id=session_id, source="codex-rollout"))
        return events

    def _classify_desktop_log(self, line: str, path: str) -> list[Event]:
        if not PERMISSION_METHOD_RE.search(line):
            return []
        if "Sending server response" in line and self.matches("waiting_clear", line):
            return [Event(agent=self.name, kind="waiting", clear=True, source="codex-desktop-log")]
        if "Received server request" in line and self.matches("waiting", line):
            method_match = METHOD_RE.search(line)
            method = method_match.group(1) if method_match else "授权请求"
            return [
                self.make_event(
                    "waiting",
                    f"正在请求授权：{self._method_label(method)}",
                    source="codex-desktop-log",
                )
            ]
        return []

    @staticmethod
    def _method_label(method: str) -> str:
        if method.endswith("commandExecution/requestApproval"):
            return "执行命令"
        if method.endswith("fileChange/requestApproval"):
            return "修改文件"
        if method.endswith("permissions/requestApproval"):
            return "申请权限"
        return "授权"

    def _approval_summary(self, payload_type: str, payload: Mapping[str, Any]) -> str:
        if payload_type == "exec_approval_request":
            command = payload.get("command")
            text = self._flatten(command)
            if text:
                return self.safe_summary(f"正在请求执行命令：{text}", "有任务在等你确认，回去看一眼")
            reason = payload.get("reason") or payload.get("description")
            if reason:
                return self.safe_summary(f"正在请求执行命令：{reason}", "有任务在等你确认，回去看一眼")
        if payload_type == "apply_patch_approval_request":
            root = payload.get("grant_root") or payload.get("reason") or payload.get("description")
            if root:
                return self.safe_summary(f"正在请求修改文件：{root}", "有任务在等你确认，回去看一眼")
        if payload_type == "request_permissions":
            permissions = self._flatten(payload.get("permissions"))
            if permissions:
                return self.safe_summary(f"正在请求权限：{permissions}", "有任务在等你确认，回去看一眼")
        return "有任务在等你确认，回去看一眼"

    @staticmethod
    def _flatten(value: Any) -> str:
        if value is None:
            return ""
        if isinstance(value, (list, tuple)):
            return " ".join(str(part) for part in value if part)
        if isinstance(value, dict):
            return json.dumps(value, ensure_ascii=False)
        return str(value)
