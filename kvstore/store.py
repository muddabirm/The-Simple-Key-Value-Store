"""Core key-value store logic: data types, expiration and transactions.

All mutations are expressed as *records* (small lists such as
``["SET", key, value]``). A record is first applied to the in-memory index
by :meth:`KVStore._apply` and then appended to the log. Replaying the log
on startup runs exactly the same ``_apply`` code, so the rebuilt state is
always identical to the state before the restart.
"""

from __future__ import annotations

import time
from typing import Any

from kvstore.hashmap import HashMap
from kvstore.storage import AppendOnlyLog, Record

STRING = "string"
LIST = "list"
HASH = "hash"


class KVError(Exception):
    """A user-facing error (bad arguments, wrong type, ...)."""


class Entry:
    """A value stored under a key, with its type and optional expiry."""

    __slots__ = ("kind", "value", "expire_at")

    def __init__(self, kind: str, value: Any, expire_at: int | None = None) -> None:
        self.kind = kind
        self.value = value
        self.expire_at = expire_at  # absolute time in ms since epoch, or None


def now_ms() -> int:
    """Current wall-clock time in milliseconds."""
    return int(time.time() * 1000)


class KVStore:
    """Persistent key-value store supporting strings, lists and hashes."""

    def __init__(self, log: AppendOnlyLog, clock=now_ms) -> None:
        self._log = log
        self._clock = clock
        self._index = HashMap()
        self._txn: list[Record] | None = None
        self._load()

    # ------------------------------------------------------------------
    # Persistence plumbing
    # ------------------------------------------------------------------

    def _load(self) -> None:
        """Rebuild the in-memory index by replaying the log."""
        self._index.clear()
        for record in self._log.replay():
            try:
                self._apply(record)
            except (KVError, ValueError, TypeError, IndexError):
                # Ignore records that cannot be applied rather than
                # refusing to start; later records still win.
                continue

    def _commit(self, *records: Record) -> None:
        """Apply records to memory, then persist (or buffer in a txn)."""
        for record in records:
            self._apply(record)
        if self._txn is not None:
            self._txn.extend(records)
        else:
            self._log.append_many(list(records))

    def _apply(self, record: Record) -> None:
        """Apply a single log record to the in-memory index."""
        op = record[0]
        if op == "TXN":
            for inner in record[1]:
                self._apply(inner)
        elif op == "SET":
            self._index.set(record[1], Entry(STRING, record[2]))
        elif op == "DEL":
            self._index.delete(record[1])
        elif op == "FLUSHDB":
            self._index.clear()
        elif op == "EXPIREAT":
            entry = self._index.get(record[1])
            if entry is not None:
                entry.expire_at = record[2]
        elif op == "INCRBY":
            entry = self._index.get(record[1])
            current = int(entry.value) if entry is not None else 0
            if entry is None:
                self._index.set(record[1], Entry(STRING, str(current + record[2])))
            else:
                entry.value = str(current + record[2])
        elif op == "HSET":
            entry = self._index.get(record[1])
            if entry is None:
                entry = Entry(HASH, HashMap())
                self._index.set(record[1], entry)
            entry.value.set(record[2], record[3])
        elif op in ("LPUSH", "RPUSH"):
            entry = self._index.get(record[1])
            if entry is None:
                entry = Entry(LIST, [])
                self._index.set(record[1], entry)
            if op == "LPUSH":
                entry.value.insert(0, record[2])
            else:
                entry.value.append(record[2])
        elif op in ("LPOP", "RPOP"):
            entry = self._index.get(record[1])
            if entry is not None and entry.value:
                entry.value.pop(0 if op == "LPOP" else -1)
                if not entry.value:
                    self._index.delete(record[1])
        else:
            raise KVError(f"unknown log record {op!r}")

    # ------------------------------------------------------------------
    # Lookup helpers
    # ------------------------------------------------------------------

    def _lookup(self, key: str) -> Entry | None:
        """Return the live entry for ``key``, lazily evicting expired ones."""
        entry = self._index.get(key)
        if entry is None:
            return None
        if entry.expire_at is not None and entry.expire_at <= self._clock():
            self._index.delete(key)
            return None
        return entry

    def _typed(self, key: str, kind: str) -> Entry | None:
        """Return the entry for ``key`` if it is of ``kind``; else raise."""
        entry = self._lookup(key)
        if entry is not None and entry.kind != kind:
            raise KVError("WRONGTYPE Operation against a key holding the wrong kind of value")
        return entry

    # ------------------------------------------------------------------
    # Basic string commands
    # ------------------------------------------------------------------

    def set(self, key: str, value: str) -> None:
        """Store ``value`` under ``key`` (clearing any TTL)."""
        self._commit(["SET", key, value])

    def get(self, key: str) -> str | None:
        """Return the string stored at ``key`` or ``None``."""
        entry = self._typed(key, STRING)
        return None if entry is None else entry.value

    def mset(self, pairs: list[tuple[str, str]]) -> None:
        """Set several keys at once (persisted as one atomic record)."""
        records = [["SET", k, v] for k, v in pairs]
        self._commit(["TXN", records])

    def mget(self, keys: list[str]) -> list[str | None]:
        """Return the values of several keys; non-strings read as ``None``."""
        result: list[str | None] = []
        for key in keys:
            entry = self._lookup(key)
            result.append(entry.value if entry is not None and entry.kind == STRING else None)
        return result

    def delete(self, keys: list[str]) -> int:
        """Delete keys and return how many existed."""
        existing = [k for k in keys if self._lookup(k) is not None]
        if existing:
            self._commit(*[["DEL", k] for k in existing])
        return len(existing)

    def exists(self, keys: list[str]) -> int:
        """Return how many of ``keys`` exist."""
        return sum(1 for k in keys if self._lookup(k) is not None)

    def flushdb(self) -> None:
        """Remove every key."""
        self._commit(["FLUSHDB"])

    # ------------------------------------------------------------------
    # Expiration
    # ------------------------------------------------------------------

    def expire(self, key: str, seconds: int) -> int:
        """Set a TTL on ``key``. Return 1 if set, 0 if the key is missing."""
        if self._lookup(key) is None:
            return 0
        if seconds <= 0:
            self._commit(["DEL", key])
        else:
            self._commit(["EXPIREAT", key, self._clock() + seconds * 1000])
        return 1

    def ttl(self, key: str) -> int:
        """Remaining TTL in seconds; -1 if no TTL, -2 if missing."""
        entry = self._lookup(key)
        if entry is None:
            return -2
        if entry.expire_at is None:
            return -1
        remaining_ms = entry.expire_at - self._clock()
        return max(0, (remaining_ms + 500) // 1000)

    # ------------------------------------------------------------------
    # Range queries
    # ------------------------------------------------------------------

    def range(self, start: str, end: str) -> list[str]:
        """Return sorted keys with ``start <= key <= end``.

        An empty string for either bound means "unbounded" on that side.
        """
        keys = [k for k in self._index.keys() if self._lookup(k) is not None]
        return sorted(k for k in keys if (not start or k >= start) and (not end or k <= end))

    # ------------------------------------------------------------------
    # Transactions
    # ------------------------------------------------------------------

    @property
    def in_transaction(self) -> bool:
        """``True`` while a BEGIN block is open."""
        return self._txn is not None

    def begin(self) -> None:
        """Open a transaction; writes are buffered until COMMIT."""
        if self._txn is not None:
            raise KVError("transaction already in progress")
        self._txn = []

    def commit(self) -> None:
        """Persist every buffered write as one atomic log record."""
        if self._txn is None:
            raise KVError("no transaction in progress")
        records, self._txn = self._txn, None
        if records:
            self._log.append(["TXN", records])

    def abort(self) -> None:
        """Discard buffered writes and restore the last committed state."""
        if self._txn is None:
            raise KVError("no transaction in progress")
        self._txn = None
        self._load()

    # ------------------------------------------------------------------
    # Hashes
    # ------------------------------------------------------------------

    def hset(self, key: str, pairs: list[tuple[str, str]]) -> int:
        """Set hash fields; return the number of newly created fields."""
        entry = self._typed(key, HASH)
        added = sum(1 for f, _ in pairs if entry is None or not entry.value.contains(f))
        self._commit(*[["HSET", key, f, v] for f, v in pairs])
        return added

    def hget(self, key: str, field: str) -> str | None:
        """Return one hash field or ``None``."""
        entry = self._typed(key, HASH)
        return None if entry is None else entry.value.get(field)

    def hgetall(self, key: str) -> list[tuple[str, str]]:
        """Return all ``(field, value)`` pairs, sorted by field."""
        entry = self._typed(key, HASH)
        return [] if entry is None else sorted(entry.value.items())

    # ------------------------------------------------------------------
    # Lists
    # ------------------------------------------------------------------

    def push(self, key: str, values: list[str], left: bool) -> int:
        """LPUSH/RPUSH values; return the new list length."""
        self._typed(key, LIST)
        op = "LPUSH" if left else "RPUSH"
        self._commit(*[[op, key, v] for v in values])
        entry = self._lookup(key)
        return len(entry.value) if entry is not None else 0

    def pop(self, key: str, left: bool) -> str | None:
        """LPOP/RPOP one element, or ``None`` if the list is empty."""
        entry = self._typed(key, LIST)
        if entry is None or not entry.value:
            return None
        value = entry.value[0 if left else -1]
        self._commit(["LPOP" if left else "RPOP", key])
        return value

    def lrange(self, key: str, start: int, stop: int) -> list[str]:
        """Return list elements from ``start`` to ``stop`` inclusive.

        Negative indexes count from the end (-1 is the last element).
        """
        entry = self._typed(key, LIST)
        if entry is None:
            return []
        length = len(entry.value)
        if start < 0:
            start = max(0, length + start)
        if stop < 0:
            stop = length + stop
        stop = min(stop, length - 1)
        if start > stop:
            return []
        return entry.value[start : stop + 1]

    # ------------------------------------------------------------------
    # Counters
    # ------------------------------------------------------------------

    def incrby(self, key: str, delta: int) -> int:
        """Add ``delta`` to the integer at ``key`` (missing = 0)."""
        entry = self._typed(key, STRING)
        current = 0
        if entry is not None:
            try:
                current = int(entry.value)
            except ValueError as exc:
                raise KVError("value is not an integer or out of range") from exc
        self._commit(["INCRBY", key, delta])
        return current + delta
