"""Command line interface."""
from __future__ import annotations

import argparse
import copy
import getpass
import json
import logging
import os
import signal
import sys
import threading
import time

from . import __version__
from .bark import BarkClient, BarkError, BarkResult
from .config import DEFAULT_CONFIG, ConfigError, default_config_path, load_config, normalize_bark_endpoint
from .runner import Daemon
from .state import StateStore
from .util import append_jsonl, atomic_write_json, ensure_private_dir, expand_path, local_iso

LOGGER = logging.getLogger("agent_bark_alert")


def _add_config(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--config", help="配置文件路径（默认 ~/.config/agent-bark-alert/config.json）")


def _path(args: argparse.Namespace) -> str:
    return expand_path(args.config or default_config_path())


def _setup_logging(config: dict, verbose: bool = False) -> None:
    log_file = expand_path(str(config.get("log_file", "~/Library/Logs/agent-bark-alert/agent-bark-alert.log")))
    ensure_private_dir(os.path.dirname(log_file))
    root = logging.getLogger()
    root.handlers.clear()
    root.setLevel(logging.DEBUG if verbose else logging.INFO)
    formatter = logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s")
    from logging.handlers import RotatingFileHandler

    file_handler = RotatingFileHandler(log_file, maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    file_handler.setFormatter(formatter)
    root.addHandler(file_handler)
    if verbose or sys.stderr.isatty():
        stream_handler = logging.StreamHandler()
        stream_handler.setFormatter(formatter)
        root.addHandler(stream_handler)
    permission_warning = config.get("_permission_warning")
    if permission_warning:
        LOGGER.warning(permission_warning)


def _print_result(result: BarkResult) -> int:
    if result.ok:
        print(f"推送成功（HTTP {result.status}，尝试 {result.attempts} 次）")
        return 0
    print(f"推送失败（尝试 {result.attempts} 次，状态 {result.status}）：{result.message}")
    return 1


def cmd_init(args: argparse.Namespace) -> int:
    path = _path(args)
    if os.path.exists(path) and not args.force:
        print(f"配置文件已存在：{path}\n如确认覆盖请加 --force（会保留旧文件备份）。", file=sys.stderr)
        return 1
    config = copy.deepcopy(DEFAULT_CONFIG)
    server = args.server
    key = args.key
    if args.key_stdin:
        key = sys.stdin.readline().strip()
    if not key and sys.stdin.isatty() and not args.server:
        entered = input(f"Bark 服务地址 [{config['bark']['server']}]: ").strip()
        server = entered or config["bark"]["server"]
    server = server or config["bark"]["server"]
    server, key = normalize_bark_endpoint(server, key)
    if not key and sys.stdin.isatty():
        key = getpass.getpass("Bark device key: ").strip()
        server, key = normalize_bark_endpoint(server, key)
    if not key:
        print("未提供 Bark device key。可用 --key、--key-stdin 或交互式输入。", file=sys.stderr)
        return 1
    if args.group:
        config["bark"]["group"] = args.group
    if args.sound:
        config["bark"]["sound"] = args.sound
    if args.allow_insecure_localhost:
        config["bark"]["allow_insecure_localhost"] = True
    config["bark"]["server"] = server
    config["bark"]["device_key"] = key

    # 覆盖前保留旧配置备份（权限沿用 600）。
    if os.path.exists(path):
        backup = path + ".bak"
        try:
            os.replace(path, backup)
            os.chmod(backup, 0o600)
            print(f"旧配置已备份到：{backup}")
        except OSError as exc:
            print(f"无法备份旧配置：{exc}", file=sys.stderr)
            return 1
    ensure_private_dir(os.path.dirname(path))
    atomic_write_json(path, config, mode=0o600)
    os.chmod(path, 0o600)
    print(f"配置已写入：{path}（权限 600）")
    if args.no_test:
        print("已跳过测试推送。")
        return 0
    try:
        client = BarkClient(config["bark"])
    except BarkError as exc:
        print(f"Bark 配置校验失败：{exc}", file=sys.stderr)
        return 2
    print("正在发送测试推送…")
    result = client.send("[测试] Agent 状态推送", "这是一条测试推送，说明 Bark 配置正常。")
    return _print_result(result)


def cmd_test_push(args: argparse.Namespace) -> int:
    try:
        config = load_config(_path(args), require_key=True)
        client = BarkClient(config["bark"])
    except (ConfigError, BarkError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    title = args.title or "[测试] Agent 状态推送"
    body = args.body or "这是一条测试推送，说明 Bark 配置正常。"
    result = client.send(title, body)
    if config.get("record_pushes", True):
        try:
            store = StateStore(expand_path(str(config.get("state_dir", "~/.local/state/agent-bark-alert"))))
            append_jsonl(
                store.push_records_path,
                {
                    "timestamp": time.time(),
                    "time": local_iso(),
                    "agent": "test",
                    "kind": "test",
                    "title": title,
                    "body": body,
                    "group": str(config.get("bark", {}).get("group") or "agent-alert"),
                    "level": "active",
                    "ok": result.ok,
                    "attempts": result.attempts,
                    "status": result.status,
                    "message": result.message,
                },
            )
        except OSError as exc:
            LOGGER.warning("无法写入测试推送记录：%s", exc)
    return _print_result(result)


def cmd_validate(args: argparse.Namespace) -> int:
    try:
        config = load_config(_path(args), require_key=False)
    except ConfigError as exc:
        print(f"配置无效：{exc}", file=sys.stderr)
        return 1
    print(f"配置有效：{config['_config_path']}")
    if not config["bark"].get("device_key"):
        print("提示：bark.device_key 为空，运行前需在 init 或配置文件中填写。")
    if config.get("_permission_warning"):
        print("警告：" + config["_permission_warning"])
    print("Agent 开关：" + json.dumps({name: cfg.get("enabled", True) for name, cfg in config["agents"].items()}, ensure_ascii=False))
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    try:
        config = load_config(_path(args), require_key=False)
    except ConfigError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    store = StateStore(expand_path(str(config.get("state_dir", "~/.local/state/agent-bark-alert"))))
    from .engine import Engine

    engine = Engine(config, store)
    payload = engine.status()
    payload["config_path"] = config["_config_path"]
    payload["quiet_hours"] = config.get("quiet_hours")
    payload["agents"] = {
        name: {"enabled": cfg.get("enabled"), "events": cfg.get("events")}
        for name, cfg in config.get("agents", {}).items()
    }
    if store.push_records_path and os.path.exists(store.push_records_path):
        payload["push_records"] = store.push_records_path
    print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))
    return 0


def cmd_pause(args: argparse.Namespace) -> int:
    try:
        config = load_config(_path(args), require_key=False)
    except ConfigError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    store = StateStore(expand_path(str(config.get("state_dir", "~/.local/state/agent-bark-alert"))))
    store.set_paused(args.command == "pause")
    print("已暂停监控推送（仍记录状态与游标）。" if args.command == "pause" else "已恢复监控推送。")
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    try:
        config = load_config(_path(args), require_key=True)
    except ConfigError as exc:
        print(f"配置错误：{exc}", file=sys.stderr)
        return 2
    _setup_logging(config, verbose=args.verbose)
    LOGGER.info("agent-bark-alert %s 启动", __version__)
    if config.get("_permission_warning"):
        LOGGER.warning(config["_permission_warning"])
    stop_event = threading.Event()

    def handle_signal(signum: int, _frame: object) -> None:
        LOGGER.info("收到信号 %s，准备退出", signum)
        stop_event.set()

    for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        try:
            signal.signal(sig, handle_signal)
        except (ValueError, OSError):
            pass
    daemon = Daemon(config)
    try:
        return daemon.run(stop_event=stop_event, once=args.once)
    except Exception:
        LOGGER.exception("监控进程异常退出")
        return 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="agent-bark-alert", description="监控 Codex / Trae / DSH 状态并通过 Bark 推送")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    init = sub.add_parser("init", help="交互式初始化配置并发送测试推送")
    _add_config(init)
    init.add_argument("--server", help="Bark 服务地址，例如 https://api.day.app")
    init.add_argument("--key", help="Bark device key（不推荐，建议交互输入或 --key-stdin）")
    init.add_argument("--key-stdin", action="store_true", help="从标准输入读取一行作为 device key")
    init.add_argument("--group", help="Bark 分组，默认 agent-alert")
    init.add_argument("--sound", help="Bark 提示音名称，留空使用默认")
    init.add_argument("--no-test", action="store_true", help="不发送测试推送")
    init.add_argument("--force", action="store_true", help="覆盖已有配置（旧配置备份为 .bak）")
    init.add_argument("--allow-insecure-localhost", action="store_true", help="仅测试用：允许 http://127.0.0.1")
    init.set_defaults(func=cmd_init)

    test_push = sub.add_parser("test-push", help="发送一条测试推送")
    _add_config(test_push)
    test_push.add_argument("--title")
    test_push.add_argument("--body")
    test_push.set_defaults(func=cmd_test_push)

    validate = sub.add_parser("validate", help="校验配置")
    _add_config(validate)
    validate.set_defaults(func=cmd_validate)

    status = sub.add_parser("status", help="查看运行状态（不输出 key）")
    _add_config(status)
    status.set_defaults(func=cmd_status)

    for name, func in (("pause", cmd_pause), ("resume", cmd_pause)):
        p = sub.add_parser(name, help="暂停/恢复推送")
        _add_config(p)
        p.set_defaults(func=func)

    run = sub.add_parser("run", help="前台运行监控守护进程")
    _add_config(run)
    run.add_argument("--once", action="store_true", help="初始化基线后扫描一次并退出")
    run.add_argument("--verbose", action="store_true", help="同时输出到终端")
    run.set_defaults(func=cmd_run)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
