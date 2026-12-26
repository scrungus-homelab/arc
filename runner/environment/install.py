"""Fixed offline installers. Inputs are verified, operator-resolved bundles."""

import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

ROOT = Path("/opt/environment")
NODE = ROOT / "node/bin/node"
NPM = ROOT / "node/lib/node_modules/npm/bin/npm-cli.js"
if not NODE.exists():
    NODE = Path("/usr/local/bin/node")
    NPM = Path("/usr/local/lib/node_modules/npm/bin/npm-cli.js")


def install_python(source, dest):
    # Only exact wheel pins. No option lines, includes, URLs or source distributions.
    lock = source / "requirements.txt"
    lines = lock.read_text().splitlines()
    if not 1 <= len(lines) <= 1024 or not all(
        re.fullmatch(
            r"[a-zA-Z0-9._-]+==[a-zA-Z0-9._+!-]+ --hash=sha256:[a-f0-9]{64}", line
        )
        for line in lines
    ):
        raise ValueError("expected exact wheel hashes")
    subprocess.run([sys.executable, "-I", "-m", "venv", "--copies", dest], check=True)
    pip = [
        dest / "bin/python",
        "-I",
        "-m",
        "pip",
        "--isolated",
        "--disable-pip-version-check",
        "--no-cache-dir",
    ]
    subprocess.run(
        [
            *pip,
            "install",
            "--no-index",
            "--only-binary=:all:",
            "--require-hashes",
            "--find-links",
            source,
            "-r",
            lock,
        ],
        check=True,
    )
    subprocess.run([*pip, "check"], check=True)


def install_node(source, dest):
    lock = json.loads((source / "package-lock.json").read_bytes())
    packages = lock["packages"]
    if (
        lock["lockfileVersion"] != 3
        or not 2 <= len(packages) <= 4096
        or "" not in packages
    ):
        raise ValueError("invalid npm lock")
    for path, entry in packages.items():
        if not path:
            continue
        if (
            not re.fullmatch(
                r"(?:node_modules/(?:@[a-z0-9_-]+/)?[a-z0-9_-][a-z0-9._-]*/?)+", path
            )
            or entry.get("link")
            or not re.fullmatch(
                r"file:[a-zA-Z0-9_-][a-zA-Z0-9._-]*\.tgz", entry["resolved"]
            )
            or not re.fullmatch(r"sha512-[a-zA-Z0-9+/]{86}==", entry["integrity"])
        ):
            raise ValueError("expected local npm archives with integrity")
    # Keep npm configuration, hooks, caches and downloaded tarballs out of the final layer.
    dest.mkdir()
    for key in ("package.json", "package-lock.json"):
        shutil.copyfile(source / key, dest / key)
    for path in source.glob("*.tgz"):
        shutil.copyfile(path, dest / path.name)
    subprocess.run(
        [
            NODE,
            NPM,
            "ci",
            "--offline",
            "--ignore-scripts",
            "--no-audit",
            "--no-fund",
            "--include=dev",
            "--cache=/tmp/npm-cache",
        ],
        cwd=dest,
        check=True,
        env={"HOME": "/tmp", "PATH": "/usr/bin:/bin"},
    )
    for path in dest.glob("*.tgz"):
        path.unlink()
    for path in dest.rglob("*"):
        if path.is_symlink() and not path.resolve(strict=True).is_relative_to(dest):
            raise ValueError("npm link outside installation")


if __name__ == "__main__":
    name = sys.argv[1]
    {"python-deps": install_python, "node-deps": install_node}[name](
        Path("/tmp") / name, ROOT / name
    )
