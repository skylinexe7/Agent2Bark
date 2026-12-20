import os
import shutil
import tempfile
import threading
import time
import unittest

from agent_bark_alert.runner import Daemon
from support import (
    CODEX_APPROVAL_LINE,
    CODEX_ERROR_LINE,
    DSH_ASKED_LINE,
    DSH_ERROR_LINE,
    TRAE_CLEAR_LINE,
    TRAE_ERROR_LINE,
    TRAE_WAITING_LINE,
    MockBarkServer,
    compress_zstd,
    read_push_records,
    wait_for,
    make_config,
)


class IntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="agent-bark-integration-")
        self.server = MockBarkServer().start()
        self.config = make_config(self.tmp, self.server.url)
        self.config["dedup"]["error_debounce_seconds"] = 1
        self.config["dedup"]["done_debounce_seconds"] = 0.5
        self.codex_path = os.path.join(self.tmp, "codex", "sessions", "2026", "12", "20", "rollout-test.jsonl")
        self.trae_path = os.path.join(self.tmp, "trae", "logs", "20261220T000000", "window1", "renderer.log")
        self.dsh_path = os.path.join(self.tmp, "dsh", "sessions", "workspace", "session-abc", "session.v4.jsonl.zstd")
        os.makedirs(os.path.dirname(self.codex_path), exist_ok=True)
        os.makedirs(os.path.dirname(self.trae_path), exist_ok=True)
        os.makedirs(os.path.dirname(self.dsh_path), exist_ok=True)
        with open(self.codex_path, "w", encoding="utf-8") as handle:
            handle.write('{"type":"session_meta","payload":{"id":"thread-1"}}\n')
        with open(self.trae_path, "w", encoding="utf-8") as handle:
            handle.write("2026-12-20T00:00:00.000+08:00 [info] startup\n")
        self.dsh_text = '{"type":"session","version":4,"id":"session-abc"}\n'
        compress_zstd(self.dsh_text, self.dsh_path)

    def tearDown(self):
        self.server.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _start_daemon(self):
        daemon = Daemon(self.config)
        stop = threading.Event()
        thread = threading.Thread(target=daemon.run, kwargs={"stop_event": stop}, daemon=True)
        thread.start()
        self.assertTrue(wait_for(lambda: daemon.watcher is not None, timeout=5), "daemon did not start")
        return daemon, stop, thread

    def test_end_to_end_three_agents_and_restart(self):
        daemon, stop, thread = self._start_daemon()
        appended_at = time.time()
        with open(self.codex_path, "a", encoding="utf-8") as handle:
            handle.write(CODEX_ERROR_LINE + "\n")
            handle.write(CODEX_APPROVAL_LINE + "\n")
        with open(self.trae_path, "a", encoding="utf-8") as handle:
            handle.write(TRAE_WAITING_LINE + "\n")
            handle.write(TRAE_ERROR_LINE + "\n")
        self.dsh_text += DSH_ASKED_LINE + "\n" + DSH_ERROR_LINE + "\n"
        compress_zstd(self.dsh_text, self.dsh_path)

        self.assertTrue(
            wait_for(lambda: len(read_push_records(self.config["state_dir"])) >= 6, timeout=10),
            f"pushes: {read_push_records(self.config['state_dir'])}",
        )
        records = read_push_records(self.config["state_dir"])
        titles = {record["title"] for record in records}
        self.assertIn("[Codex] 等待授权", titles)
        self.assertIn("[Codex] 任务报错", titles)
        self.assertIn("[Trae] 等待授权", titles)
        self.assertIn("[Trae] 任务报错", titles)
        self.assertIn("[DSH] 等待授权", titles)
        self.assertIn("[DSH] 任务报错", titles)
        for record in records:
            if record["kind"] == "waiting":
                self.assertEqual(record["level"], "timeSensitive")
                self.assertLessEqual(record["timestamp"] - appended_at, 10)
                self.assertLessEqual(len(record["body"]), 100)
            else:
                self.assertEqual(record["level"], "active")

        # 停止守护进程并重启：不得重推已有事件
        stop.set()
        thread.join(timeout=5)
        before = len(read_push_records(self.config["state_dir"]))
        daemon2, stop2, thread2 = self._start_daemon()
        time.sleep(2.5)
        self.assertEqual(len(read_push_records(self.config["state_dir"])), before)

        # 重启后状态解除再出现，可以重新推送
        with open(self.trae_path, "a", encoding="utf-8") as handle:
            handle.write(TRAE_CLEAR_LINE + "\n")
            handle.write(TRAE_WAITING_LINE + "\n")
        self.assertTrue(
            wait_for(lambda: len(read_push_records(self.config["state_dir"])) == before + 1, timeout=10),
            f"pushes: {read_push_records(self.config['state_dir'])}",
        )
        stop2.set()
        thread2.join(timeout=5)

    def test_no_events_when_log_directories_missing(self):
        # 不存在的目录应静默等待，不报错、不推历史
        self.config["agents"]["codex"]["paths"] = {
            "sessions_dirs": [os.path.join(self.tmp, "missing-codex")],
            "desktop_logs_dir": os.path.join(self.tmp, "missing-codex-logs"),
        }
        self.config["agents"]["trae"]["paths"] = {"logs_dir": os.path.join(self.tmp, "missing-trae")}
        self.config["agents"]["dsh"]["paths"] = {"sessions_dir": os.path.join(self.tmp, "missing-dsh")}
        daemon, stop, thread = self._start_daemon()
        time.sleep(2.0)
        self.assertEqual(read_push_records(self.config["state_dir"]), [])
        stop.set()
        thread.join(timeout=5)


if __name__ == "__main__":
    unittest.main()
