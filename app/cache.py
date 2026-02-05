from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, field
from threading import RLock
from typing import Any, Optional


@dataclass
class CacheEntry:
    """A single cache entry with TTL."""
    value: Any
    expires_at: float
    asset: str


@dataclass
class CacheMetrics:
    """Cache performance metrics."""
    hits: int = 0
    misses: int = 0

    @property
    def hit_rate(self) -> float:
        total = self.hits + self.misses
        if total == 0:
            return 0.0
        return self.hits / total


class Cache:
    """TTL-based cache with invalidation support."""

    DEFAULT_TTL_LATEST = 5
    DEFAULT_TTL_STATS = 30

    def __init__(self):
        self._lock = RLock()
        self._entries: dict[str, CacheEntry] = {}
        self._metrics = CacheMetrics()

    def _make_key(self, prefix: str, asset: str, params: Optional[dict] = None) -> str:
        """Generate a cache key from components."""
        key_data = {"prefix": prefix, "asset": asset}
        if params:
            key_data["params"] = params
        key_str = json.dumps(key_data, sort_keys=True, default=str)
        return hashlib.md5(key_str.encode()).hexdigest()

    def get(self, prefix: str, asset: str, params: Optional[dict] = None) -> tuple[bool, Any]:
        """
        Get a value from cache.
        Returns (hit, value) tuple.
        """
        key = self._make_key(prefix, asset, params)

        with self._lock:
            entry = self._entries.get(key)

            if entry is None:
                self._metrics.misses += 1
                return (False, None)

            if time.time() > entry.expires_at:
                del self._entries[key]
                self._metrics.misses += 1
                return (False, None)

            self._metrics.hits += 1
            return (True, entry.value)

    def set(
        self,
        prefix: str,
        asset: str,
        value: Any,
        ttl: Optional[int] = None,
        params: Optional[dict] = None
    ) -> None:
        """Set a value in the cache with TTL."""
        if ttl is None:
            ttl = self.DEFAULT_TTL_LATEST

        key = self._make_key(prefix, asset, params)
        expires_at = time.time() + ttl

        with self._lock:
            self._entries[key] = CacheEntry(value=value, expires_at=expires_at, asset=asset)

    def invalidate_asset(self, asset: str) -> int:
        """Invalidate all cache entries for a specific asset."""
        count = 0
        with self._lock:
            keys_to_delete = [
                key for key, entry in self._entries.items()
                if entry.asset == asset
            ]
            for key in keys_to_delete:
                del self._entries[key]
                count += 1
        return count

    def clear(self) -> None:
        """Clear all cache entries."""
        with self._lock:
            self._entries.clear()

    def get_metrics(self) -> CacheMetrics:
        """Get cache metrics."""
        with self._lock:
            return CacheMetrics(hits=self._metrics.hits, misses=self._metrics.misses)

    def cleanup_expired(self) -> int:
        """Remove expired entries. Returns count of removed entries."""
        count = 0
        now = time.time()
        with self._lock:
            keys_to_delete = [
                key for key, entry in self._entries.items()
                if now > entry.expires_at
            ]
            for key in keys_to_delete:
                del self._entries[key]
                count += 1
        return count


cache = Cache()
