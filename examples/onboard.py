"""Exercise local registration and both grading outcomes in disposable state."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

PROJECT = """
from arc_lab.project import git


def run(context, argv):
    print(context.revision)


def evaluate(context, baseline, candidate, argv):
    value = git(context.repo, "show", candidate + ":answer")
    correct = value == b"42"
    return dict(verdict="passed" if correct else "failed",
                evidence={"exact_answer": correct})
"""


def main():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        repo = root / "demo"
        package = repo / ".arc"
        package.mkdir(parents=True)
        env = dict(os.environ, ARC_HOME=str(root / "state"))

        def git(*args):
            return subprocess.check_output(
                ["git", "-C", repo, *args], text=True
            ).strip()

        def commit(value):
            (repo / "answer").write_text(value)
            git("add", ".")
            git(
                "-c",
                "commit.gpgSign=false",
                "-c",
                "user.name=Example",
                "-c",
                "user.email=test@example.invalid",
                "commit",
                "-qm",
                "Synthetic input",
            )
            return git("rev-parse", "HEAD")

        def cli(*args, expect=0):
            result = subprocess.run(
                [sys.executable, ROOT / "arc", *args],
                cwd=ROOT,
                env=env,
                text=True,
                stdout=subprocess.PIPE,
            )
            if result.returncode != expect:
                raise RuntimeError("Unexpected command status")
            return result.stdout

        git("init", "-q", "-b", "main")
        (package / "project.json").write_text(
            json.dumps(dict(api=1, name="demo", evaluator="answer@1"))
        )
        (package / "project.py").write_text(PROJECT)
        pin = commit("0")
        cli("project", "register", "demo", repo, "--revision", pin)
        if json.loads(cli("project", "inspect", "demo"))["revision"] != pin:
            raise RuntimeError("Registration mismatch")
        for value, expected in (("42", "passed"), ("41", "failed")):
            tip = commit(value)
            raw = cli(
                "project",
                "evaluate",
                "demo",
                pin,
                tip,
                expect=int(expected == "failed"),
            )
            result = json.loads(raw)
            key = result.pop("receipt")
            if (
                result["verdict"] != expected
                or json.loads(cli("evidence", key)) != result
            ):
                raise RuntimeError("Unexpected evidence")
            print(expected, key)


if __name__ == "__main__":
    main()
