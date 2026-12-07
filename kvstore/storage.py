"""Append-only log persistence.

Every mutation is written to ``data.db`` as one JSON-encoded line, flushed
and fsync'd immediately so that it survives the process being killed. On
startup the log is replayed from the beginning to rebuild the in-memory
index. A transaction is written as a single ``["TXN", [...]]`` line so that
it is applied all-or-nothing on replay.
"""

from __future__ import annotations

import json
import os
from collections.abc import Iterator

Record = list  # e.g. ["SET", "key", "value"]

DEFAULT_PATH = "data.db"


class AppendOnlyLog:
    """Durable, append-only record log stored in a single file."""

    def __init__(self, path: str = DEFAULT_PATH) -> None:
        self.path = path

    def append(self, record: Record) -> None:
        """Append one record and force it to disk."""
        self.append_many([record])

    def append_many(self, records: list[Record]) -> None:
        """Append several records with a single write and fsync."""
        if not records:
            return
        data = "".join(json.dumps(r, separators=(",", ":")) + "\n" for r in records)
        with open(self.path, "a", encoding="utf-8") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())

    def touch(self) -> None:
        """Create the log file if it does not exist yet."""
        with open(self.path, "a", encoding="utf-8"):
            pass

    def replay(self) -> Iterator[Record]:
        """Yield every valid record in the log, oldest first.

        A torn final line (e.g. from a crash mid-write) or any other
        malformed line is skipped rather than aborting recovery.
        """
        if not os.path.exists(self.path):
            return
        with open(self.path, encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                try:
                    record = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(record, list) and record:
                    yield record
