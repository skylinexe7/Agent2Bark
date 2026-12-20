import unittest

from agent_bark_alert.bark import BarkClient, BarkError
from agent_bark_alert.config import ConfigError, _validate_server
from support import MockBarkServer, TEST_KEY


class BarkTests(unittest.TestCase):
    def setUp(self):
        self.server = MockBarkServer().start()
        self.bark = {
            "server": self.server.url,
            "device_key": TEST_KEY,
            "group": "agent-alert",
            "sound": "bell",
            "allow_insecure_localhost": True,
            "request_timeout_seconds": 3,
            "max_retries": 3,
            "retry_base_seconds": 0.01,
            "waiting_time_sensitive": True,
        }

    def tearDown(self):
        self.server.stop()

    def test_success_payload(self):
        client = BarkClient(self.bark)
        result = client.send("[DSH] 等待授权", "正在请求授权：bash", level="timeSensitive")
        self.assertTrue(result.ok)
        self.assertEqual(result.attempts, 1)
        self.assertEqual(len(self.server.requests), 1)
        request = self.server.requests[0]
        self.assertEqual(request["path"], "/push")
        payload = request["payload"]
        self.assertEqual(payload["device_key"], TEST_KEY)
        self.assertEqual(payload["title"], "[DSH] 等待授权")
        self.assertEqual(payload["body"], "正在请求授权：bash")
        self.assertEqual(payload["group"], "agent-alert")
        self.assertEqual(payload["level"], "timeSensitive")
        self.assertEqual(payload["sound"], "bell")

    def test_exponential_retry_succeeds(self):
        self.server.fail_remaining = 2
        client = BarkClient(self.bark)
        result = client.send("t", "b")
        self.assertTrue(result.ok)
        self.assertEqual(result.attempts, 3)
        self.assertEqual(len(self.server.requests), 3)

    def test_retry_gives_up_after_max_retries(self):
        self.server.fail_remaining = 100
        client = BarkClient(self.bark)
        result = client.send("t", "b")
        self.assertFalse(result.ok)
        self.assertEqual(result.attempts, 4)
        self.assertEqual(len(self.server.requests), 4)

    def test_non_retryable_400(self):
        self.server.status = 400
        self.server.response_code = 400
        self.server.message = "bad device key"
        client = BarkClient(self.bark)
        result = client.send("t", "b")
        self.assertFalse(result.ok)
        self.assertEqual(result.attempts, 1)
        self.assertEqual(len(self.server.requests), 1)
        self.assertIn("bad device key", result.message)

    def test_http_200_but_business_code_error(self):
        self.server.status = 200
        self.server.response_code = 400
        self.server.message = "invalid key"
        client = BarkClient(self.bark)
        result = client.send("t", "b")
        self.assertFalse(result.ok)
        self.assertEqual(result.attempts, 1)
        self.assertIn("invalid key", result.message)

    def test_key_in_server_url_is_split(self):
        fake_key = "A" * 22
        bark = dict(self.bark)
        bark["server"] = self.server.url + "/" + fake_key
        bark["device_key"] = ""
        client = BarkClient(bark)
        self.assertEqual(client.server, self.server.url)
        self.assertEqual(client.device_key, fake_key)

    def test_server_url_policy(self):
        with self.assertRaises(ConfigError):
            _validate_server("http://example.com", False)
        with self.assertRaises(ConfigError):
            _validate_server("http://example.com", True)
        _validate_server("https://api.day.app", False)
        _validate_server("http://127.0.0.1:1234", True)
        bad = dict(self.bark)
        bad["allow_insecure_localhost"] = False
        with self.assertRaises(BarkError):
            BarkClient(bad)


if __name__ == "__main__":
    unittest.main()
