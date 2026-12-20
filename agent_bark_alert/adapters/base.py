"""Base class for read-only log adapters."""
from __future__ import annotations

import logging
import os
import re
import shutil
import subprocess
from typing import Any, Iterable, Mapping

from ..model import Event
from ..state import StateStore
from ..util import expand_path, one_line, redact, summarize

LOGGER = logging.getLogger("agent_bark_alert.adapters")

EVENT_KINDS = ("error", "waiting", "waiting_clear", "done")


def discover_recent_files(
    roots: Iterable[str],
    *,
    suffixes: tuple[str, ...] | None = None,
    names: set[str] | None = None,
    recent_days: float = 7,
    max_files: int = 500,
) -> list[str]:
    """Find recently modified log files under the given roots (read-only)."""
    import time

    cutoff = time.time() - recent_days * 86400
    found: list[str] = []
    for root in roots:
        root = expand_path(root)
        if os.path.isfile(root):
            try:
                if os.path.getmtime(root) >= cutoff:
                    found.append(root)
            except OSError:
                pass
            continue
        if not os.path.isdir(root):
            continue
        for directory, _dirs, files in os.walk(root, followlinks=False):
            for filename in files:
                if names is not None and filename not in names:
                    continue
                if names is None and suffixes is not None and not filename.endswith(suffixes):
                    continue
                path = os.path.join(directory, filename)
                try:
                    if os.path.getmtime(path) >= cutoff:
                        found.append(path)
                except OSError:
                    continue
                if len(found) >= max_files:
                    return found
    return found


class BaseLogAdapter:
    name = "base"

    def __init__(self, name: str, agent_config: Mapping[str, Any], state: StateStore, rules: Mapping[str, Any]):
        self.name = name
        self.config = agent_config
        self.state = state
        self.max_file_bytes = 50 * 1024 * 1024
        self.recent_days = float(agent_config.get("recent_days", 7))
        self.compiled_rules: dict[str, list[re.Pattern]] = {}
        for kind in EVENT_KINDS:
            patterns = rules.get(kind, []) if isinstance(rules, Mapping) else []
            self.compiled_rules[kind] = [re.compile(p) for p in patterns]
        self.custom_rules = []
        for rule in agent_config.get("custom_rules", []) or []:
            try:
                self.custom_rules.append(
                    {
                        "event": rule["event"],
                        "regex": re.compile(rule["regex"]),
                        "summary": str(rule.get("summary") or ""),
                        "name": str(rule.get("name") or "custom"),
                    }
                )
            except (KeyError, re.error, TypeError) as exc:
                LOGGER.warning("忽略无效自定义规则 %r：%s", rule, exc)
        self._warned: set[str] = set()
        self._zstd = self._find_zstd()

    def _find_zstd(self) -> str | None:
        configured = str(self.config.get("zstd_path") or "").strip()
        if configured:
            return configured
        return shutil.which("zstd") or (os.path.exists("/opt/local/bin/zstd") and "/opt/local/bin/zstd") or None

    @property
    def enabled(self) -> bool:
        return bool(self.config.get("enabled", True))

    def event_enabled(self, kind: str) -> bool:
        return bool((self.config.get("events") or {}).get(kind, False))

    def matches(self, kind: str, line: str) -> bool:
        return any(pattern.search(line) for pattern in self.compiled_rules.get(kind, []))

    # ------------------------------------------------------------------ files
    def candidate_files(self) -> list[str]:  # pragma: no cover - abstract
        raise NotImplementedError

    def watch_paths(self) -> list[str]:
        """Paths worth watching with kqueue; parents are added by the watcher."""
        paths = set(self.candidate_files())
        roots: list[str] = []
        for root in self._roots():
            if os.path.exists(root):
                paths.add(root)
        for path in list(paths):
            directory = os.path.dirname(path)
            if directory and os.path.isdir(directory):
                roots.append(directory)
        paths.update(roots)
        return sorted(paths)

    def _roots(self) -> list[str]:  # pragma: no cover - abstract
        raise NotImplementedError

    def prime(self) -> None:
        """Set baseline cursors for pre-existing files without a cursor."""
        for path in self.candidate_files():
            if self.state.cursor(self.name, path) is not None:
                continue
            try:
                stat = os.stat(path)
            except OSError:
                continue
            if stat.st_size > self.max_file_bytes:
                self._warn_once(path, "文件过大，跳过（%s 字节）" % stat.st_size)
                continue
            if path.endswith((".zst", ".zstd")):
                text = self._decompress(path)
                if text is None:
                    continue
                cursor = {"kind": "zstd", "lines": self._count_complete_lines(text), "size": stat.st_size, "mtime": stat.st_mtime}
            else:
                cursor = {"kind": "text", "offset": stat.st_size, "pending": "", "inode": stat.st_ino, "mtime": stat.st_mtime}
            self.state.set_cursor(self.name, path, cursor)

    def scan(self, now: float) -> list[Event]:
        events: list[Event] = []
        files = self.candidate_files()
        for path in files:
            try:
                if os.path.getsize(path) > self.max_file_bytes:
                    self._warn_once(path, "文件过大，跳过")
                    continue
                if path.endswith((".zst", ".zstd")):
                    lines = self._read_zstd(path)
                else:
                    lines = self._read_text(path)
            except OSError as exc:
                self._warn_once(path, f"读取失败：{exc}")
                continue
            for line in lines:
                if not line.strip():
                    continue
                try:
                    events.extend(self._classify(line, path, now))
                except Exception as exc:  # 一条坏日志不能拖垮守护进程
                    self._warn_once(path + ":" + str(exc), f"解析日志行失败：{exc}")
                events.extend(self._custom_events(line, now))
        return events

    def _warn_once(self, key: str, message: str) -> None:
        if key in self._warned:
            return
        self._warned.add(key)
        LOGGER.warning("[%s] %s", self.name, message)

    @staticmethod
    def _count_complete_lines(text: str) -> int:
        if not text:
            return 0
        return text.count("\n")

    def _read_text(self, path: str) -> list[str]:
        cursor = self.state.cursor(self.name, path)
        stat = os.stat(path)
        if cursor is None:
            cursor = {"kind": "text", "offset": 0, "pending": "", "inode": stat.st_ino}
            self.state.set_cursor(self.name, path, cursor)
        elif cursor.get("kind") != "text" or cursor.get("inode") != stat.st_ino or stat.st_size < int(cursor.get("offset", 0)):
            cursor = {"kind": "text", "offset": 0, "pending": "", "inode": stat.st_ino}
            self.state.set_cursor(self.name, path, cursor)
        offset = int(cursor.get("offset", 0))
        if stat.st_size <= offset:
            cursor["mtime"] = stat.st_mtime
            return []
        with open(path, "rb") as handle:
            handle.seek(offset)
            data = handle.read(stat.st_size - offset)
        previous = str(cursor.get("pending") or "")
        cursor["offset"] = offset + len(data)
        cursor["mtime"] = stat.st_mtime
        text = previous + data.decode("utf-8", "replace")
        parts = text.split("\n")
        cursor["pending"] = parts.pop()
        self.state.dirty = True
        return parts

    def _read_zstd(self, path: str) -> list[str]:
        cursor = self.state.cursor(self.name, path)
        stat = os.stat(path)
        if cursor is None:
            cursor = {"kind": "zstd", "lines": 0, "size": 0}
            self.state.set_cursor(self.name, path, cursor)
        if cursor.get("kind") != "zstd" or stat.st_size == int(cursor.get("size", -1)):
            return []
        text = self._decompress(path)
        if text is None:
            return []
        parts = text.split("\n")
        complete = parts[:-1] if parts else []
        already = int(cursor.get("lines", 0))
        if len(complete) < already:
            already = 0
        new_lines = complete[already:]
        cursor["lines"] = len(complete)
        cursor["size"] = stat.st_size
        cursor["mtime"] = stat.st_mtime
        self.state.dirty = True
        return new_lines

    def _decompress(self, path: str) -> str | None:
        if not self._zstd:
            self._warn_once("zstd-missing", "未找到 zstd，无法读取 .zst/.zstd 日志；请安装 zstd 或在配置中设置 zstd_path")
            return None
        try:
            result = subprocess.run(
                [self._zstd, "-dc", path],
                capture_output=True,
                timeout=30,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            self._warn_once(path + ":zstd", f"zstd 解压失败：{exc}")
            return None
        if result.returncode != 0:
            self._warn_once(path + ":zstd", "zstd 解压失败：" + result.stderr.decode("utf-8", "replace")[:200])
            return None
        return result.stdout.decode("utf-8", "replace")

    # --------------------------------------------------------------- classify
    def _classify(self, line: str, path: str, now: float) -> list[Event]:  # pragma: no cover - abstract
        raise NotImplementedError

    def _custom_events(self, line: str, now: float) -> list[Event]:
        events: list[Event] = []
        for rule in self.custom_rules:
            match = rule["regex"].search(line)
            if not match:
                continue
            kind = rule["event"]
            if kind == "waiting_clear":
                events.append(Event(agent=self.name, kind="waiting", clear=True, source="custom"))
                continue
            summary = rule["summary"]
            if summary:
                try:
                    summary = summary.format(match=match.group(0), group1=match.group(1) if match.groups() else match.group(0))
                except (IndexError, KeyError, ValueError):
                    summary = rule["summary"]
            else:
                summary = match.group(1) if match.groups() else match.group(0)
            events.append(Event(agent=self.name, kind=kind, summary=one_line(summary), source="custom"))
        return events

    def make_event(self, kind: str, summary: str, **kwargs: Any) -> Event:
        return Event(agent=self.name, kind=kind, summary=one_line(summary), **kwargs)

    def safe_summary(self, text: Any, fallback: str) -> str:
        value = summarize(text, limit=100)
        return value or fallback
