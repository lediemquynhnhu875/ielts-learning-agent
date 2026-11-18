"""Small, thread-safe, process-local TTL/LRU cache.

This cache is deliberately local: it makes repeated LLM calls cheaper during
development or in one API process. Replace it with Redis when running several
application instances.
"""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
from threading import RLock
from time import monotonic
from typing import Generic, TypeVar


T = TypeVar("T")


@dataclass(slots=True)
class _CacheItem(Generic[T]):
    value: T
    expires_at: float


class TTLCache(Generic[T]):
    def __init__(self, *, max_entries: int, ttl_seconds: int) -> None:
        if max_entries < 1:
            raise ValueError("max_entries must be at least 1")
        if ttl_seconds < 1:
            raise ValueError("ttl_seconds must be at least 1")
        self._max_entries = max_entries
        self._ttl_seconds = ttl_seconds
        self._items: OrderedDict[str, _CacheItem[T]] = OrderedDict()
        self._lock = RLock()

    def get(self, key: str) -> T | None:
        with self._lock:
            item = self._items.get(key)
            if item is None:
                return None
            if item.expires_at <= monotonic():
                del self._items[key]
                return None
            self._items.move_to_end(key)
            return item.value

    def set(self, key: str, value: T) -> None:
        with self._lock:
            self._items[key] = _CacheItem(
                value=value, expires_at=monotonic() + self._ttl_seconds
            )
            self._items.move_to_end(key)
            while len(self._items) > self._max_entries:
                self._items.popitem(last=False)

    def clear(self) -> None:
        with self._lock:
            self._items.clear()

    def __len__(self) -> int:
        with self._lock:
            self._remove_expired()
            return len(self._items)

    def _remove_expired(self) -> None:
        now = monotonic()
        for key in [key for key, item in self._items.items() if item.expires_at <= now]:
            del self._items[key]

