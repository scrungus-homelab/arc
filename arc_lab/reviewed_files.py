"""Verify small operator-supplied evaluator inputs against a project's reviewed pins."""
import hashlib
import os
from pathlib import Path
import stat


def load(directory, pins):
    """Read only regular files directly inside the supplied directory."""
    result = {}
    for name, pin in pins.items():
        if not name or name in (".", "..") or Path(name).name != name:
            raise ValueError("invalid artifact name")
        fd = os.open(Path(directory) / name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise ValueError("regular artifact required")
            with os.fdopen(fd, "rb", closefd=False) as stream:
                data = stream.read(65537)
        finally:
            os.close(fd)
        if len(data) > 65536 or hashlib.sha256(data).hexdigest() != pin:
            raise ValueError("artifact mismatch: " + name)
        result[name] = data
    return result
