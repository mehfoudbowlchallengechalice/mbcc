"""Small, process-local sliding-window limits for the single-worker API."""
from collections import deque
import math
import os
import threading
import time


class RateLimiter:
    WINDOW = 60
    DEFAULT_LIMIT = 30

    def __init__(self, limit=DEFAULT_LIMIT):
        if type(limit) is not int or limit < 1:
            raise ValueError("Rate limit must be a positive integer")
        self.limit = limit
        self._requests = deque()
        self._lock = threading.Lock()

    @classmethod
    def from_environment(cls):
        return cls(int(os.environ.get("MBCC_RATE_LIMIT_PER_MINUTE", cls.DEFAULT_LIMIT)))

    def retry_after(self):
        """Admit a request or return seconds to wait, without extending a ban.

        Every reader shares the same allowance. Changing keywords, headers,
        or IP addresses cannot create fresh buckets. Only admitted timestamps
        are retained, bounding memory to the configured request limit.
        """
        with self._lock:
            now = time.monotonic()
            cutoff = now - self.WINDOW
            while self._requests and self._requests[0] <= cutoff:
                self._requests.popleft()
            if len(self._requests) >= self.limit:
                return max(1, math.ceil(self._requests[0] + self.WINDOW - now))
            self._requests.append(now)
            return 0
