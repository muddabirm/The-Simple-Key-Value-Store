"""EUID:mm1883
Command-line front end: parses commands from stdin, prints to stdout.

Output conventions (one response per command, every line flushed):

* Missing values print an empty line.
* Integer replies print the number.
* Commands with no meaningful reply print ``OK``.
* Multi-value replies print one value per line; ``RANGE`` ends with ``END``.
* Errors print ``ERR <message>``.
"""

from __future__ import annotations

import shlex
import sys
from collections.abc import Callable
from typing import TextIO

from kvstore.hashmap import HashMap
from kvstore.store import KVError, KVStore

Handler = Callable[[KVStore, list[str]], list[str]]


class ExitRequested(Exception):
    """Raised by the EXIT command to stop the read loop."""


def _nil(value: str | None) -> str:
    """Format a possibly-missing value: missing values are an empty line."""
    return "" if value is None else value


def _int(text: str) -> int:
    """Parse an integer argument or raise a user-facing error."""
    try:
        return int(text)
    except ValueError as exc:
        raise KVError("value is not an integer or out of range") from exc


def _arity(args: list[str], minimum: int, maximum: int | None = None) -> None:
    """Validate the number of arguments."""
    if len(args) < minimum or (maximum is not None and len(args) > maximum):
        raise KVError("wrong number of arguments")


def _pairs(args: list[str]) -> list[tuple[str, str]]:
    """Group ``a b c d`` into ``[(a, b), (c, d)]``."""
    if not args or len(args) % 2:
        raise KVError("wrong number of arguments")
    return [(args[i], args[i + 1]) for i in range(0, len(args), 2)]


def _lines(values: list[str]) -> list[str]:
    """Return values one per line, or a single empty line if none."""
    return values if values else [""]


# -- command handlers -------------------------------------------------------


def cmd_set(store: KVStore, args: list[str]) -> list[str]:
    _arity(args, 2, 2)
    store.set(args[0], args[1])
    return ["OK"]


def cmd_get(store: KVStore, args: list[str]) -> list[str]:
    _arity(args, 1, 1)
    return [_nil(store.get(args[0]))]


def cmd_del(store: KVStore, args: list[str]) -> list[str]:
    _arity(args, 1)
    return [str(store.delete(args))]


def cmd_exists(store: KVStore, args: list[str]) -> list[str]:
    _arity(args, 1)
    return [str(store.exists(args))]


def cmd_mset(store: KVStore, args: list[str]) -> list[str]:
    store.mset(_pairs(args))
    return ["OK"]


def cmd_mget(store: KVStore, args: list[str]) -> list[str]:
    _arity(args, 1)
    return [_nil(v) for v in store.mget(args)]


def cmd_expire(store: KVStore, args: list[str]) -> list[str]:
    _arity(args, 2, 2)
    return [str(store.expire(args[0], _int(args[1])))]


def cmd_ttl(store: KVStore, args: list[str]) -> list[str]:
    _arity(args, 1, 1)
    return [str(store.ttl(args[0]))]


def cmd_range(store: KVStore, args: list[str]) -> list[str]:
    _arity(args, 2, 2)
    return [*store.range(args[0], args[1]), "END"]


def cmd_begin(store: KVStore, args: list[str]) -> list[str]:
    _arity(args, 0, 0)
    store.begin()
    return ["OK"]


def cmd_commit(store: KVStore, args: list[str]) -> list[str]:
    _arity(args, 0, 0)
    store.commit()
    return ["OK"]


def cmd_abort(store: KVStore, args: list[str]) -> list[str]:
    _arity(args, 0, 0)
    store.abort()
    return ["OK"]


def cmd_hset(store: KVStore, args: list[str]) -> list[str]:
    _arity(args, 3)
    return [str(store.hset(args[0], _pairs(args[1:])))]


def cmd_hget(store: KVStore, args: list[str]) -> list[str]:
    _arity(args, 2, 2)
    return [_nil(store.hget(args[0], args[1]))]


def cmd_hgetall(store: KVStore, args: list[str]) -> list[str]:
    _arity(args, 1, 1)
    out: list[str] = []
    for field, value in store.hgetall(args[0]):
        out.extend([field, value])
    return _lines(out)


def cmd_lpush(store: KVStore, args: list[str]) -> list[str]:
    _arity(args, 2)
    return [str(store.push(args[0], args[1:], left=True))]


def cmd_rpush(store: KVStore, args: list[str]) -> list[str]:
    _arity(args, 2)
    return [str(store.push(args[0], args[1:], left=False))]


def cmd_lpop(store: KVStore, args: list[str]) -> list[str]:
    _arity(args, 1, 1)
    return [_nil(store.pop(args[0], left=True))]


def cmd_rpop(store: KVStore, args: list[str]) -> list[str]:
    _arity(args, 1, 1)
    return [_nil(store.pop(args[0], left=False))]


def cmd_lrange(store: KVStore, args: list[str]) -> list[str]:
    _arity(args, 3, 3)
    return _lines(store.lrange(args[0], _int(args[1]), _int(args[2])))


def cmd_incr(store: KVStore, args: list[str]) -> list[str]:
    _arity(args, 1, 1)
    return [str(store.incrby(args[0], 1))]


def cmd_decr(store: KVStore, args: list[str]) -> list[str]:
    _arity(args, 1, 1)
    return [str(store.incrby(args[0], -1))]


def cmd_flushdb(store: KVStore, args: list[str]) -> list[str]:
    _arity(args, 0, 0)
    store.flushdb()
    return ["OK"]


def cmd_exit(_store: KVStore, _args: list[str]) -> list[str]:
    raise ExitRequested


def _build_commands() -> HashMap:
    """Build the command dispatch table (using our own HashMap)."""
    table = HashMap()
    for name, handler in [
        ("SET", cmd_set),
        ("GET", cmd_get),
        ("DEL", cmd_del),
        ("EXISTS", cmd_exists),
        ("MSET", cmd_mset),
        ("MGET", cmd_mget),
        ("EXPIRE", cmd_expire),
        ("TTL", cmd_ttl),
        ("RANGE", cmd_range),
        ("BEGIN", cmd_begin),
        ("COMMIT", cmd_commit),
        ("ABORT", cmd_abort),
        ("HSET", cmd_hset),
        ("HGET", cmd_hget),
        ("HGETALL", cmd_hgetall),
        ("LPUSH", cmd_lpush),
        ("RPUSH", cmd_rpush),
        ("LPOP", cmd_lpop),
        ("RPOP", cmd_rpop),
        ("LRANGE", cmd_lrange),
        ("INCR", cmd_incr),
        ("DECR", cmd_decr),
        ("FLUSHDB", cmd_flushdb),
        ("EXIT", cmd_exit),
        ("QUIT", cmd_exit),
    ]:
        table.set(name, handler)
    return table


COMMANDS = _build_commands()


def execute(store: KVStore, line: str) -> list[str]:
    """Execute one input line and return the response lines.

    Raises :class:`ExitRequested` for EXIT/QUIT. Blank lines return ``[]``.
    """
    try:
        tokens = shlex.split(line)
    except ValueError as exc:
        return [f"ERR {exc}"]
    if not tokens:
        return []
    name, args = tokens[0].upper(), tokens[1:]
    handler: Handler | None = COMMANDS.get(name)
    if handler is None:
        return [f"ERR unknown command '{tokens[0]}'"]
    try:
        return handler(store, args)
    except KVError as exc:
        return [f"ERR {exc}"]


def run(store: KVStore, stdin: TextIO = sys.stdin, stdout: TextIO = sys.stdout) -> None:
    """Read commands until EXIT or end of input."""
    interactive = stdin.isatty()
    while True:
        if interactive:
            stdout.write("> ")
            stdout.flush()
        line = stdin.readline()
        if not line:  # EOF
            break
        try:
            output = execute(store, line)
        except ExitRequested:
            break
        if output:
            stdout.write("\n".join(output) + "\n")
            stdout.flush()
