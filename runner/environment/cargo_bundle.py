"""Prepare a deterministic, offline crates.io vendor bundle from an exact lock."""

import hashlib
import json
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path


def bundle(lock, vendor, output):
    packages = {}
    for item in tomllib.loads(lock.read_text())["package"]:
        if "source" not in item:
            continue
        if item["source"] != "registry+https://github.com/rust-lang/crates.io-index":
            raise ValueError("only locked registry packages are supported")
        packages[item["name"] + "-" + item["version"]] = item["checksum"]
    if not packages or set(packages) != {p.name for p in vendor.iterdir()}:
        raise ValueError("vendor inventory differs from lock")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "cargo-deps"
        root.mkdir()
        (root / "config.toml").write_text(
            '[source.crates-io]\nreplace-with="offline"\n[source.offline]\n'
            'directory="/opt/environment/cargo-deps/vendor"\n'
        )
        for name, checksum in packages.items():
            src = vendor / name
            data = json.loads((src / ".cargo-checksum.json").read_bytes())
            if checksum != data["package"] or src.is_symlink():
                raise ValueError("unexpected vendor source")
            for path in src.rglob("*"):
                if path.is_symlink():
                    raise ValueError("vendor links are not allowed")
                if path.is_dir():
                    continue
                rel = str(path.relative_to(src))
                raw = path.read_bytes()
                if rel != ".cargo-checksum.json" and hashlib.sha256(
                    raw
                ).hexdigest() != data["files"].get(rel):
                    raise ValueError("vendor file digest mismatch")
                dest = root / "vendor" / name / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(raw)
        subprocess.run(
            [
                "tar",
                "--format=gnu",
                "--sort=name",
                "--owner=0",
                "--group=0",
                "--mode=0755",
                "--mtime=@0",
                "-C",
                tmp,
                "-czf",
                str(output),
                "cargo-deps",
            ],
            check=True,
        )


if __name__ == "__main__":
    bundle(*(Path(path) for path in sys.argv[1:]))
