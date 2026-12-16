"""Web UI boundary tests. Model, memory, and external services are never loaded."""

import http.client
import importlib.util
import json
import sys
import threading
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, patch


SPEC = importlib.util.spec_from_file_location(
    "akash_web", Path(__file__).resolve().parents[1] / "src" / "web.py"
)
web = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(web)


class WebBoundaryTest(unittest.TestCase):
    def setUp(self):
        self.chat = Mock(return_value="Synthetic response")
        self.main = types.ModuleType("main")
        self.main.chat = self.chat
        self.fake_import = patch.dict(sys.modules, {"main": self.main})
        self.fake_import.start()
        self.addCleanup(self.fake_import.stop)
        self.server = web.ThreadingHTTPServer(("127.0.0.1", 0), web.Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.close_server)
        self.host = f"127.0.0.1:{self.server.server_port}"

    def close_server(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)

    def request(self, method, path, body=None, *, extra_headers=None):
        connection = http.client.HTTPConnection(
            "127.0.0.1", self.server.server_port, timeout=2
        )
        headers = {"Content-Type": "application/json", **(extra_headers or {})}
        try:
            connection.request(method, path, body, headers)
            response = connection.getresponse()
            return response.status, response.getheaders(), json.loads(response.read())
        finally:
            connection.close()

    def test_loopback_is_required(self):
        with self.assertRaises(ValueError):
            web.serve("0.0.0.0", 0)

    def test_same_origin_chat(self):
        status, headers, body = self.request(
            "POST", "/api/chat", json.dumps({"message": "  local fixture  "}),
            extra_headers={"Origin": f"http://{self.host}"},
        )
        self.assertEqual((status, body), (200, {"answer": "Synthetic response"}))
        self.assertIn(("Cache-Control", "no-store"), headers)
        self.chat.assert_called_once_with("local fixture")

    def test_ineligible_request_does_not_load_chat(self):
        cases = [
            ("GET", "/api/health", None, {"Host": "remote.invalid"}, 403),
            ("POST", "/api/chat", "{}", {"Origin": "http://remote.invalid"}, 403),
            ("POST", "/api/chat", "{}", {"Content-Type": "text/plain"}, 415),
            ("POST", "/api/chat", "malformed", {}, 400),
            ("POST", "/api/chat", "[]", {}, 400),
            ("POST", "/api/chat", '{"message":42}', {}, 400),
            ("POST", "/api/chat", " " * (web.MAX_CHAT_BODY_BYTES + 1), {}, 413),
        ]
        for method, path, body, headers, expected in cases:
            with self.subTest(status=expected, headers=headers):
                status, _, _ = self.request(method, path, body, extra_headers=headers)
                self.assertEqual(status, expected)
        self.chat.assert_not_called()

    def test_internal_error_details_are_not_returned(self):
        self.chat.side_effect = RuntimeError("synthetic private error text")
        status, _, body = self.request("POST", "/api/chat", '{"message":"fixture"}')
        self.assertEqual((status, body), (500, {"error": "Chat unavailable. Try again."}))


if __name__ == "__main__":
    unittest.main()
