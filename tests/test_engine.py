import os
import shutil
import tempfile
import time
import unittest

from agent_bark_alert.engine import Engine
from agent_bark_alert.model import Event
from agent_bark_alert.state import StateStore
from agent_bark_alert.util import summarize
from support import MockBarkServer, TEST_KEY, make_config


class EngineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="agent-bark-test-")
        self.server = MockBarkServer().start()
        self.config = make_config(self.tmp, self.server.url)
        self.store = StateStore(self.config["state_dir"])
        self.engine = Engine(self.config, self.store)

    def tearDown(self):
        self.server.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_waiting_dedup_and_clear(self):
        event = Event(agent="dsh", kind="waiting", summary="正在请求授权：bash（执行 npm install）", event_id="approval-1", session_id="s1")
        results = self.engine.handle(event, now=1000)
        self.assertEqual(len(results), 1)
        self.assertTrue(results[0].ok)
        self.assertEqual(len(self.server.requests), 1)
        payload = self.server.requests[0]["payload"]
        self.assertEqual(payload["title"], "[DSH] 等待授权")
        self.assertIn("npm install", payload["body"])
        self.assertEqual(payload["group"], "agent-alert")
        self.assertEqual(payload["level"], "timeSensitive")

        self.assertEqual(self.engine.handle(event, now=1001), [])
        second = Event(agent="dsh", kind="waiting", summary="另一个授权", event_id="approval-2", session_id="s2")
        self.assertEqual(self.engine.handle(second, now=1002), [])
        self.assertEqual(len(self.server.requests), 1)

        self.engine.handle(Event(agent="dsh", kind="waiting", clear=True, event_id="approval-1", session_id="s1"), now=1003)
        self.assertTrue(self.store.data["waiting"]["dsh"]["active"])
        self.engine.handle(Event(agent="dsh", kind="waiting", clear=True, event_id="approval-2", session_id="s2"), now=1004)
        self.assertFalse(self.store.data["waiting"]["dsh"]["active"])
        third = Event(agent="dsh", kind="waiting", summary="新的授权", event_id="approval-3", session_id="s3")
        self.assertEqual(len(self.engine.handle(third, now=1005)), 1)
        self.assertEqual(len(self.server.requests), 2)

    def test_error_storm_is_merged(self):
        for index in range(3):
            self.engine.handle(Event(agent="dsh", kind="error", summary="API 返回 503，任务已停止"), now=1000 + index)
        self.assertEqual(len(self.engine.tick(1004)), 1)
        self.assertEqual(len(self.server.requests), 1)
        self.assertEqual(self.engine.tick(1005), [])
        payload = self.server.requests[0]["payload"]
        self.assertEqual(payload["title"], "[DSH] 任务报错")
        self.assertIn("5 分钟内已报错 3 次", payload["body"])
        self.assertIn("503", payload["body"])
        self.assertNotIn("level", payload)

        # 冷却期内不重复推
        self.engine.handle(Event(agent="dsh", kind="error", summary="又一次 503"), now=1100)
        self.assertEqual(self.engine.tick(1104), [])
        self.assertEqual(len(self.server.requests), 1)
        # 冷却结束后的下一次错误可以推
        results = self.engine.tick(1305)
        self.assertEqual(len(results), 1)
        self.assertEqual(len(self.server.requests), 2)

    def test_done_is_optional_and_debounced(self):
        self.assertEqual(self.engine.handle(Event(agent="codex", kind="done", summary="任务已完成"), now=2000), [])
        self.assertEqual(self.engine.tick(2001), [])
        self.config["agents"]["codex"]["events"]["done"] = True
        self.engine = Engine(self.config, self.store)
        self.engine.handle(Event(agent="codex", kind="done", summary="任务已完成"), now=2100)
        results = self.engine.tick(2101)
        self.assertEqual(len(results), 1)
        self.assertEqual(self.engine.tick(2102), [])
        self.assertEqual(self.server.requests[-1]["payload"]["title"], "[Codex] 任务完成")

    def test_quiet_hours_waiting_only(self):
        self.config["quiet_hours"].update({"enabled": True, "start": "23:30", "end": "07:00", "mode": "waiting_only"})
        self.engine = Engine(self.config, self.store)
        night = time.mktime((2026, 12, 20, 23, 45, 0, 0, 0, -1))
        waiting = Event(agent="dsh", kind="waiting", summary="等待授权", event_id="a1", session_id="s1")
        self.assertEqual(len(self.engine.handle(waiting, now=night)), 1)
        self.engine.handle(Event(agent="dsh", kind="error", summary="报错"), now=night)
        self.assertEqual(self.engine.tick(night + 10), [])
        self.assertEqual(len(self.server.requests), 1)

        day = time.mktime((2026, 12, 20, 12, 0, 0, 0, 0, -1))
        self.engine.handle(Event(agent="codex", kind="error", summary="白天报错"), now=day)
        self.assertEqual(len(self.engine.tick(day + 10)), 1)

    def test_pause_and_resume(self):
        self.store.set_paused(True)
        self.engine.handle(Event(agent="dsh", kind="error", summary="暂停期间报错"), now=3000)
        self.assertEqual(self.engine.tick(3002), [])
        self.assertEqual(len(self.server.requests), 0)
        self.store.set_paused(False)
        self.engine.handle(Event(agent="dsh", kind="error", summary="恢复后报错"), now=3100)
        self.assertEqual(len(self.engine.tick(3102)), 1)

    def test_waiting_state_survives_restart_without_repush(self):
        event = Event(agent="trae", kind="waiting", summary="等待确认", event_id="s1", session_id="s1")
        self.assertEqual(len(self.engine.handle(event, now=4000)), 1)
        self.store.save(force=True)
        new_store = StateStore(self.config["state_dir"])
        new_engine = Engine(self.config, new_store)
        self.assertEqual(new_engine.handle(event, now=4001), [])
        self.assertEqual(len(self.server.requests), 1)

    def test_summary_is_redacted_and_limited(self):
        fake_sk = "sk-" + "abcdefghijklmnopqrstuvwxyz"
        secret_summary = f"token={TEST_KEY} {fake_sk} " + "长" * 200
        self.assertLessEqual(len(summarize(secret_summary, [TEST_KEY], 100)), 100)
        self.assertNotIn(TEST_KEY, summarize(secret_summary, [TEST_KEY], 100))
        self.assertNotIn(fake_sk, summarize(secret_summary, [TEST_KEY], 100))

        self.engine.handle(Event(agent="dsh", kind="waiting", summary=secret_summary, event_id="a-redact", session_id="s-redact"), now=5000)
        payload = self.server.requests[-1]["payload"]
        self.assertNotIn(TEST_KEY, payload["body"])
        self.assertNotIn(fake_sk, payload["body"])
        self.assertLessEqual(len(payload["body"]), 100)


if __name__ == "__main__":
    unittest.main()
