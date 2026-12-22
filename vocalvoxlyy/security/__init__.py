"""Access control for the inference server: API key, origin check, rate limit."""

import hmac
import threading
import time
from collections import defaultdict, deque

LOOPBACK_HOSTS = ("127.0.0.1", "localhost", "::1")


def key_matches(expected: str, provided: str) -> bool:
    return hmac.compare_digest(expected.encode(), (provided or "").encode())


class RateLimiter:
    """Sliding one-minute window per client. In memory, so per server process."""

    def __init__(self, per_minute: int, clock=time.monotonic):
        self.per_minute = per_minute
        self._clock = clock
        self._hits = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, client: str) -> bool:
        if self.per_minute <= 0:
            return True
        now = self._clock()
        with self._lock:
            hits = self._hits[client]
            while hits and now - hits[0] >= 60:
                hits.popleft()
            if len(hits) >= self.per_minute:
                return False
            hits.append(now)
            if len(self._hits) > 10_000:  # bound memory under address churn
                for key in [k for k, v in self._hits.items() if not v or now - v[-1] >= 60]:
                    del self._hits[key]
            return True
