"""Lightweight async-compatible TTL cache for query results and schema."""
from __future__ import annotations

import asyncio
import hashlib
import json
from typing import Any, Optional

from cachetools import TTLCache

from app.core.logging import get_logger

logger = get_logger(__name__)


def _make_key(*parts: Any) -> str:
    """Deterministic SHA-256 cache key from arbitrary parts."""
    payload = json.dumps(parts, sort_keys=True, default=str)
    return hashlib.sha256(payload.encode()).hexdigest()


class AsyncTTLCache:
    """
    Thread-safe (asyncio) TTL cache wrapping cachetools.TTLCache.

    Usage
    -----
    cache = AsyncTTLCache(maxsize=256, ttl=300)
    value = await cache.get(key)
    await cache.set(key, value)
    """

    def __init__(self, maxsize: int, ttl: int) -> None:
        self._cache: TTLCache = TTLCache(maxsize=maxsize, ttl=ttl)
        self._lock = asyncio.Lock()

    async def get(self, key: str) -> Optional[Any]:
        async with self._lock:
            return self._cache.get(key)

    async def set(self, key: str, value: Any) -> None:
        async with self._lock:
            self._cache[key] = value

    async def delete(self, key: str) -> None:
        async with self._lock:
            self._cache.pop(key, None)

    async def clear(self) -> None:
        async with self._lock:
            self._cache.clear()

    def make_query_key(self, user_query: str, schema_version: str) -> str:
        return _make_key("query", user_query.lower().strip(), schema_version)

    def make_schema_key(self, db_name: str) -> str:
        return _make_key("schema", db_name)


# Module-level singletons (lazy-initialised on first import of the module)
_query_cache: Optional[AsyncTTLCache] = None
_schema_cache: Optional[AsyncTTLCache] = None


def get_query_cache(ttl: int = 300) -> AsyncTTLCache:
    global _query_cache
    if _query_cache is None:
        _query_cache = AsyncTTLCache(maxsize=512, ttl=ttl)
    return _query_cache


def get_schema_cache(ttl: int = 600) -> AsyncTTLCache:
    global _schema_cache
    if _schema_cache is None:
        _schema_cache = AsyncTTLCache(maxsize=16, ttl=ttl)
    return _schema_cache
