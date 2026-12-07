"""Unit tests for KVStore semantics and persistence."""

import os
import tempfile
import unittest

from kvstore.storage import AppendOnlyLog
from kvstore.store import KVError, KVStore


class FakeClock:
    """Controllable clock (milliseconds) for TTL tests."""

    def __init__(self) -> None:
        self.ms = 1_000_000

    def __call__(self) -> int:
        return self.ms


class StoreTestBase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self._tmp.name, "data.db")
        self.clock = FakeClock()
        self.store = self.open()

    def tearDown(self):
        self._tmp.cleanup()

    def open(self) -> KVStore:
        """Open a fresh store instance over the same log (simulates restart)."""
        return KVStore(AppendOnlyLog(self.path), clock=self.clock)


class BasicTest(StoreTestBase):
    def test_set_get_overwrite(self):
        self.store.set("k", "v1")
        self.store.set("k", "v2")
        self.assertEqual(self.store.get("k"), "v2")

    def test_missing_get(self):
        self.assertIsNone(self.store.get("nope"))

    def test_set_creates_data_file(self):
        self.store.set("k", "v")
        self.assertTrue(os.path.exists(self.path))

    def test_del_exists(self):
        self.store.set("k", "v")
        self.assertEqual(self.store.exists(["k"]), 1)
        self.assertEqual(self.store.delete(["k", "other"]), 1)
        self.assertEqual(self.store.exists(["k"]), 0)
        self.assertIsNone(self.store.get("k"))

    def test_mset_mget(self):
        self.store.mset([("a", "1"), ("b", "2")])
        self.assertEqual(self.store.mget(["b", "a", "z"]), ["2", "1", None])

    def test_flushdb(self):
        self.store.mset([("a", "1"), ("b", "2")])
        self.store.flushdb()
        self.assertEqual(self.store.mget(["a", "b"]), [None, None])

    def test_range(self):
        self.store.mset([(k, k.upper()) for k in "edcba"])
        self.assertEqual(self.store.range("b", "d"), ["b", "c", "d"])
        self.assertEqual(self.store.range("", "c"), ["a", "b", "c"])
        self.assertEqual(self.store.range("d", ""), ["d", "e"])


class PersistenceTest(StoreTestBase):
    def test_survives_restart(self):
        self.store.set("k", "v1")
        self.store.set("k", "v2")
        self.store.delete(["k"])
        self.store.set("x", "y")
        self.store.push("l", ["a", "b"], left=False)
        self.store.hset("h", [("f", "v")])
        self.store.incrby("n", 5)
        restarted = self.open()
        self.assertIsNone(restarted.get("k"))
        self.assertEqual(restarted.get("x"), "y")
        self.assertEqual(restarted.lrange("l", 0, -1), ["a", "b"])
        self.assertEqual(restarted.hget("h", "f"), "v")
        self.assertEqual(restarted.get("n"), "5")

    def test_torn_last_line_is_ignored(self):
        self.store.set("k", "v")
        with open(self.path, "a", encoding="utf-8") as handle:
            handle.write('["SET","bad"')  # simulated crash mid-write
        self.assertEqual(self.open().get("k"), "v")


class TTLTest(StoreTestBase):
    def test_expire_and_ttl(self):
        self.store.set("k", "v")
        self.assertEqual(self.store.ttl("k"), -1)
        self.assertEqual(self.store.expire("k", 10), 1)
        self.assertEqual(self.store.ttl("k"), 10)
        self.clock.ms += 10_001
        self.assertIsNone(self.store.get("k"))
        self.assertEqual(self.store.ttl("k"), -2)

    def test_expire_missing_key(self):
        self.assertEqual(self.store.expire("nope", 10), 0)

    def test_expiry_persists(self):
        self.store.set("k", "v")
        self.store.expire("k", 5)
        self.clock.ms += 6_000
        self.assertIsNone(self.open().get("k"))

    def test_set_clears_ttl(self):
        self.store.set("k", "v")
        self.store.expire("k", 5)
        self.store.set("k", "v2")
        self.assertEqual(self.store.ttl("k"), -1)


class TransactionTest(StoreTestBase):
    def test_abort_discards_writes(self):
        self.store.set("keep", "1")
        self.store.begin()
        self.store.set("t", "v")
        self.store.delete(["keep"])
        self.assertEqual(self.store.get("t"), "v")  # read your writes
        self.store.abort()
        self.assertIsNone(self.store.get("t"))
        self.assertEqual(self.store.get("keep"), "1")

    def test_uncommitted_writes_not_persisted(self):
        self.store.begin()
        self.store.set("t", "v")
        self.assertIsNone(self.open().get("t"))

    def test_commit_persists(self):
        self.store.begin()
        self.store.set("t", "v")
        self.store.commit()
        self.assertEqual(self.open().get("t"), "v")

    def test_commit_without_begin_errors(self):
        with self.assertRaises(KVError):
            self.store.commit()
        with self.assertRaises(KVError):
            self.store.abort()


class CollectionsTest(StoreTestBase):
    def test_lists(self):
        self.store.push("l", ["item1"], left=True)
        self.store.push("l", ["item2"], left=False)
        self.store.push("l", ["item3"], left=True)
        self.assertEqual(self.store.lrange("l", 0, -1), ["item3", "item1", "item2"])
        self.assertEqual(self.store.lrange("l", 1, 1), ["item1"])
        self.assertEqual(self.store.pop("l", left=True), "item3")
        self.assertEqual(self.store.pop("l", left=False), "item2")

    def test_hashes(self):
        self.assertEqual(self.store.hset("h", [("f1", "v1"), ("f2", "v2")]), 2)
        self.assertEqual(self.store.hset("h", [("f1", "new")]), 0)
        self.assertEqual(self.store.hget("h", "f1"), "new")
        self.assertEqual(self.store.hgetall("h"), [("f1", "new"), ("f2", "v2")])

    def test_wrong_type(self):
        self.store.set("s", "v")
        with self.assertRaises(KVError):
            self.store.push("s", ["x"], left=True)

    def test_incr_decr(self):
        self.assertEqual(self.store.incrby("c", 1), 1)
        self.assertEqual(self.store.incrby("c", 1), 2)
        self.assertEqual(self.store.incrby("c", -1), 1)

    def test_incr_non_integer(self):
        self.store.set("s", "abc")
        with self.assertRaises(KVError):
            self.store.incrby("s", 1)


if __name__ == "__main__":
    unittest.main()
