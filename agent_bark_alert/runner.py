"""Daemon main loop: adapters -> engine -> Bark, driven by kqueue."""
from __future__ import annotations

import logging
import threading
import time
from typing import Any, Mapping

from .adapters import build_adapters
from .engine import Engine
from .state import StateStore
from .util import expand_path, local_iso
from .watcher import make_watcher

LOGGER = logging.getLogger("agent_bark_alert.runner")


class Daemon:
    def __init__(self, config: Mapping[str, Any]):
        self.config = config
        self.state = StateStore(expand_path(str(config.get("state_dir", "~/.local/state/agent-bark-alert"))))
        self.engine = Engine(config, self.state)
        self.adapters = build_adapters(config, self.state)
        self.poll_interval = float(config.get("poll_interval_seconds", 2.0))
        self.safety_poll = float(config.get("safety_poll_seconds", 30.0))
        self.watcher = None

    def prime(self) -> None:
        for adapter in self.adapters.values():
            if not adapter.enabled:
                continue
            try:
                adapter.prime()
            except Exception as exc:
                LOGGER.warning("[%s] 初始化游标失败：%s", adapter.name, exc)
        self.state.save()

    def watch_paths(self) -> list[str]:
        paths: set[str] = set()
        for adapter in self.adapters.values():
            if not adapter.enabled:
                continue
            try:
                paths.update(adapter.watch_paths())
            except Exception as exc:
                LOGGER.debug("[%s] 计算监听路径失败：%s", adapter.name, exc)
        return sorted(paths)

    def scan(self, now: float) -> int:
        """Read all new log lines, feed the engine and flush pending pushes."""
        total = 0
        for adapter in self.adapters.values():
            if not adapter.enabled:
                continue
            try:
                events = adapter.scan(now)
            except Exception as exc:
                LOGGER.warning("[%s] 扫描失败：%s", adapter.name, exc)
                continue
            total += len(events)
            if events:
                self.engine.handle_many(events, now)
        self.engine.tick(now)
        self.state.data["last_scan"] = now
        self.state.data["last_scan_iso"] = local_iso(now)
        self.state.dirty = True
        self.state.save()
        return total

    def run(self, stop_event: threading.Event | None = None, once: bool = False) -> int:
        stop_event = stop_event or threading.Event()
        self.prime()
        LOGGER.info("监控启动：config=%s state=%s", self.config.get("_config_path"), self.state.path)
        if once:
            self.scan(time.time())
            return 0
        self.watcher = make_watcher(self.watch_paths)
        next_scan = time.time() + (self.safety_poll if self.watcher.event_driven else self.poll_interval)
        last_refresh = time.time()
        try:
            while not stop_event.is_set():
                got_event = self.watcher.wait(1.0)
                now = time.time()
                if got_event or now >= next_scan:
                    self.scan(now)
                    next_scan = now + (self.safety_poll if self.watcher.event_driven else self.poll_interval)
                    self.watcher.refresh()
                    last_refresh = now
                else:
                    self.engine.tick(now)
                    self.state.save()
                if now - last_refresh >= self.safety_poll:
                    self.watcher.refresh(force=True) if hasattr(self.watcher, "refresh") and self.watcher.event_driven else None
                    last_refresh = now
        except KeyboardInterrupt:
            LOGGER.info("收到中断，退出")
        finally:
            try:
                if self.watcher:
                    self.watcher.close()
            finally:
                self.state.save(force=True)
        return 0
