"""Unit tests for the hand-written HashMap index."""

import unittest

from kvstore.hashmap import HashMap


class HashMapTest(unittest.TestCase):
    def test_set_get_and_overwrite(self):
        m = HashMap()
        m.set("a", 1)
        m.set("a", 2)  # last write wins
        self.assertEqual(m.get("a"), 2)
        self.assertEqual(len(m), 1)

    def test_missing_key_returns_default(self):
        m = HashMap()
        self.assertIsNone(m.get("nope"))
        self.assertEqual(m.get("nope", "x"), "x")

    def test_delete(self):
        m = HashMap()
        m.set("a", 1)
        self.assertTrue(m.delete("a"))
        self.assertFalse(m.delete("a"))
        self.assertFalse(m.contains("a"))

    def test_none_value_is_still_contained(self):
        m = HashMap()
        m.set("a", None)
        self.assertTrue(m.contains("a"))

    def test_resize_keeps_all_entries(self):
        m = HashMap(capacity=2)
        for i in range(1000):
            m.set(f"k{i}", i)
        self.assertEqual(len(m), 1000)
        for i in range(1000):
            self.assertEqual(m.get(f"k{i}"), i)
        self.assertEqual(sorted(m.keys()), sorted(f"k{i}" for i in range(1000)))

    def test_clear(self):
        m = HashMap()
        m.set("a", 1)
        m.clear()
        self.assertEqual(len(m), 0)
        self.assertIsNone(m.get("a"))


if __name__ == "__main__":
    unittest.main()
