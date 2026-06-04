from __future__ import annotations

import time
from collections import defaultdict, deque
from collections.abc import Hashable
from dataclasses import dataclass
from typing import Generic, TypeVar

T = TypeVar("T")


class TTLCache(Generic[T]):
    def __init__(self, ttl_seconds: float, max_size: int = 4096) -> None:
        self.ttl_seconds = max(0.1, float(ttl_seconds))
        self.max_size = max(1, int(max_size))
        self._items: dict[Hashable, tuple[float, T]] = {}

    def get(self, key: Hashable) -> T | None:
        item = self._items.get(key)
        if not item:
            return None
        expires_at, value = item
        if expires_at <= time.monotonic():
            self._items.pop(key, None)
            return None
        return value

    def set(self, key: Hashable, value: T) -> None:
        self._items[key] = (time.monotonic() + self.ttl_seconds, value)
        if len(self._items) > self.max_size:
            self.prune()

    def delete(self, key: Hashable) -> None:
        self._items.pop(key, None)

    def prune(self) -> None:
        now = time.monotonic()
        expired = [key for key, (expires_at, _) in self._items.items() if expires_at <= now]
        for key in expired:
            self._items.pop(key, None)
        overflow = len(self._items) - self.max_size
        if overflow > 0:
            for key in list(self._items)[:overflow]:
                self._items.pop(key, None)

    def __len__(self) -> int:
        self.prune()
        return len(self._items)


@dataclass(frozen=True)
class RateLimitDecision:
    allowed: bool
    retry_after: float = 0


class SlidingWindowRateLimiter:
    def __init__(self, limit: int, window_seconds: float) -> None:
        self.limit = max(1, int(limit))
        self.window_seconds = max(1.0, float(window_seconds))
        self._hits: dict[Hashable, deque[float]] = defaultdict(deque)

    def check(self, key: Hashable) -> RateLimitDecision:
        now = time.monotonic()
        bucket = self._hits[key]
        while bucket and bucket[0] <= now - self.window_seconds:
            bucket.popleft()
        if len(bucket) >= self.limit:
            return RateLimitDecision(False, max(1.0, self.window_seconds - (now - bucket[0])))
        bucket.append(now)
        return RateLimitDecision(True)

    def clear(self, key: Hashable) -> None:
        self._hits.pop(key, None)
