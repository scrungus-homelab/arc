"""Runs only in the isolated builder. Accept regular files under one tool prefix."""

import re
import shutil
import stat
import sys
import tarfile
from pathlib import Path


def unpack(stream, target, name, limit=1 << 30):
    if not re.fullmatch(r"[a-z][a-z0-9_-]{0,47}", name):
        raise ValueError("invalid tool name")
    with tarfile.open(fileobj=stream, mode="r|gz") as archive:
        for i, item in enumerate(archive):
            parts = item.name.split("/")
            if (
                i >= 50000 or len(item.name) > 512 or len(parts) > 48
                or parts[0] != name
                or any(x in ("", ".", "..") or x.startswith(".wh.") for x in parts)
                or not item.name.isprintable() or "\\" in item.name
                or item.type not in (tarfile.REGTYPE, tarfile.AREGTYPE, tarfile.DIRTYPE)
                or item.sparse is not None or item.size < 0 or item.size > limit
                or item.mode & (stat.S_ISUID | stat.S_ISGID)
            ):
                raise ValueError("unsafe or oversized archive entry")
            out = target.joinpath(*parts)
            if item.isdir():
                if item.size:
                    raise ValueError("nonempty archive directory")
                out.mkdir(parents=True, exist_ok=True)
                continue
            if len(parts) < 2:
                raise ValueError("tool prefix must be a directory")
            limit -= item.size
            out.parent.mkdir(parents=True, exist_ok=True)
            with out.open("xb") as dst, archive.extractfile(item) as src:
                shutil.copyfileobj(src, dst)
            out.chmod(0o555 if item.mode & 0o111 else 0o444)
    if (
        name not in ("python-deps", "node-deps", "cargo-deps")
        and not (target / name / "bin").is_dir()
    ):
        raise ValueError("missing tool bin directory")


if __name__ == "__main__":
    with Path("/input").open("rb") as source:
        name = sys.argv[1]
        target = "/tmp" if name in ("python-deps", "node-deps") else "/opt/environment"
        unpack(source, Path(target), name)
