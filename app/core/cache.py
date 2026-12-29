"""TTL cache for public non-PII shipment tracking responses.

Uses an in-memory TTL store by default so local dev and SQLite CI stay zero-setup.
A Redis client can implement the same CacheBackend protocol in multi-instance deployments.
"""

from __future__ import annotations

import threading
import time
from typing import Any, Protocol


class CacheBackend(Protocol):
    def get(self, key: str) -> Any | None: ...
    def set(self, key: str, value: Any, ttl_seconds: int) -> None: ...
    def delete(self, key: str) -> None: ...
    def clear(self) -> None: ...


class InMemoryTTLCache:
    """Thread-safe bounded in-memory TTL cache."""

    def __init__(self, max_entries: int = 2048) -> None:
        self._max_entries = max_entries
        self._store: dict[str, tuple[float, Any]] = {}
        self._lock = threading.Lock()

    def get(self, key: str) -> Any | None:
        now = time.monotonic()
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                return None
            expires_at, value = entry
            if expires_at <= now:
                self._store.pop(key, None)
                return None
            return value

    def set(self, key: str, value: Any, ttl_seconds: int) -> None:
        if ttl_seconds <= 0:
            return
        expires_at = time.monotonic() + ttl_seconds
        with self._lock:
            if len(self._store) >= self._max_entries:
                # Evict expired entries first, then oldest insertion.
                now = time.monotonic()
                expired = [k for k, (exp, _) in self._store.items() if exp <= now]
                for k in expired:
                    self._store.pop(k, None)
                if len(self._store) >= self._max_entries:
                    oldest_key = next(iter(self._store))
                    self._store.pop(oldest_key, None)
            self._store[key] = (expires_at, value)

    def delete(self, key: str) -> None:
        with self._lock:
            self._store.pop(key, None)

    def clear(self) -> None:
        with self._lock:
            self._store.clear()


_tracking_cache = InMemoryTTLCache()


def get_tracking_cache() -> CacheBackend:
    return _tracking_cache


def tracking_cache_key(tracking_number: str) -> str:
    return f"tracking:{tracking_number.strip().upper()}"
