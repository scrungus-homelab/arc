import ast
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from arc_lab.accepted_tip import AcceptedTip
from arc_lab.core import ROOT


class Projects(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.repo = Path(temp.name) / "repo"
        self.home = self.repo.parent / "home"
        self.package = self.repo / ".arc"
        self.package.mkdir(parents=True)
        self.git("init", "-q")
        self.write()
        self.pin = self.commit()

    def git(self, *args):
        return subprocess.check_output(["git", "-C", self.repo, *args], text=True).strip()

    def commit(self):
        self.git("add", ".")
        self.git("-c", "user.name=test", "-c", "user.email=test@localhost", "commit", "-qm", "fixture")
        return self.git("rev-parse", "HEAD")

    def write(self):
        (self.package / "project.json").write_text(json.dumps(dict(api=1, name="demo", evaluator="demo@1")))
        (self.package / "project.py").write_text("""
def evaluate(context, baseline, candidate, argv):
    return dict(verdict=argv[0], evidence=dict(pin=context.revision))

def run(context, argv):
    print(argv[0])
""")
        (self.repo / "source").write_text("sample")

    def cli(self, *args, success=True):
        result = subprocess.run([sys.executable, ROOT/"arc", "--home", self.home, *args],
                                capture_output=True, text=True, cwd=self.repo)
        self.assertEqual(result.returncode == 0, success, result.stderr)
        return result.stdout

    def register(self, pin, success=True):
        return self.cli("project", "register", "demo", self.repo, "--revision", pin, success=success)

    def test_only_approved_revision_executes(self):
        self.register(self.pin)
        (self.package/"project.py").write_text("raise Exception('candidate cannot grade itself')")
        tip = self.commit()
        self.assertEqual(self.cli("project", "run", "demo", "ok").strip(), "ok")
        argv = ("project", "evaluate", "demo", self.pin, tip)
        receipt = json.loads(self.cli(*argv, "measured"))
        self.assertEqual(receipt["revision"], self.pin)
        key = receipt.pop("receipt")
        self.assertEqual(json.loads(self.cli("evidence", key)), receipt)
        self.assertEqual(json.loads(self.cli(*argv, "failed", success=False))["verdict"], "failed")
        self.cli(*argv, "unknown", success=False)

    def test_reject_unsafe_registration(self):
        self.register(self.pin)
        self.register("HEAD", False)
        (self.package/"link").symlink_to("../source")
        self.register(self.commit(), False)
        self.assertEqual(json.loads(self.cli("project", "inspect", "demo"))["revision"], self.pin)
        self.cli("project", "inspect", "../demo", success=False)

    def test_reserved_package(self):
        store = AcceptedTip(self.home, self.repo, self.pin)
        self.addCleanup(store.db.close)
        store.admit("job", ["source"], "a"*64)
        destination = self.home/"snapshot"
        store.checkout("job", destination)
        self.assertEqual([p.name for p in destination.iterdir()], ["source"])
        with self.assertRaises(ValueError):
            store.admit("bad", [".arc/project.py"], "a"*64)

    def test_core_does_not_import_project_modules(self):
        for file in (ROOT/"arc_lab").glob("*.py"):
            for node in ast.walk(ast.parse(file.read_text())):
                if isinstance(node, ast.ImportFrom):
                    self.assertNotEqual((node.module or "").split(".")[0], "campaigns", file)
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        self.assertNotEqual(alias.name.split(".")[0], "campaigns", file)

    def test_reviewed_artifacts(self):
        from hashlib import sha256
        from arc_lab.reviewed_files import load
        expected = sha256(b"sample").hexdigest()
        self.assertEqual(load(self.repo, {"source": expected}), {"source": b"sample"})
        (self.repo/"link").symlink_to("source")
        with self.assertRaises(OSError):
            load(self.repo, {"link": expected})
        for name in ("../source", "source"):
            with self.assertRaises(ValueError):
                load(self.repo, {name: "0"*64})
