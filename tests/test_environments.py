import hashlib
import io
import tarfile
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from runner.environment.unpack import unpack
from runner.environment.builder import Archive, compose, recipe


class Environment(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.base = "registry.invalid/sandbox@sha256:" + "a" * 64
        self.tool = Archive("tool", "1", 1, hashlib.sha256(b"x").hexdigest())

    def archive(self, *files):
        data = io.BytesIO()
        with tarfile.open(fileobj=data, mode="w:gz") as tar:
            for path, kind, mode in files:
                info = tarfile.TarInfo(path)
                info.mode, info.type = mode, kind
                info.size = 1
                tar.addfile(info, io.BytesIO(b"x"))
        data.seek(0)
        return data

    def test_input_binding(self):
        other = replace(self.tool, name="other")
        self.assertEqual(recipe(self.base, [self.tool, other]), recipe(self.base, [other, self.tool]))
        self.assertNotEqual(recipe(self.base, [self.tool]), recipe(self.base, [other]))
        for tool in (replace(self.tool, name="a/b"), replace(self.tool, name="x\nRUN bad"),
                     replace(self.tool, sha256="latest")):
            with self.assertRaises(ValueError):
                recipe(self.base, [tool])
        with self.assertRaises(ValueError):
            recipe(self.base, [self.tool, self.tool])
        with self.assertRaises(ValueError):
            recipe("registry.invalid/sandbox:latest", [self.tool])

    def test_corrupt_input_never_reaches_builder(self):
        path = self.root / "artifact"
        with patch("runner.environment.builder.subprocess.run") as run:
            for data in (b"", b"y", b"xx"):
                path.write_bytes(data)
                with self.assertRaises(ValueError), compose(self.base, [(self.tool, path)]):
                    self.fail("corrupt artifact accepted")
            run.assert_not_called()

    def test_archive_confinement(self):
        for path in ("/opt/tools/codex", "tool/../other", "tool/bin/.wh.launcher",
                     "tool/./bin", "tool//bin", "other/bin/x"):
            with self.assertRaises(ValueError):
                unpack(self.archive((path, tarfile.REGTYPE, 0o755)), self.root, "tool")
        for kind in (tarfile.SYMTYPE, tarfile.LNKTYPE, tarfile.CHRTYPE, tarfile.FIFOTYPE):
            with self.assertRaises(ValueError):
                unpack(self.archive(("tool/bin/x", kind, 0o755)), self.root, "tool")
        with self.assertRaises(ValueError):
            unpack(self.archive(("tool/bin/x", tarfile.REGTYPE, 0o4755)), self.root, "tool")
        self.assertEqual(list(self.root.iterdir()), [])

    def test_limit_and_modes(self):
        item = ("tool/bin/x", tarfile.REGTYPE, 0o777)
        with self.assertRaises(ValueError):
            unpack(self.archive(item), self.root, "tool", limit=0)
        unpack(self.archive(item), self.root, "tool")
        path = self.root / item[0]
        self.assertEqual(path.read_bytes(), b"x")
        self.assertEqual(path.stat().st_mode & 0o777, 0o555)
        with self.assertRaises(FileExistsError):
            unpack(self.archive(item), self.root, "tool")


class AgentCommands(unittest.TestCase):
    def test_shell_only(self):
        from arc_lab.controller import session

        config = session.tool_args(
            dict(
                packet=dict(
                    environment=dict(inventory=["go@1", "python-deps@2", "node-deps@3"])
                )
            )
        )
        self.assertIn("shell_environment_policy.set=", config[1])
        self.assertIn("/opt/environment/go/bin", config[1])
        self.assertIn("VIRTUAL_ENV", config[1])
        self.assertIn("NODE_PATH", config[1])
        self.assertNotIn("/opt/environment", session.ENV["PATH"])
        self.assertEqual(session.tool_args(dict(packet={})), [])
        with self.assertRaises(ValueError):
            session.tool_args(
                dict(packet=dict(environment=dict(inventory=["../bad@1"])))
            )
