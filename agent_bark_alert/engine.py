"""Notification engine: quiet hours, pause, dedup, storm merging, Bark pushes."""
from __future__ import annotations

import logging
import time
from typing import Any, Mapping

from .bark import BarkClient, BarkResult
from .model import Event
from .state import StateStore
from .util import append_jsonl, local_iso, summarize

LOGGER = logging.getLogger("agent_bark_alert.engine")

AGENT_LABELS = {"codex": "Codex", "trae": "Trae", "dsh": "DSH", "workbuddy": "WorkBuddy"}
KIND_TITLES = {"error": "任务报错", "waiting": "等待授权", "done": "任务完成"}
FALLBACK_BODIES = {
    "waiting": "有任务在等你确认，回去看一眼",
    "error": "任务已报错停止，回去看一眼",
    "done": "任务已完成",
}


class Engine:
    def __init__(self, config: Mapping[str, Any], store: StateStore, bark: BarkClient | None = None):
        self.config = config
        self.store = store
        self.bark = bark or BarkClient(config.get("bark") or {})
        self.secrets = [str((config.get("bark") or {}).get("device_key") or "")]
        self.cooldown = float((config.get("dedup") or {}).get("cooldown_seconds", 300))
        self.storm_window = float((config.get("dedup") or {}).get("storm_window_seconds", 300))
        self.error_debounce = float((config.get("dedup") or {}).get("error_debounce_seconds", 3))
        self.done_debounce = float((config.get("dedup") or {}).get("done_debounce_seconds", 1))
        quiet = config.get("quiet_hours") or {}
        self.quiet_enabled = bool(quiet.get("enabled", False))
        self.quiet_start = self._parse_hhmm(str(quiet.get("start", "23:30")))
        self.quiet_end = self._parse_hhmm(str(quiet.get("end", "07:00")))
        self.quiet_mode = str(quiet.get("mode", "waiting_only"))
        self.record_pushes = bool(config.get("record_pushes", True))
        self.waiting_time_sensitive = bool((config.get("bark") or {}).get("waiting_time_sensitive", True))
        self._last_dropped_log = 0.0

    # ---------------------------------------------------------------- helpers
    @staticmethod
    def _parse_hhmm(value: str) -> int:
        hours, minutes = value.split(":", 1)
        return int(hours) * 60 + int(minutes)

    def _agent_enabled(self, agent: str) -> bool:
        return bool(((self.config.get("agents") or {}).get(agent) or {}).get("enabled", True))

    def _event_enabled(self, agent: str, kind: str) -> bool:
        events = ((self.config.get("agents") or {}).get(agent) or {}).get("events") or {}
        return bool(events.get(kind, False))

    def _in_quiet_hours(self, now: float) -> bool:
        if not self.quiet_enabled or self.quiet_start == self.quiet_end:
            return False
        local = time.localtime(now)
        minute = local.tm_hour * 60 + local.tm_min
        if self.quiet_start < self.quiet_end:
            return self.quiet_start <= minute < self.quiet_end
        return minute >= self.quiet_start or minute < self.quiet_end

    def _allowed(self, kind: str, now: float) -> bool:
        if self.store.is_paused():
            return False
        if self._in_quiet_hours(now):
            if self.quiet_mode == "silent":
                return False
            if self.quiet_mode == "waiting_only":
                return kind == "waiting"
        return True

    def _waiting_state(self, agent: str) -> dict[str, Any]:
        waiting = self.store.data.setdefault("waiting", {})
        state = waiting.setdefault(agent, {})
        if "items" not in state:
            state["items"] = {}
        state.setdefault("active", bool(state["items"]))
        state.setdefault("last_push", 0.0)
        state.setdefault("summary", "")
        return state

    def _error_state(self, agent: str) -> dict[str, Any]:
        errors = self.store.data.setdefault("errors", {})
        state = errors.setdefault(agent, {})
        state.setdefault("timestamps", [])
        state.setdefault("pending_count", 0)
        state.setdefault("pending_summary", "")
        state.setdefault("due", 0.0)
        state.setdefault("last_push", 0.0)
        return state

    def _done_state(self, agent: str) -> dict[str, Any]:
        done = self.store.data.setdefault("done", {})
        state = done.setdefault(agent, {})
        state.setdefault("pending", False)
        state.setdefault("pending_summary", "")
        state.setdefault("due", 0.0)
        state.setdefault("last_push", 0.0)
        return state

    # --------------------------------------------------------------- handling
    def handle(self, event: Event, now: float | None = None) -> list[BarkResult]:
        now = time.time() if now is None else now
        if not self._agent_enabled(event.agent):
            return []
        stats = self.store.data.setdefault("stats", {})
        stats["events"] = int(stats.get("events", 0)) + 1
        self.store.dirty = True

        if event.kind == "waiting":
            if event.clear:
                self._clear_waiting(event)
                return []
            if not self._event_enabled(event.agent, "waiting"):
                return []
            return self._handle_waiting(event, now)
        if not self._event_enabled(event.agent, event.kind):
            return []
        if event.kind == "error":
            return self._handle_error(event, now)
        if event.kind == "done":
            return self._handle_done(event, now)
        return []

    def handle_many(self, events: list[Event], now: float | None = None) -> list[BarkResult]:
        results: list[BarkResult] = []
        for event in events:
            results.extend(self.handle(event, now))
        return results

    def _handle_waiting(self, event: Event, now: float) -> list[BarkResult]:
        state = self._waiting_state(event.agent)
        key = event.event_id or (f"session:{event.session_id}" if event.session_id else "anon")
        if key in state["items"]:
            return []
        was_active = bool(state["active"])
        state["items"][key] = event.session_id or ""
        state["active"] = True
        state["summary"] = event.summary
        self.store.dirty = True
        if was_active:
            return []
        if not self._allowed("waiting", now):
            return []
        state["last_push"] = now
        return [self._push(event.agent, "waiting", event.summary, now)]

    def _clear_waiting(self, event: Event) -> None:
        state = self._waiting_state(event.agent)
        items: dict[str, str] = state["items"]
        if event.event_id and event.event_id in items:
            items.pop(event.event_id, None)
        elif event.session_id:
            for key in [k for k, session in items.items() if session == event.session_id]:
                items.pop(key, None)
        else:
            items.clear()
        state["active"] = bool(items)
        self.store.dirty = True

    def _handle_error(self, event: Event, now: float) -> list[BarkResult]:
        state = self._error_state(event.agent)
        if not self._allowed("error", now):
            return []
        warnings = state["timestamps"]
        warnings.append(now)
        cutoff = now - self.storm_window
        state["timestamps"] = [ts for ts in warnings if ts >= cutoff]
        state["pending_count"] = int(state.get("pending_count", 0)) + 1
        state["pending_summary"] = event.summary
        if not state.get("due"):
            state["due"] = now + self.error_debounce
        self.store.dirty = True
        return []

    def _handle_done(self, event: Event, now: float) -> list[BarkResult]:
        state = self._done_state(event.agent)
        if not self._allowed("done", now):
            return []
        state["pending"] = True
        state["pending_summary"] = event.summary
        if not state.get("due"):
            state["due"] = now + self.done_debounce
        self.store.dirty = True
        return []

    def tick(self, now: float | None = None) -> list[BarkResult]:
        now = time.time() if now is None else now
        results: list[BarkResult] = []
        for agent in list((self.store.data.get("errors") or {}).keys()):
            state = self._error_state(agent)
            if int(state.get("pending_count", 0)) <= 0:
                continue
            if not self._allowed("error", now):
                state["pending_count"] = 0
                state["pending_summary"] = ""
                state["due"] = 0.0
                state["timestamps"] = []
                self.store.dirty = True
                continue
            if now < float(state.get("due") or 0):
                continue
            if now < float(state.get("last_push") or 0) + self.cooldown:
                continue
            summary = state.get("pending_summary") or FALLBACK_BODIES["error"]
            timestamps = [ts for ts in state.get("timestamps", []) if ts >= now - self.storm_window]
            state["timestamps"] = timestamps
            count = len(timestamps)
            body = summary
            if count > 1:
                minutes = max(1, int(round(self.storm_window / 60)))
                body = f"{minutes} 分钟内已报错 {count} 次：{summary}"
            state["pending_count"] = 0
            state["pending_summary"] = ""
            state["due"] = 0.0
            state["last_push"] = now
            self.store.dirty = True
            results.append(self._push(agent, "error", body, now))

        for agent in list((self.store.data.get("done") or {}).keys()):
            state = self._done_state(agent)
            if not state.get("pending"):
                continue
            if not self._allowed("done", now):
                state["pending"] = False
                state["pending_summary"] = ""
                state["due"] = 0.0
                self.store.dirty = True
                continue
            if now < float(state.get("due") or 0):
                continue
            if now < float(state.get("last_push") or 0) + self.cooldown:
                continue
            summary = state.get("pending_summary") or FALLBACK_BODIES["done"]
            state["pending"] = False
            state["pending_summary"] = ""
            state["due"] = 0.0
            state["last_push"] = now
            self.store.dirty = True
            results.append(self._push(agent, "done", summary, now))
        return results

    # ------------------------------------------------------------------ push
    def _push(self, agent: str, kind: str, summary: str, now: float) -> BarkResult:
        title = f"[{AGENT_LABELS.get(agent, agent)}] {KIND_TITLES.get(kind, kind)}"
        body = summarize(summary or FALLBACK_BODIES.get(kind, ""), self.secrets, limit=100)
        if not body:
            body = FALLBACK_BODIES.get(kind, "")
        level = "timeSensitive" if kind == "waiting" and self.waiting_time_sensitive else None
        group = str((self.config.get("bark") or {}).get("group") or "agent-alert")
        try:
            result = self.bark.send(title, body, level=level, group=group)
        except Exception as exc:  # 网络/配置异常不能让监控进程退出
            LOGGER.error("Bark 推送异常：%s", exc)
            result = BarkResult(False, 0, None, str(exc))
        self._record_push(agent, kind, title, body, level, group, result, now)
        if result.ok:
            stats = self.store.data.setdefault("stats", {})
            stats["pushes"] = int(stats.get("pushes", 0)) + 1
        self.store.dirty = True
        return result

    def _record_push(
        self,
        agent: str,
        kind: str,
        title: str,
        body: str,
        level: str | None,
        group: str,
        result: BarkResult,
        now: float,
    ) -> None:
        if not self.record_pushes:
            return
        record = {
            "timestamp": now,
            "time": local_iso(now),
            "agent": agent,
            "kind": kind,
            "title": title,
            "body": body,
            "group": group,
            "level": level or "active",
            "ok": result.ok,
            "attempts": result.attempts,
            "status": result.status,
            "message": result.message,
        }
        try:
            append_jsonl(self.store.push_records_path, record)
        except OSError as exc:
            LOGGER.warning("无法写入推送记录：%s", exc)

    def status(self) -> dict[str, Any]:
        data = self.store.data
        return {
            "paused": self.store.is_paused(),
            "last_scan": data.get("last_scan", 0),
            "last_scan_iso": data.get("last_scan_iso", ""),
            "stats": data.get("stats", {}),
            "waiting": {
                agent: {"active": bool(state.get("active")), "items": len(state.get("items") or {})}
                for agent, state in (data.get("waiting") or {}).items()
            },
            "errors": {
                agent: {"pending": int(state.get("pending_count", 0)), "last_push": state.get("last_push", 0)}
                for agent, state in (data.get("errors") or {}).items()
            },
        }
