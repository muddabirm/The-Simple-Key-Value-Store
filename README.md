# EUID:mm1883
# Simple Key-Value Store

A persistent key-value store in Python. Every write goes to an append-only
log (`data.db`), and the log is replayed on startup to rebuild the in-memory
index. The index is a hash table written for this project (`kvstore/hashmap.py`),
not Python's built-in `dict`.

## Running

Needs Python 3.10 or newer. There are no third-party dependencies.

```bash
python3 main.py
```

Commands are read from stdin and replies go to stdout, so the program can be
used interactively or by piping commands in:

```bash
printf 'SET name alice\nGET name\nEXIT\n' | python3 main.py
```

## Commands

| Command | Reply |
|---|---|
| `SET <key> <value>` | `OK` |
| `GET <key>` | the value, or an empty line if the key is missing |
| `DEL <key> [key ...]` | number of keys deleted |
| `EXISTS <key> [key ...]` | number of keys that exist |
| `MSET <k1> <v1> [k2 v2 ...]` | `OK` |
| `MGET <k1> [k2 ...]` | one line per key (empty if missing) |
| `EXPIRE <key> <seconds>` | `1` if the TTL was set, `0` if the key is missing |
| `TTL <key>` | seconds left, `-1` if no TTL, `-2` if missing or expired |
| `RANGE <start> <end>` | keys in `[start, end]` in sorted order, then `END` (`""` = no bound) |
| `BEGIN` / `COMMIT` / `ABORT` | `OK` |
| `HSET <hash> <field> <value> [field value ...]` | number of new fields |
| `HGET <hash> <field>` | the value, or an empty line |
| `HGETALL <hash>` | field and value on alternating lines |
| `LPUSH` / `RPUSH <key> <value> [value ...]` | new list length |
| `LPOP` / `RPOP <key>` | the popped value, or an empty line |
| `LRANGE <key> <start> <stop>` | one element per line (negative indexes count from the end) |
| `INCR` / `DECR <key>` | the new value |
| `FLUSHDB` | `OK` |
| `EXIT` / `QUIT` | closes the program |

Command names are case-insensitive. Arguments can be quoted
(`SET k "hello world"`). Errors are printed as `ERR <message>`.

## Design

- **`kvstore/hashmap.py`**: a hash table with separate chaining. It doubles in
  size when the load factor goes above 0.75. Setting an existing key replaces
  its value, so the last write wins.
- **`kvstore/storage.py`**: the append-only log. Each mutation is one JSON line.
  Every write is flushed and `fsync`'d right away. A torn last line (from a
  crash mid-write) is skipped during replay.
- **`kvstore/store.py`**: the store logic. Each mutation is expressed as a log
  record, such as `["SET", k, v]`. The same `_apply` function runs for live
  commands and for log replay, so the state after a restart matches the state
  before it.
  - **Expiration** is stored as an absolute timestamp, so it still applies
    after a restart. Expired keys are removed lazily, when they are next read.
  - **Transactions** buffer their log records. You can read your own writes
    inside a transaction. `COMMIT` writes the buffered records as a single
    `["TXN", [...]]` line, so replay applies all of them or none.
    `ABORT` rebuilds memory from the log.
- **`kvstore/cli.py`**: parses each command and dispatches it to the store.

## Testing and linting

```bash
python -m unittest discover -s tests -v
ruff check . && ruff format --check .
```

GitHub Actions (`.github/workflows/ci.yml`) runs both on every push.

## Gradebot

```bash
gradebot project1 --dir . --run "python3 main.py"
```
