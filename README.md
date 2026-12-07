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
```bash
printf 'SET name alice\nGET name\nEXIT\n' | python3 main.py
```

## Commands

## Supported Commands

### Basic Key-Value
* `SET <key> <value>` - sets the value for a key (prints `OK`)
* `GET <key>` - prints the value of the key, or a blank line if it doesn't exist
* `DEL <key> [key ...]` - deletes one or more keys and prints how many were removed
* `EXISTS <key> [key ...]` - prints how many of the given keys exist
* `MSET <k1> <v1> [k2 v2 ...]` - sets multiple key-value pairs at once (prints `OK`)
* `MGET <k1> [k2 ...]` - prints the values for multiple keys, one per line (blank line if missing)
* `INCR <key>` / `DECR <key>` - increments or decrements an integer value and prints the result

### Expiration & Range
* `EXPIRE <key> <seconds>` - sets a timeout on a key (prints `1` if set, `0` if key doesn't exist)
* `TTL <key>` - prints remaining time in seconds (`-1` if no expiration, `-2` if missing/expired)
* `RANGE <start> <end>` - prints keys between `start` and `end` in sorted order, followed by `END` (use `""` for no bound)

### Transactions
* `BEGIN` - starts a transaction block (prints `OK`)
* `COMMIT` - saves all changes made during the transaction (prints `OK`)
* `ABORT` - cancels the transaction and rolls back changes (prints `OK`)

### Hashes
* `HSET <hash> <field> <value> [field value ...]` - sets fields in a hash and prints how many new fields were added
* `HGET <hash> <field>` - prints the value of a hash field, or a blank line if not found
* `HGETALL <hash>` - prints all fields and values in a hash on alternating lines

### Lists
* `LPUSH <key> <value> [value ...]` / `RPUSH <key> <value> [value ...]` - adds values to the front or back of a list and prints the new length
* `LPOP <key>` / `RPOP <key>` - removes and prints the first or last item (or a blank line if empty)
* `LRANGE <key> <start> <stop>` - prints list elements from `start` to `stop`, one per line (supports negative indexing)

### Other
* `FLUSHDB` - clears all keys from the database (prints `OK`)
* `EXIT` / `QUIT` - exits the program

Command names are case-insensitive. Arguments can be quoted
(`SET k "hello world"`). Errors are printed as `ERR <message>`.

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

<img width="1815" height="984" alt="image" src="https://github.com/user-attachments/assets/9b0187d8-454d-453b-af63-b26a2058192d" />
