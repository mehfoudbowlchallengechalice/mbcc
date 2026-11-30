import io
import json
import unittest
from urllib.error import HTTPError
from unittest.mock import patch

from backend import server
from backend.rate_limit import RateLimiter


class GameFeedTests(unittest.TestCase):
    def setUp(self):
        self.game_id = "401874420"
        self.payload = {"header": {"id": self.game_id, "gameNote": "68 Ventures Bowl", "competitions": [{}]},
                        "gameInfo": {"venue": {"fullName": "Stadium"}}, "news": ["unneeded"]}
        self.snapshot = json.dumps({"games": [{"espnID": self.game_id}]}).encode()
        for item in (patch.object(server, "_feed_cache", {}),
                     patch.object(server, "_rate_limiter", RateLimiter()),
                     patch.object(server, "snapshot_bytes", return_value=self.snapshot)):
            item.start()
            self.addCleanup(item.stop)

    def call(self, suffix=None, method="GET"):
        result = {}
        def start(status, headers):
            result.update(status=status, headers=dict(headers))
        body = b"".join(server.application({"PATH_INFO": "/api/game-feed/" + (self.game_id if suffix is None else suffix),
                                            "REQUEST_METHOD": method}, start))
        return result, body

    def remote(self, payload=None):
        return io.BytesIO(json.dumps(self.payload if payload is None else payload).encode())

    def test_relay_returns_validated_game_fields_and_caches_for_sixty_seconds(self):
        with patch.object(server, "urlopen", side_effect=lambda *a, **k: self.remote()) as upstream:
            with patch.object(server.time, "monotonic", return_value=100):
                response, body = self.call()
                self.assertEqual(response["status"], "200 OK")
                self.assertEqual(json.loads(body), {"header": self.payload["header"], "gameInfo": self.payload["gameInfo"]})
                self.assertEqual(self.call()[1], body)
            self.assertEqual(upstream.call_count, 1)
            request = upstream.call_args.args[0]
            self.assertTrue(request.full_url.endswith("summary?event=" + self.game_id))
            self.assertEqual(request.get_header("Accept"), "application/json")
            self.assertEqual(upstream.call_args.kwargs["timeout"], 15)
            with patch.object(server.time, "monotonic", return_value=160):
                self.call()
            self.assertEqual(upstream.call_count, 2)

    def test_only_numeric_ids_in_the_main_schedule_can_trigger_a_request(self):
        with patch.object(server, "urlopen") as upstream:
            for suffix in ("", "../secret", "https://example.com", "４０１８７４４２０", "401874420/extra"):
                self.assertEqual(self.call(suffix)[0]["status"], "400 Bad Request")
            self.assertEqual(self.call("401000000")[0]["status"], "404 Not Found")
            upstream.assert_not_called()

    def test_upstream_403_is_reported_without_remote_body_or_cached_success(self):
        with patch.object(server, "urlopen", side_effect=HTTPError("private-url", 403, "private-message", {}, None)):
            with self.assertLogs("mbcc", level="ERROR"):
                response, body = self.call()
        self.assertEqual(response["status"], "502 Bad Gateway")
        self.assertEqual(json.loads(body)["upstreamStatus"], 403)
        self.assertNotIn(b"private", body)
        self.assertFalse(server._feed_cache)
        with patch.object(server, "urlopen", side_effect=lambda *a, **k: self.remote()):
            self.assertEqual(self.call()[0]["status"], "200 OK")

    def test_bad_payloads_are_not_cached_or_sent_to_the_updater(self):
        for payload in ({"header": {"id": "401000000", "competitions": [{}]}},
                        {"header": {"id": self.game_id, "competitions": []}}):
            with patch.object(server, "urlopen", return_value=self.remote(payload)):
                with self.assertLogs("mbcc", level="ERROR"):
                    self.assertEqual(self.call()[0]["status"], "502 Bad Gateway")
            self.assertFalse(server._feed_cache)
        with patch.object(server, "urlopen", return_value=io.BytesIO(b"x" * (2 * 1024 * 1024 + 1))):
            with self.assertLogs("mbcc", level="ERROR"):
                self.assertEqual(self.call()[0]["status"], "502 Bad Gateway")

    def test_relay_shares_the_existing_allowance_and_preserves_head_and_read_only_behavior(self):
        with patch.object(server, "urlopen", side_effect=lambda *a, **k: self.remote()) as upstream:
            self.assertEqual(self.call(method="POST")[0]["status"], "405 Method Not Allowed")
            upstream.assert_not_called()
            response, body = self.call(method="HEAD")
            self.assertEqual(response["status"], "200 OK")
            self.assertEqual(body, b"")
            self.assertGreater(int(response["headers"]["Content-Length"]), 0)
            for _ in range(29):
                self.assertEqual(self.call()[0]["status"], "200 OK")
            response, _ = self.call()
            self.assertEqual(response["status"], "429 Too Many Requests")
            self.assertEqual(response["headers"]["Retry-After"], "60")
            self.assertEqual(upstream.call_count, 1)
