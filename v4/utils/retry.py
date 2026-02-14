"""Retry/rate-limit helpers."""

from __future__ import annotations

import asyncio
import time
from collections import deque


class TokenBucketRateLimiter:
    """Simple async rate limiter with token-bucket-like behaviour."""

    def __init__(self, rate: int, period: int = 60) -> None:
        self.rate = max(1, rate)
        self.period = max(1, period)
        self.events = deque()
        self._lock = asyncio.Lock()

    async def acquire(self) -> None:
        async with self._lock:
            now = time.monotonic()
            while self.events and (now - self.events[0]) > self.period:
                self.events.popleft()
            if len(self.events) >= self.rate:
                sleep_for = self.period - (now - self.events[0]) + 0.001
                await asyncio.sleep(max(0.0, sleep_for))
                now = time.monotonic()
                while self.events and (now - self.events[0]) > self.period:
                    self.events.popleft()
            self.events.append(time.monotonic())

