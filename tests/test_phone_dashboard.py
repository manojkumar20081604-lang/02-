import http.client
import json
import threading
import unittest
from types import SimpleNamespace

from phone.dashboard import PhoneDashboard


class FakeAgent:
    def run(self, text, session="phone", event_callback=None, cancel_event=None):
        return f"echo:{text}"


class FakeMemory:
    def get_history(self, session="phone", limit=50):
        return []


class PhoneDashboardTests(unittest.TestCase):
    def setUp(self) -> None:
        self.dashboard = PhoneDashboard(
            FakeAgent(),
            FakeMemory(),
            host="127.0.0.1",
            port=0,
            token_ttl_seconds=60,
            login_rate_limit=3,
        )
        self.dashboard.start()
        self.port = self.dashboard.server.socket.getsockname()[1]

    def tearDown(self) -> None:
        self.dashboard.stop()

    def _request(self, method, path, body=None, token=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        headers = {}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        if body is not None:
            headers["Content-Type"] = "application/json"
            body = json.dumps(body).encode("utf-8")
        connection.request(method, path, body=body, headers=headers)
        response = connection.getresponse()
        data = response.read()
        connection.close()
        try:
            return response.status, json.loads(data)
        except Exception:
            return response.status, data

    def test_pairing_key_endpoint(self) -> None:
        status, body = self._request("GET", "/pairing-key")
        self.assertEqual(status, 200)
        self.assertEqual(body["pairing_key"], self.dashboard.pairing_key)
        self.assertGreater(body["expires_at"], body.get("expires_at", 0) - 10)

    def test_login_invalid_key(self) -> None:
        status, _ = self._request("POST", "/login", {"pairing_key": "wrong"})
        self.assertEqual(status, 401)

    def test_login_valid_key(self) -> None:
        status, body = self._request("POST", "/login", {"pairing_key": self.dashboard.pairing_key})
        self.assertEqual(status, 200)
        self.assertIsInstance(body["token"], str)
        self.assertIsInstance(body["expires_at"], float)

    def test_rate_limiting(self) -> None:
        statuses = []
        for _ in range(5):
            status, _ = self._request("POST", "/login", {"pairing_key": "wrong"})
            statuses.append(status)
        self.assertIn(429, statuses)

    def test_token_verification(self) -> None:
        self.assertFalse(self.dashboard.verify_token("invalid"))
        _, body = self._request("POST", "/login", {"pairing_key": self.dashboard.pairing_key})
        self.assertTrue(self.dashboard.verify_token(body["token"]))

    def test_message_requires_authentication(self) -> None:
        status, _ = self._request(
            "POST", "/chat/message", {"message": "hello"}
        )
        self.assertEqual(status, 401)

    def test_message_returns_agent_response(self) -> None:
        _, login_body = self._request(
            "POST", "/login", {"pairing_key": self.dashboard.pairing_key}
        )
        status, body = self._request(
            "POST",
            "/chat/message",
            {"message": "hello", "session": "phone"},
            token=login_body["token"],
        )
        self.assertEqual(status, 200)
        self.assertEqual(body["response"], "echo:hello")
        self.assertEqual(body["session"], "phone")

    def test_history_endpoint(self) -> None:
        _, login_body = self._request(
            "POST", "/login", {"pairing_key": self.dashboard.pairing_key}
        )
        status, body = self._request(
            "GET", "/chat/history?session=phone&limit=10", token=login_body["token"]
        )
        self.assertEqual(status, 200)
        self.assertEqual(body["session"], "phone")

    def test_thread_stops(self) -> None:
        self.assertTrue(self.dashboard.thread.is_alive())
        self.dashboard.stop()
        self.assertFalse(self.dashboard.thread.is_alive())


if __name__ == "__main__":
    unittest.main()