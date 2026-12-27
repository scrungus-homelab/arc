import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

from arc_lab.controller.dataset import Dataset


class Snapshots(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = folder.name
        self.store = Dataset(self.root, "one", "market", "prices", limit=100)

    def test_repeat_and_refresh(self):
        with ThreadPoolExecutor(2) as pool:
            first, duplicate = pool.map(self.store.capture, [[b"abc"], [b"a", b"bc"]])
        self.assertEqual(first, duplicate)
        newer = self.store.capture([b"abcd"])
        self.assertNotEqual(first, newer)
        self.assertEqual(self.store.verified(first).read_bytes(), b"abc")
        self.assertEqual(self.store.verified(newer).read_bytes(), b"abcd")

    def test_incomplete_export(self):
        def broken():
            yield b"partial"
            raise TimeoutError()

        with self.assertRaises(TimeoutError):
            self.store.capture(broken())
        with self.assertRaises(TypeError):
            self.store.capture(["bad"])
        for data in ([], [b"x" * 100, b"a"]):
            with self.assertRaises(ValueError):
                self.store.capture(data)
        self.assertFalse(list(self.store.root.iterdir()))

    def test_scope_and_tampering(self):
        first = self.store.capture([b"abc"])
        for scope in [
            ("two", "market", "prices"),
            ("one", "other", "prices"),
            ("one", "market", "sales"),
        ]:
            with self.assertRaises(ValueError):
                Dataset(self.root, *scope, limit=100).verified(first)
        with self.assertRaises(ValueError):
            replace(first, digest="../secret")
        path = self.store.verified(first)
        path.chmod(0o600)
        path.write_bytes(b"xyz")
        with self.assertRaises(ValueError):
            self.store.verified(first)
        with self.assertRaises(ValueError):
            self.store.capture([b"abc"])
