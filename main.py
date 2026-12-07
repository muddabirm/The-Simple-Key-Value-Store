"""Entry point: ``python3 main.py`` starts the key-value store REPL."""

from kvstore.cli import run
from kvstore.storage import AppendOnlyLog
from kvstore.store import KVStore


def main() -> None:
    """Open (or create) data.db in the current directory and serve stdin."""
    log = AppendOnlyLog("data.db")
    log.touch()
    run(KVStore(log))


if __name__ == "__main__":
    main()
