"""Materialise approved public package pins as immutable offline archives."""

from hashlib import sha256
import http.client
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time

from .builder import Archive


def download(kind, path, remaining):
    if (
        ".." in path
        or not path.startswith("/")
        or path.startswith("//")
        or not re.fullmatch(r"/[A-Za-z0-9_@%+./~-]{1,512}", path)
    ):
        raise ValueError("unexpected registry path")
    if kind == "npm":
        host = "registry.npmjs.org"
        headers = {"Accept": "application/vnd.npm.install-v1+json"}
    elif path.startswith("/simple/"):
        host = "pypi.org"
        headers = {"Accept": "application/vnd.pypi.simple.v1+json"}
    elif path.startswith("/packages/") and path.endswith(".whl"):
        host = "files.pythonhosted.org"
        headers = {}
    else:
        raise ValueError("invalid package route")
    conn = http.client.HTTPSConnection(host, timeout=18)
    try:
        conn.request("GET", path, headers=headers)
        response = conn.getresponse()
        if response.status == 404:
            return b""
        if response.status != 200:
            raise OSError("registry unavailable")
        blob = response.read(remaining + 1)
        if len(blob) > remaining:
            raise ValueError("dependency download exceeds limit")
        return blob
    finally:
        conn.close()


def locked(base, kind, packages):
    # Untrusted metadata is interpreted by the stock package manager with
    # no network, credentials, mounts, install hooks or shared state.
    proc = subprocess.Popen(
        [
            "podman",
            "run",
            "--pull=never",
            "--rm",
            "-i",
            "--network=none",
            "--read-only",
            "--user=65532:65532",
            "--cap-drop=all",
            "--security-opt=no-new-privileges",
            "--memory=1g",
            "--cpus=1",
            "--timeout=200",
            "--pids-limit=100",
            "--tmpfs=/tmp:rw,nodev,nosuid,size=650m,mode=1777",
            "--entrypoint=python3",
            base,
            "-I",
            "-c",
            Path(__file__).with_name("resolve.py").read_text(),
            kind,
            json.dumps(packages, sort_keys=True),
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    )
    remaining = 400 << 20
    deadline = time.monotonic() + 180
    try:
        for _ in range(600):
            line = proc.stdout.readline(1024).decode().strip()
            if not line or time.monotonic() > deadline:
                break
            if line.startswith("RESULT "):
                length = int(line.split()[1])
                if not 0 < length <= 256 << 20:
                    break
                data = proc.stdout.read(length)
                if len(data) == length and proc.wait(timeout=20) == 0:
                    return data
                break
            data = download(kind, line, remaining)
            remaining -= len(data)
            proc.stdin.write(str(len(data)).encode() + b"\n" + data)
            proc.stdin.flush()
        raise ValueError("package resolution failed")
    finally:
        proc.stdin.close()
        proc.stdout.close()
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=10)


def materialize(root, base, tools):
    inputs = []
    for kind, name in (("pip", "python-deps"), ("npm", "node-deps")):
        packages = {
            t.name[len(kind) + 1 :]: t.version
            for t in tools
            if t.name.startswith(kind + "-")
        }
        if not packages:
            continue
        # Only the native toolkit ABI, package set and resolver contract affect
        # this lock. The launcher may be replaced without resolving new versions.
        key = sha256(
            json.dumps(
                [1, "linux-amd64-py311-node22", kind, packages], sort_keys=True
            ).encode()
        ).hexdigest()
        index = root / "locks" / key
        index.parent.mkdir(exist_ok=True, parents=True)
        if not index.exists():
            data = locked(base, kind, packages)
            digest = sha256(data).hexdigest()
            with tempfile.NamedTemporaryFile(dir=root, delete=False) as f:
                f.write(data)
            os.replace(f.name, root / "inputs" / digest)
            with tempfile.NamedTemporaryFile(dir=root, delete=False, mode="w") as f:
                json.dump(
                    dict(name=name, version=key, size=len(data), sha256=digest), f
                )
            os.replace(f.name, index)
        item = Archive(**json.loads(index.read_text()))
        inputs.append((item, root / "inputs" / item.sha256))
    return inputs + [
        (t, root / "inputs" / t.sha256)
        for t in tools
        if not t.name.startswith(("pip-", "npm-"))
    ]
