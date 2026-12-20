"""Bark HTTP client with bounded exponential retry and strict URL policy."""
from __future__ import annotations

import json
import logging
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any, Mapping

from .config import normalize_bark_endpoint
from .util import redact

LOGGER = logging.getLogger("agent_bark_alert.bark")


@dataclass
class BarkResult:
    ok: bool
    attempts: int
    status: int | None = None
    message: str = ""


class BarkError(Exception):
    pass


class BarkClient:
    def __init__(self, bark_config: Mapping[str, Any]):
        server, device_key = normalize_bark_endpoint(
            str(bark_config.get("server", "https://api.day.app")),
            str(bark_config.get("device_key", "")),
        )
        self.server = server.rstrip("/")
        self.device_key = device_key
        self.group = str(bark_config.get("group", "agent-alert"))
        self.sound = str(bark_config.get("sound", "") or "")
        self.timeout = float(bark_config.get("request_timeout_seconds", 10))
        self.max_retries = int(bark_config.get("max_retries", 3))
        self.retry_base = float(bark_config.get("retry_base_seconds", 1.0))
        self.allow_insecure_localhost = bool(bark_config.get("allow_insecure_localhost", False))
        self.waiting_time_sensitive = bool(bark_config.get("waiting_time_sensitive", True))
        self.proxy = str(bark_config.get("proxy", "") or "").strip()
        self._validate_url()
        self._opener = urllib.request.build_opener()
        host = (urllib.parse.urlparse(self.server).hostname or "").lower()
        if self.proxy and host not in ("localhost", "127.0.0.1", "::1"):
            self._opener = urllib.request.build_opener(
                urllib.request.ProxyHandler({"http": self.proxy, "https": self.proxy})
            )

    def _validate_url(self) -> None:
        parsed = urllib.parse.urlparse(self.server)
        if not parsed.scheme or not parsed.hostname:
            raise BarkError("Bark 服务地址无效")
        if parsed.scheme == "https":
            return
        host = parsed.hostname.lower()
        if parsed.scheme == "http" and self.allow_insecure_localhost and host in ("localhost", "127.0.0.1", "::1"):
            return
        raise BarkError("只允许向 HTTPS Bark 服务发送请求（本机 mock 测试需显式开启 allow_insecure_localhost）")

    @property
    def push_url(self) -> str:
        if self.server.endswith("/push"):
            return self.server
        return self.server + "/push"

    def send(
        self,
        title: str,
        body: str,
        *,
        level: str | None = None,
        sound: str | None = None,
        group: str | None = None,
    ) -> BarkResult:
        if not self.device_key:
            raise BarkError("Bark device key 为空")
        payload: dict[str, Any] = {
            "device_key": self.device_key,
            "title": title,
            "body": body,
            "group": group or self.group,
        }
        if level:
            payload["level"] = level
        chosen_sound = self.sound if sound is None else sound
        if chosen_sound:
            payload["sound"] = chosen_sound
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers = {
            "Content-Type": "application/json; charset=utf-8",
            "Accept": "application/json",
            "User-Agent": "agent-bark-alert/1.0",
        }

        last_status: int | None = None
        last_message = ""
        attempts = 0
        for attempt in range(self.max_retries + 1):
            attempts = attempt + 1
            request = urllib.request.Request(self.push_url, data=data, headers=headers, method="POST")
            try:
                with self._opener.open(request, timeout=self.timeout) as response:
                    raw = response.read(64 * 1024)
                    status = int(getattr(response, "status", 200) or 200)
                    last_status = status
                    code_ok, message = self._parse_response(raw)
                    if 200 <= status < 300 and code_ok:
                        LOGGER.info("Bark push ok attempts=%s status=%s", attempts, status)
                        return BarkResult(True, attempts, status, message)
                    last_message = message or f"HTTP {status}"
                    if 200 <= status < 300 and not code_ok:
                        LOGGER.warning("Bark push rejected by server: %s", redact(last_message))
                        return BarkResult(False, attempts, status, last_message)
                    if not self._retryable(status):
                        LOGGER.warning("Bark push failed (non-retryable) status=%s message=%s", status, redact(message))
                        return BarkResult(False, attempts, status, last_message)
            except urllib.error.HTTPError as exc:
                last_status = int(exc.code)
                last_message = f"HTTP {exc.code}"
                try:
                    raw = exc.read(4096)
                    code_ok, parsed = self._parse_response(raw)
                    if parsed and not code_ok:
                        last_message = f"HTTP {exc.code}: {parsed}"
                except Exception:
                    pass
                if not self._retryable(last_status):
                    LOGGER.warning("Bark push failed (non-retryable) %s", last_message)
                    return BarkResult(False, attempts, last_status, last_message)
            except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
                last_message = redact(str(exc))
                last_status = None

            if attempt < self.max_retries:
                delay = self.retry_base * (2 ** attempt)
                LOGGER.warning(
                    "Bark push failed attempt=%s/%s: %s; retrying in %.2fs",
                    attempts,
                    self.max_retries + 1,
                    redact(last_message),
                    delay,
                )
                time.sleep(delay)

        LOGGER.error("Bark push gave up after %s attempts: %s", attempts, redact(last_message))
        return BarkResult(False, attempts, last_status, last_message)

    @staticmethod
    def _parse_response(raw: bytes) -> tuple[bool, str]:
        if not raw:
            return True, ""
        text = raw.decode("utf-8", "replace")
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError:
            return True, text[:200]
        if isinstance(parsed, dict):
            if parsed.get("code") not in (None, 200, 0, "200"):
                return False, str(parsed.get("message") or text[:200])
            return True, str(parsed.get("message") or "")
        return True, text[:200]

    @staticmethod
    def _retryable(status: int) -> bool:
        return status == 429 or status >= 500
