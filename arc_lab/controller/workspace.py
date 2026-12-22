"""Private v1 handoffs. Read only quiescent trees on dedicated mounts."""

import hashlib
import json
import os
import re
import stat
import time
import uuid
from pathlib import Path


def require(ok):
    if not ok:
        raise ValueError("invalid workspace")


def encode(value):
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def identifier(value):
    return isinstance(value, str) and str(uuid.UUID(value)) == value


def path_allowed(name, role):
    if name == "request.json":
        return True
    roots = {"source", "artifacts"}
    if role == "grade":
        roots.add("protected")
    parts = name.split("/")
    return (
        2 <= len(parts) <= 32
        and parts[0] in roots
        and len(name.encode()) <= 1024
        and all(
            part not in {"", ".", ".."}
            and part.lower() != ".git"
            and "\\" not in part
            and part.isprintable()
            and len(part.encode()) <= 255
            for part in parts
        )
    )


def validate(m, now):
    require(
        isinstance(m, dict)
        and set(m)
        == {
            "version",
            "operation",
            "attempt",
            "workspace",
            "campaign",
            "role",
            "parent",
            "base",
            "main",
            "package",
            "image",
            "limit",
            "expires",
            "files",
        }
    )
    require(type(m["version"]) is int and m["version"] == 1)
    require(m["role"] in ("mastermind", "worker", "grade"))
    require(isinstance(m["campaign"], str) and 0 < len(m["campaign"]) <= 255)
    ids = [m[k] for k in ("operation", "attempt", "workspace")]
    if m["role"] == "mastermind":
        require(m["parent"] is None)
    else:
        ids.append(m["parent"])
    require(all(identifier(v) for v in ids) and len(set(ids)) == len(ids))
    for k in ("base", "main", "package"):
        require(isinstance(m[k], str) and re.fullmatch("[a-f0-9]{40}", m[k]))
    require(
        isinstance(m["image"], str)
        and re.fullmatch(r"[a-z0-9][a-z0-9./:_-]+@sha256:[a-f0-9]{64}", m["image"])
    )
    require(type(m["limit"]) is int and 0 < m["limit"] < 2**63)
    require(type(m["expires"]) is int and now < m["expires"] < 2**63)
    require(isinstance(m["files"], list) and 0 < len(m["files"]) <= 10000)
    seen = set()
    previous = ""
    remaining = m["limit"]
    for item in m["files"]:
        require(
            isinstance(item, dict) and set(item) == {"path", "size", "sha256", "access"}
        )
        name = item["path"]
        require(
            isinstance(name, str) and name > previous and path_allowed(name, m["role"])
        )
        require(not any(str(p) in seen for p in Path(name).parents))
        seen.add(name)
        previous = name
        require(item["access"] == "ro")
        require(type(item["size"]) is int and 0 <= item["size"] <= remaining)
        remaining -= item["size"]
        require(
            isinstance(item["sha256"], str)
            and re.fullmatch("[a-f0-9]{64}", item["sha256"])
        )
    require("request.json" in seen)


def seal(identity, files, *, at=None):
    """Controller only. Files have already passed the campaign path policy."""
    entries = [
        dict(path=name, access="ro", size=len(data), sha256=digest(data))
        for name, data in sorted(files.items())
    ]
    manifest = dict(identity, files=entries, version=1)
    validate(manifest, time.time() if at is None else at)
    return encode(manifest)


def open_manifest(raw, expected, *, at=None):
    require(digest(raw) == expected)
    manifest = json.loads(raw)
    require(encode(manifest) == raw)
    validate(manifest, time.time() if at is None else at)
    return manifest


def collect(root, approved):
    """Read a bounded allowlist from a stopped producer, using directory FDs."""
    dirs = {str(p) for name in approved for p in Path(name).parents}
    result = {}
    flags = os.O_NOFOLLOW | os.O_RDONLY | os.O_NONBLOCK

    def visit(fd, prefix):
        with os.scandir(fd) as entries:
            for entry in entries:
                name = prefix + entry.name
                directory = name in dirs
                require(directory or name in approved)
                info = entry.stat(follow_symlinks=False)
                require(
                    stat.S_ISDIR(info.st_mode)
                    if directory
                    else stat.S_ISREG(info.st_mode)
                )
                child = os.open(
                    entry.name, flags | (os.O_DIRECTORY if directory else 0), dir_fd=fd
                )
                try:
                    current = os.fstat(child)
                    require(os.path.samestat(info, current))
                    if directory:
                        visit(child, name + "/")
                    else:
                        limit = approved[name]
                        require(current.st_nlink == 1 and current.st_size <= limit)
                        with os.fdopen(child, "rb", closefd=False) as stream:
                            data = stream.read(current.st_size + 1)
                        require(len(data) == current.st_size)
                        result[name] = data
                finally:
                    os.close(child)

    root_fd = os.open(root, flags | os.O_DIRECTORY)
    try:
        visit(root_fd, "")
    finally:
        os.close(root_fd)
    require(result.keys() == approved.keys())
    return result


def verify(root, raw, expected):
    manifest = open_manifest(raw, expected)
    files = collect(root, {e["path"]: e["size"] for e in manifest["files"]})
    require(seal(manifest, files) == raw)
    return files
