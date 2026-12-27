"""Synthetic diagnostics only. Use a disposable Podman VM with the pinned image."""

import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import stress
from runner.efficiency import workloads

IMAGE = "f6d0bf591cd87118b34e10f285c491861afdc6c8799dbc84ce3a9f6ec69e69da"
SPLIT = """
class Index:
    def __init__(self, records):
        self.base = dict(reversed(records))
        self.added = {}

    def get(self, key):
        if key in self.base:
            return self.base[key]
        return self.added.get(key)

    def put(self, key, value):
        target = self.base if key in self.base else self.added
        target[key] = value

    def delete(self, key):
        self.base.pop(key, None)
        self.added.pop(key, None)
"""
SMOKE = """
from index import Index
rows = [(-1, 1), (-1, 0), (3, 2)]
x = Index(rows)
assert x.get(-1) == 1
x.put(-1, 5)
assert x.get(-1) == 5
x.delete(-1)
x.delete(-1)
assert x.get(-1) is None
x.put(-1, 7)
assert x.get(-1) == 7
assert rows == [(-1, 1), (-1, 0), (3, 2)]
"""


def check(source):
    with tempfile.TemporaryDirectory() as root:
        for name, content in workloads.files("C", source).items():
            (Path(root) / name).write_text(content)
        for args in (["test_index.py"], ["-c", SMOKE]):
            subprocess.run(
                [sys.executable, "-E", "-s", "-B", *args], cwd=root, check=True
            )
    return hashlib.sha256(source.encode()).hexdigest()


if __name__ == "__main__":
    for name, source in [("single", workloads.CONTROL), ("split", SPLIT)]:
        digest = check(source)
        for mode in ("release", "retain"):
            print(
                json.dumps(
                    dict(
                        candidate=name,
                        sha256=digest,
                        mode=mode,
                        **stress.run(IMAGE, source, mode, "heavy"),
                    )
                ),
                flush=True,
            )
