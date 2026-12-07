"""Black-box style tests of the CLI: pipe commands in, check stdout."""

import io
import os
import subprocess
import sys
import tempfile
import unittest

MAIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "main.py")


def run_cli(commands: list[str], cwd: str) -> list[str]:
    """Run main.py in ``cwd`` with the given commands on stdin."""
    proc = subprocess.run(
        [sys.executable, MAIN],
        input="\n".join(commands) + "\n",
        capture_output=True,
        text=True,
        cwd=cwd,
        timeout=10,
        check=True,
    )
    return proc.stdout.splitlines()


class CliTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = self._tmp.name

    def tearDown(self):
        self._tmp.cleanup()

    def test_set_get_missing(self):
        out = run_cli(["SET k v", "GET k", "GET missing"], self.dir)
        self.assertEqual(out, ["OK", "v", ""])
        self.assertTrue(os.path.exists(os.path.join(self.dir, "data.db")))

    def test_persists_across_runs(self):
        run_cli(["SET k v"], self.dir)
        self.assertEqual(run_cli(["GET k"], self.dir), ["v"])

    def test_range_with_quoted_empty_bounds(self):
        out = run_cli(["MSET a 1 b 2 c 3", 'RANGE "" b', 'RANGE b ""'], self.dir)
        self.assertEqual(out, ["OK", "a", "b", "END", "b", "c", "END"])

    def test_quoted_values_and_case_insensitive(self):
        out = run_cli(['set k "hello world"', "get k"], self.dir)
        self.assertEqual(out, ["OK", "hello world"])

    def test_exit_stops_processing(self):
        self.assertEqual(run_cli(["SET k v", "EXIT", "GET k"], self.dir), ["OK"])

    def test_errors(self):
        out = run_cli(["NOPE", "GET", "COMMIT"], self.dir)
        self.assertTrue(all(line.startswith("ERR") for line in out))

    def test_run_with_string_io(self):
        from kvstore.cli import run
        from kvstore.storage import AppendOnlyLog
        from kvstore.store import KVStore

        store = KVStore(AppendOnlyLog(os.path.join(self.dir, "data.db")))
        out = io.StringIO()
        run(store, io.StringIO("INCR c\nINCR c\nDECR c\n"), out)
        self.assertEqual(out.getvalue().splitlines(), ["1", "2", "1"])


if __name__ == "__main__":
    unittest.main()
