"""
Module 11 (Caching half): the concrete, working implementation for local
development and testing.

Uses an injectable clock function (defaulting to time.monotonic) rather
than calling time.monotonic() directly inside the class -- this is what
lets tests fast-forward through TTL expiry deterministically, instead of
relying on real sleep() calls (which are slow and, on a loaded CI
machine, genuinely flaky).

Swapping this for a real Redis-backed implementation later means writing
a RedisCacheProvider that implements the same CacheProvider interface --
no changes needed anywhere this cache is actually used.
"""

import time
from typing import Any, Callable

from backend.caching.cache_provider import CacheProvider


class InMemoryCacheProvider(CacheProvider):
    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._store: dict[str, tuple[float, Any]] = {}  # key -> (expires_at, value)
        self._clock = clock

    async def get(self, key: str) -> Any | None:
        entry = self._store.get(key)
        if entry is None:
            return None

        expires_at, value = entry
        if self._clock() >= expires_at:
            # Lazily evict on read rather than running a background
            # sweep -- simple, and sufficient for this scale. A real
            # Redis deployment handles expiry server-side instead.
            del self._store[key]
            return None

        return value

    async def set(self, key: str, value: Any, ttl_seconds: float) -> None:
        expires_at = self._clock() + ttl_seconds
        self._store[key] = (expires_at, value)
