"""Test helpers: temporary configs, mock Bark server, log fixtures."""
from __future__ import annotations

import copy
import json
import os
import shutil
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from agent_bark_alert.config import DEFAULT_CONFIG, validate_config
from agent_bark_alert.util import atomic_write_json

TEST_KEY = "TEST_DEVICE_KEY_PLACEHOLDER"


class _MockHandler(BaseHTTPRequestHandler):
    def do_POST(self):  # noqa: N802
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length)
        try:
            payload = json.loads(raw.decode("utf-8"))
        except Exception:
            payload = {"_raw": raw.decode("utf-8", "replace")}
        mock = self.server.mock
        with mock.lock:
            mock.requests.append({"path": self.path, "payload": payload, "headers": dict(self.headers)})
            fail = mock.fail_remaining > 0
            if fail:
                mock.fail_remaining -= 1
            status = 503 if fail else mock.status
            code = 503 if fail else mock.response_code
            message = "busy" if fail else mock.message
        body = json.dumps({"code": code, "message": message}).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args):
        return


class MockBarkServer:
    def __init__(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), _MockHandler)
        self.server.daemon_threads = True
        self.lock = threading.Lock()
        self.requests: list[dict[str, Any]] = []
        self.fail_remaining = 0
        self.status = 200
        self.response_code = 200
        self.message = "success"
        self.server.mock = self
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server.server_address[1]}"

    def start(self) -> "MockBarkServer":
        self.thread.start()
        time.sleep(0.05)
        return self

    def stop(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)

    def __enter__(self) -> "MockBarkServer":
        return self.start()

    def __exit__(self, *_exc) -> None:
        self.stop()


def deep_update(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            deep_update(base[key], value)
        else:
            base[key] = copy.deepcopy(value)
    return base


WORKBUDDY_PROVIDER_ERROR_LINE = json.dumps(
    {
        "id": "wb-assistant-error",
        "type": "message",
        "role": "assistant",
        "status": "incomplete",
        "content": [{"type": "output_text", "text": "404 Model not supported"}],
        "providerData": {
            "error": {"message": '404 Model "gpt-6sol" is not supported', "status": 404}
        },
        "sessionId": "wb-session-1",
    },
    ensure_ascii=False,
)
WORKBUDDY_DONE_LINE = json.dumps(
    {
        "type": "acp-terminal-state",
        "stopReason": "end_turn",
        "timestamp": 1797690030000,
        "cwd": "/Users/<you>/WorkBuddy/demo",
    },
    ensure_ascii=False,
)
WORKBUDDY_TERMINAL_ERROR_LINE = json.dumps(
    {
        "type": "acp-terminal-state",
        "stopReason": "error",
        "message": "模型调用失败",
        "timestamp": 1797690040000,
        "cwd": "/Users/<you>/WorkBuddy/demo",
    },
    ensure_ascii=False,
)
WORKBUDDY_WAITING_LINE = json.dumps(
    {
        "type": "permission_request",
        "toolName": "Bash",
        "reason": "执行 npm install",
        "id": "wb-approval-1",
        "sessionId": "wb-session-1",
    },
    ensure_ascii=False,
)
WORKBUDDY_CLEAR_LINE = json.dumps(
    {"type": "function_call_result", "callId": "c1", "name": "Bash", "sessionId": "wb-session-1"},
    ensure_ascii=False,
)

def make_config(tmpdir: str, server_url: str, **overrides: Any) -> dict[str, Any]:
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    cfg["bark"].update(
        {
            "server": server_url,
            "device_key": TEST_KEY,
            "allow_insecure_localhost": True,
            "retry_base_seconds": 0.01,
        }
    )
    cfg["state_dir"] = os.path.join(tmpdir, "state")
    cfg["log_file"] = os.path.join(tmpdir, "agent-bark-alert.log")
    cfg["record_pushes"] = True
    codex = cfg["agents"]["codex"]
    codex["paths"] = {
        "sessions_dirs": [os.path.join(tmpdir, "codex", "sessions")],
        "desktop_logs_dir": os.path.join(tmpdir, "codex", "desktop-logs"),
    }
    cfg["agents"]["trae"]["paths"] = {"logs_dir": os.path.join(tmpdir, "trae", "logs")}
    cfg["agents"]["dsh"]["paths"] = {"sessions_dir": os.path.join(tmpdir, "dsh", "sessions")}
    cfg["agents"]["workbuddy"]["paths"] = {"projects_dirs": [os.path.join(tmpdir, "workbuddy", "projects")]}
    cfg["dedup"] = {
        "cooldown_seconds": 300,
        "storm_window_seconds": 300,
        "error_debounce_seconds": 1,
        "done_debounce_seconds": 0.5,
    }
    deep_update(cfg, overrides)
    validate_config(cfg, require_key=False)
    return cfg


def write_config(cfg: dict[str, Any], path: str) -> str:
    clean = {key: value for key, value in cfg.items() if not key.startswith("_")}
    atomic_write_json(path, clean, mode=0o600)
    return path


def read_push_records(state_dir: str) -> list[dict[str, Any]]:
    path = os.path.join(state_dir, "push-records.jsonl")
    if not os.path.exists(path):
        return []
    records = []
    with open(path, "r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                try:
                    records.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
    return records


def wait_for(predicate, timeout: float = 10.0, interval: float = 0.05) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(interval)
    return bool(predicate())


# ---- real observed line/record samples (kept small and sanitized) ----

CODEX_ERROR_LINE = json.dumps(
    {
        "timestamp": "2026-12-14T04:52:14.744Z",
        "type": "event_msg",
        "payload": {
            "type": "task_complete",
            "root_turn_id": "turn-1",
            "turn_id": "turn-1",
            "last_agent_message": None,
            "error": {
                "message": "unexpected status 503 Service Unavailable, url: https://api.example.invalid/v1/responses",
                "codex_error_info": {"http_connection_failed": {"http_status_code": 503}},
            },
            "started_at": 1797223891,
            "completed_at": 1797223934,
            "duration_ms": 42913,
        },
    },
    ensure_ascii=False,
)

CODEX_DONE_LINE = json.dumps(
    {
        "timestamp": "2026-12-14T04:55:14.744Z",
        "type": "event_msg",
        "payload": {
            "type": "task_complete",
            "turn_id": "turn-2",
            "last_agent_message": None,
            "error": None,
        },
    },
    ensure_ascii=False,
)

CODEX_APPROVAL_LINE = json.dumps(
    {
        "timestamp": "2026-12-20T00:00:00.000Z",
        "type": "event_msg",
        "payload": {
            "type": "exec_approval_request",
            "thread_id": "thread-1",
            "call_id": "call-approval-1",
            "command": ["npm", "install"],
            "reason": "需要安装依赖",
        },
    },
    ensure_ascii=False,
)

CODEX_DESKTOP_RESPONSE_LINE = (
    "2026-12-20T00:00:05.000Z info [host-app-server-manager] Sending server response id=9 "
    "method=item/commandExecution/requestApproval response={\"decision\":\"accept\"}"
)

TRAE_WAITING_LINE = (
    '2026-12-20T00:00:00.000+08:00 [info] [trae-chat-core] [MessageInput][input-bar-state] '
    '{"sessionId":"trae-session-1","appType":"lite","showInputBar":false,"hasAnyConfirmModal":true}'
)
TRAE_CLEAR_LINE = (
    '2026-12-20T00:00:05.000+08:00 [info] [trae-chat-core] [MessageInput][input-bar-state] '
    '{"sessionId":"trae-session-1","appType":"lite","showInputBar":false,"hasAnyConfirmModal":false}'
)
TRAE_ERROR_LINE = (
    '2026-12-20T00:00:10.000+08:00 [info] [ai-chat][ai-chat][☕] event:  cn_session_usage_tail ; '
    'params:  {"action":"request_fail","session_id":"trae-session-1",'
    '"user_message_id":"u1","agent_message_id":"a1","reason":"empty_result","source":"hover"}'
)

DSH_ASKED_LINE = json.dumps(
    {"type": "approval/asked", "seq": 30, "time": 1797690000000, "data": {"id": "approval-1", "toolName": "bash", "reason": "执行 npm install"}},
    ensure_ascii=False,
)
DSH_DECIDED_LINE = json.dumps(
    {"type": "approval/decided", "seq": 31, "time": 1797690001000, "data": {"id": "approval-1", "outcome": "allow"}},
    ensure_ascii=False,
)
DSH_ERROR_LINE = json.dumps(
    {
        "type": "turn/end",
        "seq": 40,
        "time": 1797690010000,
        "data": {"turn": 1, "reason": {"kind": "error", "error": {"code": "LLM_ERROR", "message": "API 返回 503，任务已停止"}}},
    },
    ensure_ascii=False,
)
DSH_DONE_LINE = json.dumps(
    {"type": "turn/end", "seq": 41, "time": 1797690020000, "data": {"turn": 2, "reason": {"kind": "completed"}}},
    ensure_ascii=False,
)


def compress_zstd(text: str, path: str) -> None:
    zstd = shutil.which("zstd") or "/opt/local/bin/zstd"
    if not os.path.exists(zstd):
        raise RuntimeError("zstd not available")
    import subprocess

    os.makedirs(os.path.dirname(path), exist_ok=True)
    result = subprocess.run([zstd, "-q", "-f", "-o", path], input=text.encode("utf-8"), check=False)
    if result.returncode != 0:
        raise RuntimeError("zstd compression failed")


def decompress_zstd(path: str) -> str:
    zstd = shutil.which("zstd") or "/opt/local/bin/zstd"
    import subprocess

    return subprocess.run([zstd, "-dc", path], capture_output=True, check=True).stdout.decode("utf-8")
