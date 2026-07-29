"""
Tests use an injected fake clock (a simple mutable counter) instead of
real time.sleep() calls -- this makes TTL expiry testing instant and
completely deterministic, rather than slow and occasionally flaky.
"""

import pytest

from backend.caching.in_memory_cache import InMemoryCacheProvider


class FakeClock:
    """A controllable stand-in for time.monotonic()."""

    def __init__(self, start: float = 0.0):
        self.current_time = start

    def __call__(self) -> float:
        return self.current_time

    def advance(self, seconds: float) -> None:
        self.current_time += seconds


@pytest.mark.asyncio
async def test_get_returns_none_for_missing_key():
    cache = InMemoryCacheProvider(clock=FakeClock())

    result = await cache.get("nonexistent")

    assert result is None


@pytest.mark.asyncio
async def test_set_then_get_returns_the_value():
    clock = FakeClock()
    cache = InMemoryCacheProvider(clock=clock)

    await cache.set("weather:manali", {"temp": 20}, ttl_seconds=60)
    result = await cache.get("weather:manali")

    assert result == {"temp": 20}


@pytest.mark.asyncio
async def test_value_expires_after_ttl():
    clock = FakeClock()
    cache = InMemoryCacheProvider(clock=clock)

    await cache.set("weather:manali", {"temp": 20}, ttl_seconds=60)
    clock.advance(61)  # fast-forward past the TTL, instantly, no real sleep

    result = await cache.get("weather:manali")

    assert result is None


@pytest.mark.asyncio
async def test_value_still_present_just_before_ttl_expires():
    clock = FakeClock()
    cache = InMemoryCacheProvider(clock=clock)

    await cache.set("weather:manali", {"temp": 20}, ttl_seconds=60)
    clock.advance(59)

    result = await cache.get("weather:manali")

    assert result == {"temp": 20}
