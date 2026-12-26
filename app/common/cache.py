"""Keeps recent results in memory, so the same work is not done again and again."""

import time

from pydantic import BaseModel

TTL_SECONDS = 3600
MAX_ENTRIES = 500


class ResultCache[T: BaseModel]:
    def __init__(self, ttl_seconds: int = TTL_SECONDS) -> None:
        self._ttl = ttl_seconds
        self._entries: dict[str, tuple[float, T]] = {}

    def get(self, key: str) -> T | None:
        entry = self._entries.get(key)
        if not entry or time.monotonic() - entry[0] > self._ttl:
            return None
        result = entry[1]
        # Only models that report it are marked as coming from the cache.
        if "cached" not in type(result).model_fields:
            return result
        return result.model_copy(update={"cached": True})

    def put(self, key: str, result: T) -> None:
        if len(self._entries) >= MAX_ENTRIES:
            # Dictionaries keep insertion order, so this is the oldest entry.
            del self._entries[next(iter(self._entries))]
        self._entries[key] = (time.monotonic(), result)
