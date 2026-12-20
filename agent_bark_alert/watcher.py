"""Event-driven file watcher based on macOS kqueue, with a safe polling fallback."""
from __future__ import annotations

import errno
import logging
import os
import select
import time
from typing import Callable, Iterable

LOGGER = logging.getLogger("agent_bark_alert.watcher")


class PollingWatcher:
    event_driven = False

    def __init__(self, path_provider: Callable[[], Iterable[str]], max_paths: int = 400):
        self.path_provider = path_provider

    def wait(self, timeout: float) -> bool:
        time.sleep(max(0.0, timeout))
        return False

    def refresh(self) -> None:
        return None

    def close(self) -> None:
        return None


class KQueueWatcher:
    event_driven = True

    def __init__(self, path_provider: Callable[[], Iterable[str]], max_paths: int = 400):
        if not hasattr(select, "kqueue"):
            raise RuntimeError("kqueue unavailable")
        self.path_provider = path_provider
        self.max_paths = max_paths
        self.kq = select.kqueue()
        self.fds: dict[str, int] = {}
        self._last_refresh = 0.0
        self._warned_limit = False
        self._fflags = (
            select.KQ_NOTE_WRITE
            | select.KQ_NOTE_EXTEND
            | select.KQ_NOTE_ATTRIB
            | select.KQ_NOTE_DELETE
            | select.KQ_NOTE_RENAME
            | getattr(select, "KQ_NOTE_LINK", 0)
        )
        self.refresh(force=True)

    def refresh(self, force: bool = False) -> None:
        now = time.time()
        if not force and now - self._last_refresh < 2.0:
            return
        self._last_refresh = now
        desired: list[str] = []
        seen: set[str] = set()
        discovery_failed = False
        try:
            for path in self.path_provider():
                if path in seen:
                    continue
                seen.add(path)
                if os.path.exists(path):
                    desired.append(path)
                if len(desired) >= self.max_paths:
                    break
        except Exception as exc:  # 发现路径失败不应影响监听
            LOGGER.debug("watch path discovery failed: %s", exc)
            discovery_failed = True
        if discovery_failed:
            return
        for path in [p for p in self.fds if p not in seen]:
            self._remove(path)
        for path in desired:
            if path in self.fds:
                continue
            if not self._add(path):
                break

    def _add(self, path: str) -> bool:
        try:
            fd = os.open(path, os.O_RDONLY | getattr(os, "O_EVTONLY", 0))
        except OSError as exc:
            if exc.errno in (errno.EMFILE, errno.ENFILE):
                if not self._warned_limit:
                    self._warned_limit = True
                    LOGGER.warning("文件描述符不足，停止增加监听并依赖定时安全扫描")
                return False
            return False
        try:
            event = select.kevent(
                fd,
                filter=select.KQ_FILTER_VNODE,
                flags=select.KQ_EV_ADD | select.KQ_EV_CLEAR,
                fflags=self._fflags,
            )
            self.kq.control([event], 0, 0)
        except OSError as exc:
            try:
                os.close(fd)
            except OSError:
                pass
            LOGGER.debug("cannot watch %s: %s", path, exc)
            return True
        self.fds[path] = fd
        return True

    def _remove(self, path: str) -> None:
        fd = self.fds.pop(path, None)
        if fd is None:
            return
        try:
            self.kq.control([select.kevent(fd, filter=select.KQ_FILTER_VNODE, flags=select.KQ_EV_DELETE)], 0, 0)
        except OSError:
            pass
        try:
            os.close(fd)
        except OSError:
            pass

    def wait(self, timeout: float) -> bool:
        try:
            events = self.kq.control(None, 64, timeout)
        except OSError as exc:
            LOGGER.warning("kqueue wait failed: %s", exc)
            time.sleep(max(0.0, timeout))
            return False
        return bool(events)

    def close(self) -> None:
        for path in list(self.fds):
            self._remove(path)
        try:
            self.kq.close()
        except OSError:
            pass


def make_watcher(path_provider: Callable[[], Iterable[str]], max_paths: int = 400):
    try:
        return KQueueWatcher(path_provider, max_paths=max_paths)
    except Exception as exc:
        LOGGER.info("kqueue 不可用（%s），回退为 %.1f 秒轮询", exc, 2.0)
        return PollingWatcher(path_provider, max_paths=max_paths)
