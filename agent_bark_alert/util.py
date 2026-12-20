"""Small shared helpers: paths, permissions, redaction, atomic writes."""
from __future__ import annotations

import json
import os
import re
import tempfile
import time
from typing import Any, Iterable, Mapping


SECRET_VALUE_RE = re.compile(r"(?i)\b([A-Za-z0-9_-]{24,})\b")
KEY_VALUE_RE = re.compile(
    r"(?i)\b(api[_-]?key|access[_-]?token|refresh[_-]?token|token|secret|password|passwd|authorization|device[_-]?key)\b"
    r"\s*[:=]\s*([^\s,;\"']+)"
)
BEARER_RE = re.compile(r"(?i)bearer\s+[A-Za-z0-9._~+/=-]+")
SK_RE = re.compile(r"\bsk-[A-Za-z0-9_-]{8,}\b")
URL_TOKEN_RE = re.compile(r"(?i)([?&](?:key|token|api_key|device_key)=)([^&\s]+)")


def expand_path(path: str) -> str:
    """Expand ~ and environment variables, returning an absolute path."""
    return os.path.abspath(os.path.expanduser(os.path.expandvars(str(path))))


def ensure_private_dir(path: str, mode: int = 0o700) -> None:
    os.makedirs(path, mode=mode, exist_ok=True)
    try:
        os.chmod(path, mode)
    except OSError:
        pass


def redact(text: Any, secrets: Iterable[str] = ()) -> str:
    """Remove credential-looking material before it reaches logs or Bark."""
    if text is None:
        return ""
    value = str(text)
    for secret in secrets:
        if secret:
            value = value.replace(str(secret), "***")
    value = KEY_VALUE_RE.sub(lambda m: f"{m.group(1)}=***", value)
    value = BEARER_RE.sub("Bearer ***", value)
    value = SK_RE.sub("sk-***", value)
    value = URL_TOKEN_RE.sub(lambda m: f"{m.group(1)}***", value)
    value = SECRET_VALUE_RE.sub("***", value)
    return value


def one_line(text: Any) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def summarize(text: Any, secrets: Iterable[str] = (), limit: int = 100) -> str:
    """One-line, redacted, length-limited summary for Bark body."""
    value = one_line(redact(text, secrets))
    if len(value) > limit:
        value = value[: max(0, limit - 1)].rstrip() + "…"
    return value


def atomic_write_json(path: str, data: Mapping[str, Any], mode: int | None = None) -> None:
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".tmp-", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2, sort_keys=True)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        if mode is not None:
            os.chmod(tmp, mode)
        os.replace(tmp, path)
    finally:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass


def append_jsonl(path: str, record: Mapping[str, Any]) -> None:
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
        handle.flush()


def local_iso(ts: float | None = None) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(ts if ts is not None else time.time()))
