"""Configuration loading, defaults and validation."""
from __future__ import annotations

import copy
import json
import os
import re
import stat
import urllib.parse
from typing import Any, Mapping

from .util import expand_path


DEFAULT_CONFIG_PATH = "~/.config/agent-bark-alert/config.json"
BARK_KEY_SEGMENT_RE = re.compile(r"^[A-Za-z0-9]{22}$")


def normalize_bark_endpoint(server: str, device_key: str) -> tuple[str, str]:
    """Accept Bark URLs like https://api.day.app/<device-key> and split them.

    The standard Bark API expects a base server plus a device_key field.  Users
    often paste the URL shown by the Bark app, which contains the key in the
    path.  If the path is a single 22-char key (or equals the provided key),
    move it to device_key and return the base URL.  Paths such as /push or a
    self-hosted prefix are left untouched.
    """
    server = str(server or "").strip()
    device_key = str(device_key or "").strip()
    try:
        parsed = urllib.parse.urlparse(server)
    except ValueError:
        return server, device_key
    if not parsed.scheme or not parsed.netloc:
        return server, device_key
    path = parsed.path.rstrip("/")
    if not path or path == "/push":
        return server, device_key
    segment = path.lstrip("/")
    if "/" in segment:
        return server, device_key
    key_like = bool(BARK_KEY_SEGMENT_RE.match(segment))
    if device_key and segment == device_key:
        key_like = True
    if not key_like:
        return server, device_key
    if not device_key:
        device_key = segment
    base = urllib.parse.urlunparse((parsed.scheme, parsed.netloc, "", "", "", ""))
    return base, device_key

DEFAULT_RULES: dict[str, dict[str, list[str]]] = {
    "codex": {
        # 结构判定见 adapters/codex.py；这些正则是“是否值得 JSON 解析”的预筛，也可由用户增删。
        "error": [r'"type"\s*:\s*"task_complete".*"error"\s*:\s*\{'],
        "waiting": [
            r'"type"\s*:\s*"exec_approval_request"',
            r'"type"\s*:\s*"apply_patch_approval_request"',
            r'"type"\s*:\s*"request_permissions"',
            r"Received server request.*item/(?:commandExecution|fileChange|permissions)/requestApproval",
        ],
        "waiting_clear": [
            r"Sending server response.*method=item/(?:commandExecution|fileChange|permissions)/requestApproval",
            r'"type"\s*:\s*"(?:exec_command_begin|patch_apply_begin|task_complete|turn_aborted)"',
        ],
        "done": [r'"type"\s*:\s*"task_complete".*"error"\s*:\s*null'],
    },
    "trae": {
        "error": [
            r'cn_session_usage_tail.*"action"\s*:\s*"request_fail".*'
            r'"reason"\s*:\s*"(?:empty_result|error|failed|timeout|network_error)"'
        ],
        "waiting": [r'\[MessageInput\]\[input-bar-state\].*"hasAnyConfirmModal"\s*:\s*true'],
        "waiting_clear": [r'\[MessageInput\]\[input-bar-state\].*"hasAnyConfirmModal"\s*:\s*false'],
        "done": [],
    },
    "dsh": {
        "error": [r'"type"\s*:\s*"turn/end".*"kind"\s*:\s*"error"'],
        "waiting": [r'"type"\s*:\s*"approval/asked"'],
        "waiting_clear": [r'"type"\s*:\s*"turn/end"', r'"type"\s*:\s*"approval/decided"'],
        "done": [r'"type"\s*:\s*"turn/end".*"kind"\s*:\s*"completed"'],
    },
    "workbuddy": {
        "error": [
            r'"type"\s*:\s*"acp-terminal-state".*"stopReason"\s*:\s*"error"',
            r'"providerData"\s*:\s*\{.*"error"\s*:',
        ],
        "waiting": [
            r'"type"\s*:\s*"(?:permission_request|permission-request|permissionRequest|permission/request|acp-permission-request|acp-permission-requested)"'
        ],
        "waiting_clear": [
            r'"type"\s*:\s*"(?:message|function_call|function_call_result|acp-terminal-state)"'
        ],
        "done": [
            r'"type"\s*:\s*"acp-terminal-state".*"stopReason"\s*:\s*"end_turn"'
        ],
    },
}

DEFAULT_CONFIG: dict[str, Any] = {
    "config_version": 1,
    "bark": {
        "server": "https://api.day.app",
        "device_key": "",
        "group": "agent-alert",
        "sound": "",
        "waiting_time_sensitive": True,
        "request_timeout_seconds": 10,
        "max_retries": 3,
        "retry_base_seconds": 1.0,
        "allow_insecure_localhost": False,
        "proxy": "",
    },
    "agents": {
        "codex": {
            "enabled": True,
            "events": {"error": True, "waiting": True, "done": False},
            "paths": {
                "sessions_dirs": ["~/.codex/sessions", "~/.codex/archived_sessions"],
                "desktop_logs_dir": "~/Library/Logs/com.openai.codex",
            },
            "recent_days": 7,
            "custom_rules": [],
        },
        "trae": {
            "enabled": True,
            "events": {"error": True, "waiting": True, "done": False},
            "paths": {"logs_dir": "~/Library/Application Support/Trae CN/logs"},
            "recent_days": 7,
            "custom_rules": [],
        },
        "dsh": {
            "enabled": True,
            "events": {"error": True, "waiting": True, "done": False},
            "paths": {"sessions_dir": "~/.dsh/sessions"},
            "recent_days": 14,
            "custom_rules": [],
        },
        "workbuddy": {
            "enabled": True,
            "events": {"error": True, "waiting": False, "done": False},
            "paths": {
                "projects_dirs": ["~/.workbuddy/projects", "~/.workbuddy-ai/projects"],
            },
            "recent_days": 14,
            "custom_rules": [],
        },
    },
    "rules": copy.deepcopy(DEFAULT_RULES),
    "dedup": {
        "cooldown_seconds": 300,
        "storm_window_seconds": 300,
        "error_debounce_seconds": 3,
        "done_debounce_seconds": 1,
    },
    "quiet_hours": {
        "enabled": False,
        "start": "23:30",
        "end": "07:00",
        "mode": "waiting_only",
    },
    "poll_interval_seconds": 2.0,
    "safety_poll_seconds": 30.0,
    "state_dir": "~/.local/state/agent-bark-alert",
    "log_file": "~/Library/Logs/agent-bark-alert/agent-bark-alert.log",
    "record_pushes": True,
    "zstd_path": "",
    "max_file_bytes": 50 * 1024 * 1024,
}


class ConfigError(Exception):
    pass


def _merge(base: Any, override: Any) -> Any:
    if isinstance(base, dict) and isinstance(override, dict):
        result = copy.deepcopy(base)
        for key, value in override.items():
            if key in result:
                result[key] = _merge(result[key], value)
            else:
                result[key] = copy.deepcopy(value)
        return result
    return copy.deepcopy(override)


def default_config_path() -> str:
    return expand_path(os.environ.get("AGENT_BARK_CONFIG") or DEFAULT_CONFIG_PATH)


def load_config(path: str | None = None, require_key: bool = True) -> dict[str, Any]:
    config_path = expand_path(path or default_config_path())
    if not os.path.exists(config_path):
        raise ConfigError(
            f"配置文件不存在：{config_path}\n请先运行：agent-bark-alert init"
        )
    try:
        with open(config_path, "r", encoding="utf-8") as handle:
            raw = json.load(handle)
    except json.JSONDecodeError as exc:
        raise ConfigError(f"配置文件不是合法 JSON：{config_path}（第 {exc.lineno} 行：{exc.msg}）") from exc
    except OSError as exc:
        raise ConfigError(f"无法读取配置文件：{config_path}：{exc}") from exc
    if not isinstance(raw, dict):
        raise ConfigError("配置文件顶层必须是 JSON 对象")
    config = _merge(DEFAULT_CONFIG, raw)
    bark = config.get("bark")
    if isinstance(bark, dict):
        server, key = normalize_bark_endpoint(str(bark.get("server", "")), str(bark.get("device_key", "")))
        bark["server"] = server
        bark["device_key"] = key
    validate_config(config, require_key=require_key)
    config["_config_path"] = config_path
    try:
        mode = stat.S_IMODE(os.stat(config_path).st_mode)
        config["_config_mode"] = mode
        if mode & 0o077:
            config["_permission_warning"] = (
                f"配置文件权限为 {oct(mode)}，建议执行 chmod 600 {config_path}"
            )
    except OSError:
        config["_config_mode"] = None
    return config


def validate_config(config: Mapping[str, Any], require_key: bool = True) -> None:
    bark = config.get("bark")
    if not isinstance(bark, dict):
        raise ConfigError("配置项 bark 必须是对象")
    key = bark.get("device_key", "")
    if not isinstance(key, str):
        raise ConfigError("bark.device_key 必须是字符串")
    if require_key and not key.strip():
        raise ConfigError(
            "尚未配置 Bark device key。请运行 `agent-bark-alert init`，或编辑配置文件 bark.device_key。"
        )
    if "\n" in key or "\r" in key:
        raise ConfigError("bark.device_key 不能包含换行")
    _validate_server(str(bark.get("server", "")), bool(bark.get("allow_insecure_localhost", False)))
    proxy = bark.get("proxy", "")
    if not isinstance(proxy, str):
        raise ConfigError("bark.proxy 必须是字符串")
    proxy = proxy.strip()
    if proxy:
        parsed_proxy = urllib.parse.urlparse(proxy)
        if parsed_proxy.scheme not in ("http", "https") or not parsed_proxy.hostname:
            raise ConfigError("bark.proxy 必须是 http:// 或 https:// 代理地址，例如 http://127.0.0.1:7890")
    if not isinstance(bark.get("max_retries"), int) or bark["max_retries"] < 0 or bark["max_retries"] > 11:
        raise ConfigError("bark.max_retries 必须是 0-11 的整数")
    if not isinstance(bark.get("request_timeout_seconds"), (int, float)) or bark["request_timeout_seconds"] <= 0:
        raise ConfigError("bark.request_timeout_seconds 必须大于 0")

    agents = config.get("agents")
    if not isinstance(agents, dict):
        raise ConfigError("配置项 agents 必须是对象")
    for name in ("codex", "trae", "dsh", "workbuddy"):
        agent = agents.get(name)
        if not isinstance(agent, dict):
            raise ConfigError(f"缺少 agents.{name} 配置")
        events = agent.get("events")
        if not isinstance(events, dict):
            raise ConfigError(f"agents.{name}.events 必须是对象")
        for kind in ("error", "waiting", "done"):
            if not isinstance(events.get(kind), bool):
                raise ConfigError(f"agents.{name}.events.{kind} 必须是 true/false")
        if not isinstance(agent.get("recent_days", 1), (int, float)) or agent.get("recent_days", 1) <= 0:
            raise ConfigError(f"agents.{name}.recent_days 必须大于 0")
        _compile_custom_rules(agent.get("custom_rules", []), name)

    rules = config.get("rules")
    if not isinstance(rules, dict):
        raise ConfigError("配置项 rules 必须是对象")
    for agent, kinds in rules.items():
        if not isinstance(kinds, dict):
            raise ConfigError(f"rules.{agent} 必须是对象")
        for kind, patterns in kinds.items():
            if kind not in ("error", "waiting", "waiting_clear", "done"):
                raise ConfigError(f"rules.{agent}.{kind} 不是支持的事件类型")
            if not isinstance(patterns, list):
                raise ConfigError(f"rules.{agent}.{kind} 必须是正则字符串数组")
            for pattern in patterns:
                _compile_regex(pattern, f"rules.{agent}.{kind}")

    dedup = config.get("dedup")
    if not isinstance(dedup, dict):
        raise ConfigError("配置项 dedup 必须是对象")
    for key in ("cooldown_seconds", "storm_window_seconds", "error_debounce_seconds", "done_debounce_seconds"):
        if not isinstance(dedup.get(key), (int, float)) or dedup[key] < 0:
            raise ConfigError(f"dedup.{key} 必须是非负数")

    quiet = config.get("quiet_hours")
    if not isinstance(quiet, dict):
        raise ConfigError("配置项 quiet_hours 必须是对象")
    if quiet.get("mode") not in ("silent", "waiting_only"):
        raise ConfigError("quiet_hours.mode 只能是 silent 或 waiting_only")
    for key in ("start", "end"):
        if not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", str(quiet.get(key, ""))):
            raise ConfigError(f"quiet_hours.{key} 必须是 HH:MM（24 小时制）")

    for key in ("poll_interval_seconds", "safety_poll_seconds"):
        if not isinstance(config.get(key), (int, float)) or config[key] < 2:
            raise ConfigError(f"{key} 必须 >= 2 秒")
    if not isinstance(config.get("max_file_bytes"), int) or config["max_file_bytes"] <= 0:
        raise ConfigError("max_file_bytes 必须是正整数")


def _compile_regex(pattern: Any, label: str) -> re.Pattern:
    if not isinstance(pattern, str) or not pattern:
        raise ConfigError(f"{label} 中的正则必须是非空字符串")
    try:
        return re.compile(pattern)
    except re.error as exc:
        raise ConfigError(f"{label} 正则无法编译：{pattern!r}：{exc}") from exc


def _compile_custom_rules(rules: Any, agent: str) -> list[dict[str, Any]]:
    if not isinstance(rules, list):
        raise ConfigError(f"agents.{agent}.custom_rules 必须是数组")
    result = []
    for index, rule in enumerate(rules):
        if not isinstance(rule, dict):
            raise ConfigError(f"agents.{agent}.custom_rules[{index}] 必须是对象")
        event = rule.get("event")
        if event not in ("error", "waiting", "waiting_clear", "done"):
            raise ConfigError(f"agents.{agent}.custom_rules[{index}].event 只能是 error/waiting/waiting_clear/done")
        try:
            compiled = _compile_regex(rule.get("regex"), f"agents.{agent}.custom_rules[{index}].regex")
        except ConfigError:
            raise
        result.append(
            {
                "event": event,
                "regex": compiled,
                "summary": str(rule.get("summary") or ""),
                "name": str(rule.get("name") or f"custom-{index}"),
            }
        )
    return result


def _validate_server(server: str, allow_insecure_localhost: bool) -> None:
    parsed = urllib.parse.urlparse(server)
    if not parsed.scheme or not parsed.hostname:
        raise ConfigError("bark.server 必须是完整 URL，例如 https://api.day.app")
    host = (parsed.hostname or "").lower()
    if parsed.scheme == "https":
        return
    if parsed.scheme == "http" and allow_insecure_localhost and host in ("localhost", "127.0.0.1", "::1"):
        return
    raise ConfigError(
        "bark.server 只允许 HTTPS；本机 mock 测试可在配置中设置 "
        "bark.allow_insecure_localhost=true 后使用 http://127.0.0.1:<端口>"
    )
