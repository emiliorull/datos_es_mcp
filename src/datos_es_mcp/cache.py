"""Simple bounded in-memory TTL cache to keep RAM usage low on small servers."""

from collections import OrderedDict
import time
from typing import Any

from .config import CACHE_MAX_ITEMS


class TTLCache:
    def __init__(self, max_items: int = CACHE_MAX_ITEMS) -> None:
        self._max_items = max_items
        self._store: OrderedDict[str, tuple[float, Any]] = OrderedDict()

    def get(self, key: str) -> Any | None:
        entry = self._store.get(key)
        if entry is None:
            return None
        expires_at, value = entry
        if time.monotonic() > expires_at:
            self._store.pop(key, None)
            return None
        self._store.move_to_end(key)
        return value

    def set(self, key: str, value: Any, ttl_seconds: int = 900) -> None:
        self._store[key] = (time.monotonic() + ttl_seconds, value)
        self._store.move_to_end(key)
        while len(self._store) > self._max_items:
            self._store.popitem(last=False)


CACHE = TTLCache()
