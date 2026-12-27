import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock


class PersonalDashboard(unittest.TestCase):
    def test_bound_to_release_and_stack(self):
        from arc_lab.controller import server

        stack = "u" + "1" * 19
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.dict(
                os.environ, ARC_ROUTED="1", ARC_RELEASE="a" * 40, ARC_GIT_STACK=stack
            ),
        ):
            root = Path(tmp).resolve()
            with patch.object(server, "PERSONAL_UI", root):
                self.assertIsNone(server.personal_dashboard())
                generation = root / "..v1"
                generation.mkdir()
                (root / "..data").symlink_to(generation)
                for k, v in dict(stack=stack, base="a" * 40, revision="b" * 40).items():
                    (generation / k).write_text(v)
                (generation / "index.html").write_text("test")
                self.assertEqual(server.personal_dashboard(), generation)
                for k, v in [
                    ("ARC_GIT_STACK", "owner"),
                    ("ARC_GIT_STACK", "u" + "2" * 19),
                    ("ARC_RELEASE", "c" * 40),
                    ("ARC_ROUTED", "0"),
                ]:
                    with patch.dict(os.environ, {k: v}):
                        self.assertIsNone(server.personal_dashboard())

                (generation / "main-abcdefgh.js").write_text("custom")
                packaged = root / "default"
                packaged.mkdir()
                (packaged / "index.html").write_text("shared")
                host = stack + ".example.test"
                handler = Mock(headers={"Host": host})
                with (
                    patch.object(server, "PACKAGED", packaged),
                    patch.dict(os.environ, ARC_ORIGIN="https://" + host),
                ):

                    def get(path):
                        server.Handler.dashboard(handler, path)
                        return handler.send.call_args.args[:2]

                    self.assertEqual(get("/"), (200, b"test"))
                    self.assertEqual(get("/assets/main-abcdefgh.js"), (200, b"custom"))
                    self.assertEqual(get("/assets/stack")[0], 404)
                    handler.headers["Host"] = "example.test"
                    self.assertEqual(get("/"), (200, b"shared"))
                    handler.headers["Host"] = host
                    (generation / "base").write_text("c" * 40)
                    self.assertEqual(get("/"), (200, b"shared"))
