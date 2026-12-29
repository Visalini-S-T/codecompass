import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException


class RateLimiter:
    """Sliding window: allow at most `limit` hits per `window` seconds for each key."""

    def __init__(self):
        self.hits = defaultdict(deque)
        self.lock = threading.Lock()

    def check(self, key, limit: int, window: int, message: str):
        now = time.monotonic()
        with self.lock:
            q = self.hits[key]
            while q and now - q[0] >= window:   # forget hits older than the window
                q.popleft()
            if len(q) >= limit:
                wait = int(window - (now - q[0])) + 1
                raise HTTPException(
                    status_code=429,
                    detail=f"{message} Try again in {wait} seconds.",
                    headers={"Retry-After": str(wait)},
                )
            q.append(now)


limiter = RateLimiter()