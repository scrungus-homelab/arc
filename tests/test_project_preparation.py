import base64
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from arc_lab.controller import workspace as ws


class Files(unittest.TestCase):
    def test_read_context(self):
        from arc_lab.controller.mcp.peer import project_files
        from arc_lab.controller.repository_tools import View

        view = View(
            "a" * 40, {"src/client.py": "print('ready')", "notes.txt": "sensitive"}, []
        )

        def read(options):
            return view.query("repository.read", options)

        self.assertEqual(
            project_files(["src/client.py"], read, {}),
            {"src/client.py": "print('ready')"},
        )
        for path in ("../file", ".git/config", "secret.txt", "notes.txt", "missing.py"):
            with self.assertRaises(ValueError):
                project_files([path], read, {"TOKEN": "sensitive"})

    def test_pin(self):
        from arc_lab.controller import preparation, repository
        from types import SimpleNamespace

        with tempfile.TemporaryDirectory() as path:

            def git(*args):
                return (
                    subprocess.check_output(["git", "-C", path, *args]).decode().strip()
                )

            git("init", "-q")
            script = Path(path, ".arc/prepare.sh")
            script.parent.mkdir()
            script.write_text("printf original")
            git("add", ".")
            git(
                "-c",
                "user.name=test",
                "-c",
                "user.email=test@example.invalid",
                "commit",
                "-qm",
                "one",
            )
            job = SimpleNamespace(
                package=git("rev-parse", "HEAD"), script=ws.digest(script.read_bytes())
            )
            script.write_text("printf changed")
            git(
                "-c",
                "user.name=test",
                "-c",
                "user.email=test@example.invalid",
                "commit",
                "-qam",
                "two",
            )
            with tempfile.TemporaryDirectory() as checkout:
                repo = repository.Repository(checkout, path, dict(os.environ))
                self.assertEqual(preparation.source(repo, job), "printf original")
                job.package = git("rev-parse", "HEAD")
                with self.assertRaises(ValueError):
                    preparation.source(repo, job)


@unittest.skipUnless(
    os.getenv("ARC_TEST_POSTGRES") == "1", "requires disposable database"
)
class Integration(unittest.TestCase):
    def setUp(self):
        from test_mounted import Mounted

        self.test = t = Mounted("test_resume_seed_batches")
        self.addCleanup(t.doCleanups)
        t.setUp()
        t.change("pause", revision=4)
        t.p["criteria"] = {"prepare_sha256": ws.digest(b"printf ready")}
        self.enterContext(patch.dict(os.environ, TEST_GRANTS=json.dumps({"demo": t.p})))
        t.change("approve", revision=5)
        self.enterContext(
            patch("arc_lab.controller.preparation.source", return_value="printf ready")
        )

    def run_operation(self, exchange):
        t = self.test
        with patch(
            "arc_lab.controller.peer_relay.exchange", side_effect=exchange
        ) as peer:
            for _ in range(38):
                t.leader.tick()
                if t.work() and t.work()["state"] in ("finished", "failed", "unknown"):
                    break
            peer.assert_called_once()
        return [r for r in t.runtime.requests.values() if r["role"] == "grade"]

    def test_handoff(self):
        from arc_lab.controller import handoff

        data = b"verified\x00bytes"

        def exchange(packet, alive):
            self.assertTrue(alive())
            self.assertEqual(packet["files"], {"prepare.sh": "printf ready"})
            return {"prepared": base64.b64encode(data).decode()}

        (grade,) = self.run_operation(exchange)
        t = self.test
        _, _, files, _ = handoff.recover(
            t.db, t.work()["operation"], "grade", archive=True
        )
        self.assertEqual(files["protected/input"], data)
        self.assertEqual(grade["prepared_input"]["digest"], ws.digest(data))

    def test_no_secret_in_grade(self):
        with patch(
            "arc_lab.controller.agent_env.resolve",
            return_value=dict(TOKEN="test-credential"),
        ):
            self.assertEqual(
                self.run_operation(
                    lambda *_: {
                        "prepared": base64.b64encode(b"test-credential").decode()
                    }
                ),
                [],
            )
