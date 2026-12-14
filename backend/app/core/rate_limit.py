"""Thread-safe sliding-window in-memory rate limiter for API endpoints."""

from __future__ import annotations

import math
import threading
import time
from collections import deque
from dataclasses import dataclass


@dataclass(frozen=True)
class RateLimitDecision:
    """Outcome of checking a rate-limit bucket."""

    allowed: bool
    limit: int
    remaining: int
    retry_after_seconds: int


class InMemoryRateLimiter:
    """Bounded sliding-window request limiter keyed by client/subject identifier."""

    def __init__(
        self,
        *,
        max_requests: int,
        window_seconds: int,
        max_tracked_keys: int = 10_000,
    ) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.max_tracked_keys = max_tracked_keys
        self._lock = threading.Lock()
        self._buckets: dict[str, deque[float]] = {}

    def _evict_stale(self, cutoff: float) -> None:
        stale_keys = [
            bucket_key
            for bucket_key, dq in self._buckets.items()
            if not dq or dq[-1] <= cutoff
        ]
        for bucket_key in stale_keys:
            del self._buckets[bucket_key]

        while len(self._buckets) >= self.max_tracked_keys:
            oldest_key = next(iter(self._buckets))
            del self._buckets[oldest_key]

    def check(self, key: str, *, now: float | None = None) -> RateLimitDecision:
        """Record a request if permitted and return quota metadata."""
        ts = time.monotonic() if now is None else now
        cutoff = ts - float(self.window_seconds)

        with self._lock:
            bucket = self._buckets.get(key)
            if bucket is None:
                if len(self._buckets) >= self.max_tracked_keys:
                    self._evict_stale(cutoff)
                bucket = deque()
                self._buckets[key] = bucket

            while bucket and bucket[0] <= cutoff:
                bucket.popleft()

            if len(bucket) >= self.max_requests:
                oldest = bucket[0]
                retry_after = max(
                    1, math.ceil(float(self.window_seconds) - (ts - oldest))
                )
                return RateLimitDecision(
                    allowed=False,
                    limit=self.max_requests,
                    remaining=0,
                    retry_after_seconds=retry_after,
                )

            bucket.append(ts)
            remaining = max(0, self.max_requests - len(bucket))
            return RateLimitDecision(
                allowed=True,
                limit=self.max_requests,
                remaining=remaining,
                retry_after_seconds=0,
            )

    def clear(self) -> None:
        """Reset all rate-limit counters."""
        with self._lock:
            self._buckets.clear()
