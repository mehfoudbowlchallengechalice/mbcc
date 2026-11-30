import base64
from concurrent.futures import ThreadPoolExecutor
import json
import os
import unittest
from unittest.mock import patch

from backend import server
from backend.rate_limit import RateLimiter


class RateLimiterTests(unittest.TestCase):
    def test_exact_thirty_request_ceiling_and_rolling_expiry(self):
        limiter = RateLimiter()
        with patch("backend.rate_limit.time.monotonic", return_value=100) as clock:
            self.assertEqual([limiter.retry_after() for _ in range(30)], [0] * 30)
            self.assertEqual(limiter.retry_after(), 60)
            clock.return_value = 159.1
            self.assertEqual(limiter.retry_after(), 1)
            clock.return_value = 160
            self.assertEqual(limiter.retry_after(), 0)

    def test_window_does_not_reset_at_a_clock_minute_or_extend_on_rejection(self):
        limiter = RateLimiter(2)
        with patch("backend.rate_limit.time.monotonic", return_value=59) as clock:
            self.assertEqual(limiter.retry_after(), 0)
            clock.return_value = 61
            self.assertEqual(limiter.retry_after(), 0)
            self.assertEqual(limiter.retry_after(), 58)
            clock.return_value = 118
            for _ in range(1000):
                self.assertEqual(limiter.retry_after(), 1)
            clock.return_value = 119
            self.assertEqual(limiter.retry_after(), 0)
            self.assertEqual(limiter.retry_after(), 2)

    def test_concurrent_requests_share_one_allowance(self):
        limiter = RateLimiter()
        with patch("backend.rate_limit.time.monotonic", return_value=100):
            with ThreadPoolExecutor(max_workers=16) as threads:
                outcomes = list(threads.map(lambda _: limiter.retry_after(), range(100)))
        self.assertEqual(outcomes.count(0), 30)
        self.assertEqual(outcomes.count(60), 70)

    def test_environment_defaults_and_invalid_limits(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(RateLimiter.from_environment().limit, 30)
        with patch.dict(os.environ, {"MBCC_RATE_LIMIT_PER_MINUTE": "15"}):
            self.assertEqual(RateLimiter.from_environment().limit, 15)
        for value in ("0", "-1", "invalid", "1.5"):
            with patch.dict(os.environ, {"MBCC_RATE_LIMIT_PER_MINUTE": value}):
                with self.assertRaises(ValueError):
                    RateLimiter.from_environment()


class RateLimitedAPITests(unittest.TestCase):
    def setUp(self):
        patches = (
            patch.object(server, "_rate_limiter", RateLimiter()),
            patch.object(server, "snapshot_bytes", return_value=b'{"players":["Alice"]}'),
            patch("backend.rate_limit.time.monotonic", return_value=100),
            patch.dict(os.environ, {"MBCC_SUB_KEYWORD": "sub-fixture", "MBCC_ALICE_KEYWORD": "alice-fixture"}, clear=True),
        )
        for item in patches:
            item.start()
            self.addCleanup(item.stop)

    def call(self, path="/api/snapshot", method="GET", **headers):
        result = {}
        def start(status, response_headers):
            result.update(status=status, headers=dict(response_headers))
        body = b"".join(server.application(dict(PATH_INFO=path, REQUEST_METHOD=method, **headers), start))
        return result, body

    def test_every_client_and_keyword_shares_thirty_requests(self):
        for index in range(30):
            keyword = ("", "unknown-" + str(index), "sub-fixture", "alice-fixture")[index % 4]
            response, _ = self.call(HTTP_X_MBCC_KEYWORD=base64.b64encode(keyword.encode()).decode(),
                                    HTTP_X_FORWARDED_FOR=f"192.0.2.{index}",
                                    HTTP_USER_AGENT=f"client-{index}", QUERY_STRING=f"other={index}")
            self.assertEqual(response["status"], "200 OK")
        with patch.object(server, "resolve_selection") as resolve:
            response, body = self.call(HTTP_X_MBCC_KEYWORD="not-base64")
            resolve.assert_not_called()
        self.assertEqual(response["status"], "429 Too Many Requests")
        self.assertEqual(response["headers"]["Retry-After"], "60")
        self.assertEqual(response["headers"]["Cache-Control"], "no-store")
        self.assertEqual(int(response["headers"]["Content-Length"]), len(body))
        self.assertEqual(json.loads(body), {"error": "Too many requests. Please try again shortly."})
        self.assertEqual(server.snapshot_bytes.call_count, 30)

    def test_head_counts_and_rejection_has_no_body(self):
        for _ in range(30):
            response, body = self.call(method="HEAD")
            self.assertEqual(response["status"], "200 OK")
            self.assertEqual(body, b"")
        response, body = self.call(method="HEAD")
        self.assertEqual(response["status"], "429 Too Many Requests")
        self.assertEqual(body, b"")

    def test_errors_count_and_health_checks_remain_available(self):
        with patch.object(server, "snapshot_bytes", side_effect=RuntimeError("private details")) as upstream:
            with self.assertLogs("mbcc", level="ERROR"):
                for _ in range(30):
                    self.assertEqual(self.call()[0]["status"], "502 Bad Gateway")
            self.assertEqual(self.call()[0]["status"], "429 Too Many Requests")
            self.assertEqual(upstream.call_count, 30)
        self.assertEqual(self.call("/health")[0]["status"], "200 OK")
        self.assertEqual(self.call(method="POST")[0]["status"], "405 Method Not Allowed")

    def test_health_and_unknown_routes_do_not_use_data_allowance(self):
        for _ in range(40):
            self.call("/health")
            self.call("/missing")
        self.assertEqual(self.call()[0]["status"], "200 OK")

    def test_requests_resume_after_expiry(self):
        for _ in range(30):
            self.call()
        self.assertEqual(self.call()[0]["status"], "429 Too Many Requests")
        with patch("backend.rate_limit.time.monotonic", return_value=160):
            self.assertEqual(self.call()[0]["status"], "200 OK")
