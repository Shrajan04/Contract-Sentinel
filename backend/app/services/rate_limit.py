"""Spaces out model calls across all worker threads, and slows down after a 429."""
import threading
import time

MAX_INTERVAL = 10.0


class RateLimiter:
    def __init__(self, min_interval: float, clock=time.monotonic, sleep=time.sleep):
        self.min_interval = self.interval = min_interval
        self._clock, self._sleep = clock, sleep
        self._lock = threading.Lock()
        self._next = 0.0

    def wait(self) -> None:
        """Block until this thread may start its call."""
        with self._lock:
            now = self._clock()
            start = max(now, self._next)
            self._next = start + self.interval
            # each call that gets through eases the interval back towards the minimum
            self.interval = max(self.min_interval, self.interval * 0.95)
        if start > now:
            self._sleep(start - now)

    def slow_down(self) -> None:
        """Call after a 429 (rate limit) answer."""
        with self._lock:
            self.interval = min(MAX_INTERVAL, max(1.0, self.interval * 2))
            self._next = max(self._next, self._clock() + self.interval)
