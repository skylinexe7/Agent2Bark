"""Persistent daemon state: cursors, waiting state, cooldowns."""
from __future__ import annotations

import json
import logging
import os
from typing import Any, MutableMapping

from .util import atomic_write_json, ensure_private_dir

LOGGER = logging.getLogger("agent_bark_alert.state")


def empty_state() -> dict[str, Any]:
    return {
        "version": 1,
        "cursors": {},
        "waiting": {},
        "errors": {},
        "done": {},
        "last_scan": 0.0,
        "last_scan_iso": "",
        "stats": {"scanned_files": 0, "events": 0, "pushes": 0},
    }


class StateStore:
    def __init__(self, state_dir: str):
        self.state_dir = os.path.abspath(state_dir)
        ensure_private_dir(self.state_dir)
        self.path = os.path.join(self.state_dir, "state.json")
        self.paused_path = os.path.join(self.state_dir, "paused")
        self.push_records_path = os.path.join(self.state_dir, "push-records.jsonl")
        self.data: dict[str, Any] = empty_state()
        self.dirty = False
        self._load()

    def _load(self) -> None:
        if not os.path.exists(self.path):
            return
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                loaded = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            # 状态损坏不应导致监控退出；把旧文件留作备份，重新开始基线。
            backup = self.path + ".corrupt"
            try:
                os.replace(self.path, backup)
                LOGGER.error("状态文件损坏，已备份到 %s：%s", backup, exc)
            except OSError:
                LOGGER.error("状态文件损坏且无法备份：%s", exc)
            return
        if isinstance(loaded, dict):
            base = empty_state()
            base.update(loaded)
            self.data = base

    def save(self, force: bool = False) -> None:
        if not self.dirty and not force:
            return
        atomic_write_json(self.path, self.data, mode=0o600)
        self.dirty = False

    def cursor(self, agent: str, path: str) -> MutableMapping[str, Any] | None:
        return self.data.setdefault("cursors", {}).setdefault(agent, {}).get(path)

    def set_cursor(self, agent: str, path: str, value: MutableMapping[str, Any]) -> None:
        self.data.setdefault("cursors", {}).setdefault(agent, {})[path] = value
        self.dirty = True

    def delete_cursor(self, agent: str, path: str) -> None:
        cursors = self.data.setdefault("cursors", {}).setdefault(agent, {})
        if path in cursors:
            del cursors[path]
            self.dirty = True

    def is_paused(self) -> bool:
        return os.path.exists(self.paused_path)

    def set_paused(self, paused: bool) -> None:
        if paused:
            with open(self.paused_path, "w", encoding="utf-8") as handle:
                handle.write("paused\n")
            os.chmod(self.paused_path, 0o600)
        else:
            try:
                os.unlink(self.paused_path)
            except FileNotFoundError:
                pass

    def prune_cursors(self, agent: str, keep: set[str]) -> None:
        cursors = self.data.setdefault("cursors", {}).setdefault(agent, {})
        removed = [path for path in list(cursors) if path not in keep]
        for path in removed:
            del cursors[path]
        if removed:
            self.dirty = True
