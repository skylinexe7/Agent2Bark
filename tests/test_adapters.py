import os
import shutil
import tempfile
import time
import unittest

from agent_bark_alert.adapters.codex import CodexAdapter
from agent_bark_alert.adapters.dsh import DshAdapter
from agent_bark_alert.adapters.trae import TraeAdapter
from agent_bark_alert.adapters.workbuddy import WorkBuddyAdapter
from agent_bark_alert.state import StateStore
from support import (
    CODEX_APPROVAL_LINE,
    CODEX_DESKTOP_RESPONSE_LINE,
    CODEX_DONE_LINE,
    CODEX_ERROR_LINE,
    DSH_ASKED_LINE,
    DSH_DECIDED_LINE,
    DSH_DONE_LINE,
    DSH_ERROR_LINE,
    TRAE_CLEAR_LINE,
    TRAE_ERROR_LINE,
    TRAE_WAITING_LINE,
    WORKBUDDY_CLEAR_LINE,
    WORKBUDDY_DONE_LINE,
    WORKBUDDY_PROVIDER_ERROR_LINE,
    WORKBUDDY_TERMINAL_ERROR_LINE,
    WORKBUDDY_WAITING_LINE,
    compress_zstd,
    decompress_zstd,
    make_config,
)


class AdapterTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="agent-bark-adapter-")
        self.config = make_config(self.tmp, "https://api.day.app")
        self.store = StateStore(self.config["state_dir"])

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _adapter(self, cls, name):
        return cls(name, self.config["agents"][name], self.store, self.config["rules"][name])

    def test_codex_rollout_events_and_desktop_clear(self):
        path = os.path.join(self.tmp, "codex", "sessions", "2026", "12", "20", "rollout-test.jsonl")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write('{"type":"session_meta","payload":{"id":"thread-1"}}\n')
        adapter = self._adapter(CodexAdapter, "codex")
        adapter.prime()

        with open(path, "a", encoding="utf-8") as handle:
            handle.write(CODEX_ERROR_LINE + "\n")
        events = adapter.scan(time.time())
        errors = [event for event in events if event.kind == "error"]
        self.assertEqual(len(errors), 1)
        self.assertIn("503", errors[0].summary)

        with open(path, "a", encoding="utf-8") as handle:
            handle.write(CODEX_APPROVAL_LINE + "\n")
        events = adapter.scan(time.time())
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].kind, "waiting")
        self.assertIn("npm install", events[0].summary)
        self.assertEqual(events[0].event_id, "call-approval-1")

        desktop = os.path.join(self.tmp, "codex", "desktop-logs", "2026", "12", "20", "codex-desktop-test.log")
        os.makedirs(os.path.dirname(desktop), exist_ok=True)
        with open(desktop, "w", encoding="utf-8") as handle:
            handle.write(CODEX_DESKTOP_RESPONSE_LINE + "\n")
        events = adapter.scan(time.time())
        self.assertTrue(any(event.kind == "waiting" and event.clear for event in events))

        with open(path, "a", encoding="utf-8") as handle:
            handle.write(CODEX_DONE_LINE + "\n")
        events = adapter.scan(time.time())
        self.assertTrue(any(event.kind == "done" for event in events))

    def test_trae_confirm_modal_and_failure(self):
        path = os.path.join(self.tmp, "trae", "logs", "20261220T000000", "window1", "renderer.log")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("2026-12-20T00:00:00.000+08:00 [info] startup\n")
        adapter = self._adapter(TraeAdapter, "trae")
        adapter.prime()

        with open(path, "a", encoding="utf-8") as handle:
            handle.write(TRAE_WAITING_LINE + "\n")
        events = adapter.scan(time.time())
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].kind, "waiting")
        self.assertEqual(events[0].event_id, "trae-session-1")

        with open(path, "a", encoding="utf-8") as handle:
            handle.write(TRAE_CLEAR_LINE + "\n")
        events = adapter.scan(time.time())
        self.assertTrue(any(event.kind == "waiting" and event.clear for event in events))

        with open(path, "a", encoding="utf-8") as handle:
            handle.write(TRAE_ERROR_LINE + "\n")
        events = adapter.scan(time.time())
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].kind, "error")
        self.assertIn("没有返回结果", events[0].summary)

    def test_dsh_approval_and_turn_error_from_zstd(self):
        path = os.path.join(self.tmp, "dsh", "sessions", "workspace", "session-abc", "session.v4.jsonl.zstd")
        initial = '{"type":"session","version":4,"id":"session-abc"}\n'
        compress_zstd(initial, path)
        adapter = self._adapter(DshAdapter, "dsh")
        adapter.prime()

        text = initial + DSH_ASKED_LINE + "\n"
        compress_zstd(text, path)
        events = adapter.scan(time.time())
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].kind, "waiting")
        self.assertEqual(events[0].event_id, "approval-1")
        self.assertIn("bash", events[0].summary)

        text += DSH_DECIDED_LINE + "\n"
        compress_zstd(text, path)
        events = adapter.scan(time.time())
        self.assertTrue(any(event.kind == "waiting" and event.clear for event in events))

        text += DSH_ERROR_LINE + "\n"
        compress_zstd(text, path)
        events = adapter.scan(time.time())
        errors = [event for event in events if event.kind == "error"]
        self.assertEqual(len(errors), 1)
        self.assertIn("503", errors[0].summary)

        text += DSH_DONE_LINE + "\n"
        compress_zstd(text, path)
        events = adapter.scan(time.time())
        self.assertTrue(any(event.kind == "done" for event in events))

    def test_workbuddy_transcript_events_and_subagent_ignored(self):
        path = os.path.join(self.tmp, "workbuddy", "projects", "proj", "wb-session-1.jsonl")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write('{"type":"message","role":"user","content":[{"type":"input_text","text":"hello"}],"sessionId":"wb-session-1"}\n')
        adapter = self._adapter(WorkBuddyAdapter, "workbuddy")
        adapter.prime()

        with open(path, "a", encoding="utf-8") as handle:
            handle.write(WORKBUDDY_WAITING_LINE + "\n")
        events = adapter.scan(time.time())
        waiting = [event for event in events if event.kind == "waiting" and not event.clear]
        self.assertEqual(len(waiting), 1)
        self.assertEqual(waiting[0].event_id, "wb-approval-1")
        self.assertIn("Bash", waiting[0].summary)

        with open(path, "a", encoding="utf-8") as handle:
            handle.write(WORKBUDDY_CLEAR_LINE + "\n")
        events = adapter.scan(time.time())
        self.assertTrue(any(event.kind == "waiting" and event.clear for event in events))

        with open(path, "a", encoding="utf-8") as handle:
            handle.write(WORKBUDDY_PROVIDER_ERROR_LINE + "\n")
        events = adapter.scan(time.time())
        errors = [event for event in events if event.kind == "error"]
        self.assertEqual(len(errors), 1)
        self.assertIn("404", errors[0].summary)

        with open(path, "a", encoding="utf-8") as handle:
            handle.write(WORKBUDDY_TERMINAL_ERROR_LINE + "\n")
        events = adapter.scan(time.time())
        self.assertTrue(any(event.kind == "error" and "模型调用失败" in event.summary for event in events))

        with open(path, "a", encoding="utf-8") as handle:
            handle.write(WORKBUDDY_DONE_LINE + "\n")
        events = adapter.scan(time.time())
        self.assertTrue(any(event.kind == "done" for event in events))

        sub = os.path.join(self.tmp, "workbuddy", "projects", "proj", "wb-session-1", "subagents", "agent-1.jsonl")
        os.makedirs(os.path.dirname(sub), exist_ok=True)
        with open(sub, "w", encoding="utf-8") as handle:
            handle.write(WORKBUDDY_DONE_LINE + "\n")
        self.assertNotIn(sub, adapter.candidate_files())

    def test_zstd_line_cursor_does_not_reprocess(self):
        path = os.path.join(self.tmp, "dsh", "sessions", "workspace", "session-abc", "session.v4.jsonl.zstd")
        text = '{"type":"session","version":4,"id":"session-abc"}\n' + DSH_ASKED_LINE + "\n"
        compress_zstd(text, path)
        adapter = self._adapter(DshAdapter, "dsh")
        adapter.prime()
        # prime 后文件里的既有一行是历史，不应产生事件
        self.assertEqual(adapter.scan(time.time()), [])
        self.assertEqual(adapter.scan(time.time()), [])


if __name__ == "__main__":
    unittest.main()
