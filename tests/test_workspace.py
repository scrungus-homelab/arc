import os
import tempfile
import time
import unittest
import uuid
from pathlib import Path

from arc_lab.controller import workspace as w


class Workspace(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.identity = dict(
            campaign="demo",
            role="worker",
            base="a" * 40,
            main="b" * 40,
            package="c" * 40,
            image="example.invalid/test@sha256:" + "d" * 64,
            limit=200000,
            expires=int(time.time()) + 600,
            **{
                k: str(uuid.uuid4())
                for k in ("operation", "attempt", "workspace", "parent")
            },
        )
        self.files = {
            "request.json": b"{}",
            "artifacts/blob": bytes(range(256)),
            "source/code": b"x" * 100000,
        }
        for name, data in self.files.items():
            path = self.root / name
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(data)
        self.raw = w.seal(self.identity, self.files)

    def verify(self):
        return w.verify(self.root, self.raw, w.digest(self.raw))

    def test_repeat(self):
        self.assertEqual(self.verify(), self.files)
        self.assertEqual(self.verify(), self.files)

    def test_metadata(self):
        for update in (
            dict(limit=100),
            dict(expires=1),
            dict(parent=None),
            dict(role="other"),
            dict(package="main"),
            dict(image="test:latest"),
            dict(main="abc"),
            dict(limit=True),
            dict(workspace=self.identity["attempt"]),
        ):
            with self.subTest(update=update), self.assertRaises(ValueError):
                w.seal(dict(self.identity, **update), self.files)
        with self.assertRaises(ValueError):
            w.open_manifest(self.raw, "0" * 64)
        for raw in (
            self.raw + b" ",
            self.raw.replace(b'"version":1', b'"version":2'),
            self.raw.replace(b'"version":1', b'"version":1,"version":1'),
        ):
            with self.assertRaises(ValueError):
                w.open_manifest(raw, w.digest(raw))

    def test_paths(self):
        for name in (
            "source",
            "source/../x",
            "/etc/passwd",
            "source/.git/config",
            "source/a\\b",
            "source//a",
            "protected/oracle",
            "source/code/file",
        ):
            with self.subTest(name=name), self.assertRaises(ValueError):
                w.seal(self.identity, {**self.files, name: b""})

    def test_untrusted_tree(self):
        path = self.root / "source/code"
        path.write_bytes(b"y" * 100000)
        with self.assertRaises(ValueError):
            self.verify()
        path.unlink()
        with self.assertRaises(ValueError):
            self.verify()
        for create in (
            lambda: path.symlink_to(self.root / "request.json"),
            lambda: os.link(self.root / "request.json", path),
            lambda: os.mkfifo(path),
        ):
            create()
            with self.assertRaises(ValueError):
                self.verify()
            path.unlink()
        path.parent.rmdir()
        path.parent.symlink_to(self.root / "artifacts")
        with self.assertRaises(ValueError):
            self.verify()

    def test_unexpected(self):
        (self.root / "extra").touch()
        with self.assertRaises(ValueError):
            self.verify()
