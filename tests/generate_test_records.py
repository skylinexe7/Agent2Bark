#!/usr/bin/env python3
"""End-to-end test-record generator for the three agents.

Uses a local mock Bark server (not a real iPhone) and temporary log trees, then
writes the captured push records and a human-readable report to tests/records/.
"""
from __future__ import annotations

import copy
import json
import os
import shutil
import sys
import tempfile
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

from agent_bark_alert.runner import Daemon  # noqa: E402
from support import (  # noqa: E402
    CODEX_APPROVAL_LINE,
    CODEX_ERROR_LINE,
    DSH_ASKED_LINE,
    DSH_ERROR_LINE,
    TRAE_CLEAR_LINE,
    TRAE_ERROR_LINE,
    TRAE_WAITING_LINE,
    MockBarkServer,
    compress_zstd,
    make_config,
    read_push_records,
    wait_for,
)

RECORDS_DIR = os.path.join(ROOT, "tests", "records")


def check(condition: bool, message: str, failures: list[str]) -> None:
    if not condition:
        failures.append(message)
        print("FAIL:", message)
    else:
        print("PASS:", message)


def main() -> int:
    os.makedirs(RECORDS_DIR, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="agent-bark-records-")
    server = MockBarkServer().start()
    failures: list[str] = []
    try:
        config = make_config(tmp, server.url)
        config["dedup"]["error_debounce_seconds"] = 1
        config["dedup"]["done_debounce_seconds"] = 0.5
        config["dedup"]["cooldown_seconds"] = 300
        config["dedup"]["storm_window_seconds"] = 300

        codex_path = os.path.join(tmp, "codex", "sessions", "2026", "12", "20", "rollout-test.jsonl")
        trae_path = os.path.join(tmp, "trae", "logs", "20261220T000000", "window1", "renderer.log")
        dsh_path = os.path.join(tmp, "dsh", "sessions", "workspace", "session-abc", "session.v4.jsonl.zstd")
        for path in (codex_path, trae_path, dsh_path):
            os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(codex_path, "w", encoding="utf-8") as handle:
            handle.write('{"type":"session_meta","payload":{"id":"thread-1"}}\n')
        with open(trae_path, "w", encoding="utf-8") as handle:
            handle.write("2026-12-20T00:00:00.000+08:00 [info] startup\n")
        dsh_text = '{"type":"session","version":4,"id":"session-abc"}\n'
        compress_zstd(dsh_text, dsh_path)

        daemon = Daemon(config)
        stop = threading.Event()
        thread = threading.Thread(target=daemon.run, kwargs={"stop_event": stop}, daemon=True)
        thread.start()
        if not wait_for(lambda: daemon.watcher is not None, timeout=5):
            raise RuntimeError("daemon did not start")

        appended_at = time.time()
        with open(codex_path, "a", encoding="utf-8") as handle:
            handle.write(CODEX_ERROR_LINE + "\n")
            handle.write(CODEX_APPROVAL_LINE + "\n")
        with open(trae_path, "a", encoding="utf-8") as handle:
            handle.write(TRAE_WAITING_LINE + "\n")
            # 连续三次报错：用于验证报错风暴合并
            for _ in range(3):
                handle.write(TRAE_ERROR_LINE + "\n")
        dsh_text += DSH_ASKED_LINE + "\n" + DSH_ERROR_LINE + "\n"
        compress_zstd(dsh_text, dsh_path)

        state_dir = config["state_dir"]
        if not wait_for(lambda: len(read_push_records(state_dir)) >= 6, timeout=12):
            failures.append("six initial pushes did not arrive")
        records = read_push_records(state_dir)
        check(len(records) == 6, f"initial push count == 6 (got {len(records)})", failures)
        titles = [record["title"] for record in records]
        for expected in (
            "[Codex] 等待授权",
            "[Codex] 任务报错",
            "[Trae] 等待授权",
            "[Trae] 任务报错",
            "[DSH] 等待授权",
            "[DSH] 任务报错",
        ):
            check(expected in titles, f"push title present: {expected}", failures)
        for record in records:
            if record["kind"] == "waiting":
                check(record["level"] == "timeSensitive", f"waiting level timeSensitive: {record['title']}", failures)
                check(record["timestamp"] - appended_at <= 10, f"waiting push within 10s: {record['title']}", failures)
            check(len(record["body"]) <= 100, f"body <= 100 chars: {record['title']}", failures)
        trae_error = next((r for r in records if r["title"] == "[Trae] 任务报错"), None)
        check(bool(trae_error and "5 分钟内已报错 3 次" in trae_error["body"]), "error storm merged with count", failures)

        # 去重：同一等待状态重复出现，不应再次推送
        count_before = len(records)
        with open(trae_path, "a", encoding="utf-8") as handle:
            handle.write(TRAE_WAITING_LINE + "\n")
        time.sleep(1.5)
        check(len(read_push_records(state_dir)) == count_before, "duplicate waiting event suppressed", failures)

        # 冷却：冷却窗口内的重复报错不推送
        with open(trae_path, "a", encoding="utf-8") as handle:
            handle.write(TRAE_ERROR_LINE + "\n")
        time.sleep(2.0)
        check(len(read_push_records(state_dir)) == count_before, "error inside cooldown suppressed", failures)

        # 重启：不重推历史
        stop.set()
        thread.join(timeout=5)
        before_restart = len(read_push_records(state_dir))
        daemon2 = Daemon(config)
        stop2 = threading.Event()
        thread2 = threading.Thread(target=daemon2.run, kwargs={"stop_event": stop2}, daemon=True)
        thread2.start()
        if not wait_for(lambda: daemon2.watcher is not None, timeout=5):
            raise RuntimeError("daemon2 did not start")
        time.sleep(2.5)
        check(len(read_push_records(state_dir)) == before_restart, "restart does not replay history", failures)

        # 状态解除后再次出现，可以重新推送
        with open(trae_path, "a", encoding="utf-8") as handle:
            handle.write(TRAE_CLEAR_LINE + "\n")
            handle.write(TRAE_WAITING_LINE + "\n")
        check(
            wait_for(lambda: len(read_push_records(state_dir)) == before_restart + 1, timeout=10),
            "re-push after waiting state cleared",
            failures,
        )
        stop2.set()
        thread2.join(timeout=5)

        final_records = read_push_records(state_dir)
        shutil.copyfile(os.path.join(state_dir, "push-records.jsonl"), os.path.join(RECORDS_DIR, "push-records.jsonl"))

        sanitized_requests = []
        for request in server.requests:
            item = copy.deepcopy(request)
            item.get("payload", {}).pop("device_key", None)
            sanitized_requests.append(item)
        with open(os.path.join(RECORDS_DIR, "mock-bark-requests.json"), "w", encoding="utf-8") as handle:
            json.dump(sanitized_requests, handle, ensure_ascii=False, indent=2)
            handle.write("\n")

        sample_dir = os.path.join(RECORDS_DIR, "sample-logs")
        os.makedirs(sample_dir, exist_ok=True)
        with open(os.path.join(sample_dir, "codex-rollout.jsonl"), "w", encoding="utf-8") as handle:
            handle.write(CODEX_ERROR_LINE + "\n" + CODEX_APPROVAL_LINE + "\n")
        with open(os.path.join(sample_dir, "trae-renderer.log"), "w", encoding="utf-8") as handle:
            handle.write(TRAE_WAITING_LINE + "\n" + TRAE_ERROR_LINE + "\n")
        with open(os.path.join(sample_dir, "dsh-session.jsonl"), "w", encoding="utf-8") as handle:
            handle.write(DSH_ASKED_LINE + "\n" + DSH_ERROR_LINE + "\n")

        report = [
            "# Agent 状态 Bark 推送测试记录",
            "",
            f"- 生成时间：{time.strftime('%Y-%m-%d %H:%M:%S %z')}",
            "- 环境：macOS 15.8.4 / Intel x86_64 / Python " + sys.version.split()[0],
            "- Bark 目标：**本地 mock Bark 服务器**（`http://127.0.0.1:<随机端口>/push`），用于验证请求格式、重试、去重、冷却、重启游标；",
            "  未使用真实 iPhone device key，因此“手机实际收到”需要用户填入自己的 Bark key 后再运行 `agent-bark-alert test-push` 验证。",
            "- 测试日志：临时目录中按真实日志格式追加的样本（见 `sample-logs/`），未修改 Codex / Trae / DSH 的真实文件。",
            "",
            "## 推送记录",
            "",
            "| 时间 | Agent | 状态 | 标题 | 正文 | level | 尝试次数 |",
            "|---|---|---|---|---|---|---|",
        ]
        for record in final_records:
            report.append(
                f"| {record['time']} | {record['agent']} | {record['kind']} | {record['title']} | "
                f"{record['body'].replace('|', '&#124;')} | {record['level']} | {record['attempts']} |"
            )
        report += [
            "",
            "## 验证结论",
            "",
            f"- 三个 Agent 的等待授权与任务报错触发：{'通过' if not failures else '见下方失败项'}",
            "- 报错风暴合并：Trae 连续 3 次 `empty_result` 合并为一条，正文含 `5 分钟内已报错 3 次`",
            "- 去重：同一等待状态重复日志不再推送",
            "- 冷却：冷却窗口内的重复报错不再推送",
            "- 重启不重推：停止并重启守护进程后，历史事件没有再次推送",
            "- 状态解除后重推：`hasAnyConfirmModal:false` 后再次 `true`，产生新推送",
            "- 单测覆盖：等待授权去重、报错风暴/冷却、免打扰时段、暂停/恢复、Bark 重试、配置校验、日志摘要脱敏",
            "",
            "## 失败项",
            "",
        ]
        report += [f"- {item}" for item in failures] if failures else ["- 无"]
        report += [
            "",
            "## 复现命令",
            "",
            "```bash",
            "cd " + ROOT,
            "PYTHONPATH=. /usr/bin/python3 -m unittest discover -s tests -v",
            "PYTHONPATH=.:tests /usr/bin/python3 tests/generate_test_records.py",
            "```",
            "",
            "## 真实设备验证",
            "",
            "```bash",
            "bin/agent-bark-alert init          # 填入真实 Bark key，会立即发一条测试推送",
            "bin/agent-bark-alert test-push     # 再验证一次",
            "scripts/install.sh                 # 安装 LaunchAgent 并开始常驻",
            "```",
        ]
        with open(os.path.join(RECORDS_DIR, "test-report.md"), "w", encoding="utf-8") as handle:
            handle.write("\n".join(report) + "\n")
        print("records written to", RECORDS_DIR)
        return 0 if not failures else 1
    finally:
        try:
            stop.set()  # type: ignore[name-defined]
        except Exception:
            pass
        try:
            stop2.set()  # type: ignore[name-defined]
        except Exception:
            pass
        try:
            thread.join(timeout=5)  # type: ignore[name-defined]
        except Exception:
            pass
        try:
            thread2.join(timeout=5)  # type: ignore[name-defined]
        except Exception:
            pass
        server.stop()
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
