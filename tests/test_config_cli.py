import json
import os
import shutil
import stat
import tempfile
import unittest

from agent_bark_alert.cli import main
from agent_bark_alert.config import ConfigError, load_config, normalize_bark_endpoint
from support import MockBarkServer, TEST_KEY, make_config, write_config


class ConfigCliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="agent-bark-config-")
        self.server = MockBarkServer().start()

    def tearDown(self):
        self.server.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_example_config_loads_without_key(self):
        example = os.path.join(os.path.dirname(__file__), "..", "config", "config.example.json")
        config = load_config(example, require_key=False)
        self.assertEqual(config["bark"]["group"], "agent-alert")
        self.assertTrue(config["agents"]["codex"]["events"]["waiting"])
        self.assertFalse(config["agents"]["codex"]["events"]["done"])
        self.assertIn("workbuddy", config["agents"])
        self.assertFalse(config["agents"]["workbuddy"]["events"]["waiting"])
        self.assertFalse(config["agents"]["workbuddy"]["events"]["done"])
        with self.assertRaises(ConfigError):
            load_config(example, require_key=True)

    def test_bark_key_in_server_url_is_normalized(self):
        fake_key = "A" * 22
        server, key = normalize_bark_endpoint("https://api.day.app/" + fake_key, "")
        self.assertEqual(server, "https://api.day.app")
        self.assertEqual(key, fake_key)
        server, key = normalize_bark_endpoint("https://api.day.app/" + fake_key, fake_key)
        self.assertEqual(server, "https://api.day.app")
        self.assertEqual(key, fake_key)
        self.assertEqual(normalize_bark_endpoint("https://api.day.app/push", "x"), ("https://api.day.app/push", "x"))
        self.assertEqual(normalize_bark_endpoint("https://example.com/bark", "x"), ("https://example.com/bark", "x"))

        path = os.path.join(self.tmp, "config-with-key-in-url.json")
        data = {
            "bark": {"server": "https://api.day.app/" + fake_key, "device_key": ""},
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle)
        loaded = load_config(path, require_key=True)
        self.assertEqual(loaded["bark"]["server"], "https://api.day.app")
        self.assertEqual(loaded["bark"]["device_key"], fake_key)

    def test_invalid_json_is_rejected(self):
        path = os.path.join(self.tmp, "bad.json")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("{not json")
        with self.assertRaises(ConfigError):
            load_config(path, require_key=False)

    def test_config_permission_warning(self):
        config = make_config(self.tmp, self.server.url)
        path = os.path.join(self.tmp, "config.json")
        write_config(config, path)
        os.chmod(path, 0o644)
        loaded = load_config(path, require_key=True)
        self.assertIn("权限", loaded.get("_permission_warning", ""))

    def test_init_test_push_pause_resume(self):
        path = os.path.join(self.tmp, "config.json")
        old_home = os.environ.get("HOME")
        os.environ["HOME"] = self.tmp
        try:
            code = main([
                "init", "--config", path, "--server", self.server.url,
                "--key", TEST_KEY, "--allow-insecure-localhost", "--no-test",
            ])
            self.assertEqual(code, 0)
            self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)
            loaded = load_config(path, require_key=True)
            self.assertEqual(loaded["bark"]["device_key"], TEST_KEY)
            self.assertEqual(loaded["bark"]["server"], self.server.url)

            code = main(["test-push", "--config", path])
            self.assertEqual(code, 0)
            self.assertEqual(len(self.server.requests), 1)
            self.assertEqual(self.server.requests[0]["payload"]["title"], "[测试] Agent 状态推送")

            code = main(["validate", "--config", path])
            self.assertEqual(code, 0)
            code = main(["pause", "--config", path])
            self.assertEqual(code, 0)
            paused = os.path.join(self.tmp, ".local", "state", "agent-bark-alert", "paused")
            self.assertTrue(os.path.exists(paused))
            code = main(["resume", "--config", path])
            self.assertEqual(code, 0)
            self.assertFalse(os.path.exists(paused))
        finally:
            if old_home is not None:
                os.environ["HOME"] = old_home

    def test_init_requires_key(self):
        path = os.path.join(self.tmp, "config.json")
        code = main(["init", "--config", path, "--server", self.server.url, "--no-test"])
        self.assertEqual(code, 1)
        self.assertFalse(os.path.exists(path))


if __name__ == "__main__":
    unittest.main()
