"""
Module 11 (Caching half): the interface.

Same Adapter pattern used for Weather, Places, Restaurants, and the LLM
call. Calling code depends on THIS abstract class, never on a specific
backend (in-memory dict, Redis, Memcached) directly -- swapping the
backing store later means writing one new class here, nothing else
changes.
"""

from abc import ABC, abstractmethod
from typing import Any


class CacheProvider(ABC):
    @abstractmethod
    async def get(self, key: str) -> Any | None:
        """Returns the cached value, or None if missing/expired."""
        raise NotImplementedError

    @abstractmethod
    async def set(self, key: str, value: Any, ttl_seconds: float) -> None:
        """Stores `value` under `key`, expiring after `ttl_seconds`."""
        raise NotImplementedError
