"""A hand-written hash table used as the in-memory index.

The assignment forbids relying on the language's built-in dictionary/map
types for the index, so this module implements a separate-chaining hash
table on top of plain Python lists.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

_INITIAL_CAPACITY = 16
_MAX_LOAD_FACTOR = 0.75

# Sentinel used to distinguish "no default supplied" from ``None``.
_MISSING = object()


class HashMap:
    """Separate-chaining hash table mapping string keys to arbitrary values.

    Each bucket is a list of ``[key, value]`` pairs. When the number of
    entries exceeds ``capacity * 0.75`` the table doubles in size and every
    entry is rehashed. Setting an existing key replaces its value, which
    gives "last write wins" semantics.
    """

    def __init__(self, capacity: int = _INITIAL_CAPACITY) -> None:
        self._capacity = max(1, capacity)
        self._buckets: list[list[list[Any]]] = [[] for _ in range(self._capacity)]
        self._size = 0

    # -- internal helpers -------------------------------------------------

    def _bucket(self, key: str) -> list[list[Any]]:
        """Return the bucket that ``key`` hashes into."""
        return self._buckets[hash(key) % self._capacity]

    def _resize(self, new_capacity: int) -> None:
        """Grow the table to ``new_capacity`` buckets and rehash all entries."""
        old_buckets = self._buckets
        self._capacity = new_capacity
        self._buckets = [[] for _ in range(new_capacity)]
        for bucket in old_buckets:
            for key, value in bucket:
                self._bucket(key).append([key, value])

    # -- public API -------------------------------------------------------

    def set(self, key: str, value: Any) -> None:
        """Insert ``key`` or overwrite its existing value."""
        bucket = self._bucket(key)
        for pair in bucket:
            if pair[0] == key:
                pair[1] = value
                return
        bucket.append([key, value])
        self._size += 1
        if self._size > self._capacity * _MAX_LOAD_FACTOR:
            self._resize(self._capacity * 2)

    def get(self, key: str, default: Any = None) -> Any:
        """Return the value for ``key`` or ``default`` if absent."""
        for pair_key, value in self._bucket(key):
            if pair_key == key:
                return value
        return default

    def delete(self, key: str) -> bool:
        """Remove ``key``. Return ``True`` if it was present."""
        bucket = self._bucket(key)
        for index, pair in enumerate(bucket):
            if pair[0] == key:
                bucket.pop(index)
                self._size -= 1
                return True
        return False

    def contains(self, key: str) -> bool:
        """Return ``True`` if ``key`` is present."""
        return self.get(key, _MISSING) is not _MISSING

    def clear(self) -> None:
        """Remove every entry and shrink back to the initial capacity."""
        self._capacity = _INITIAL_CAPACITY
        self._buckets = [[] for _ in range(self._capacity)]
        self._size = 0

    def keys(self) -> list[str]:
        """Return a list of all keys (in no particular order)."""
        return [pair[0] for bucket in self._buckets for pair in bucket]

    def items(self) -> list[tuple[str, Any]]:
        """Return a list of ``(key, value)`` tuples (in no particular order)."""
        return [(pair[0], pair[1]) for bucket in self._buckets for pair in bucket]

    def __len__(self) -> int:
        return self._size

    def __contains__(self, key: object) -> bool:
        return isinstance(key, str) and self.contains(key)

    def __iter__(self) -> Iterator[str]:
        return iter(self.keys())
