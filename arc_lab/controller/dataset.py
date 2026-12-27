"""Immutable, bounded inputs for offline comparisons, independent of the source driver."""

import json
import os
import re
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory


def identity(*parts):
    return sha256(json.dumps(parts, separators=(",", ":")).encode()).hexdigest()


@dataclass(frozen=True)
class Snapshot:
    scope: str
    digest: str
    length: int

    def __post_init__(self):
        if not all(re.fullmatch("[0-9a-f]{64}", v) for v in (self.scope, self.digest)):
            raise ValueError("Invalid dataset identity")
        if type(self.length) is not int or self.length <= 0:
            raise ValueError("Invalid dataset length")


class Dataset:
    """Controller-owned store. Only verified individual files may enter a job."""

    def __init__(self, root, workspace, campaign, source, *, limit):
        if type(limit) is not int or limit <= 0:
            raise ValueError("A positive snapshot byte limit is required")
        if not all(isinstance(s, str) and s for s in (workspace, campaign, source)):
            raise ValueError("Missing dataset scope")
        self.scope = identity(workspace, campaign, source)
        self.root = Path(root) / self.scope
        self.limit = limit

    def capture(self, chunks):
        """Publish only on clean end of stream. Concurrent identical exports converge."""
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        with TemporaryDirectory(dir=self.root) as tmp:
            path = Path(tmp) / "partial"
            digest = sha256()
            size = 0
            with path.open("xb") as out:
                for chunk in chunks:
                    if not isinstance(chunk, bytes):
                        raise TypeError("Expected binary snapshot chunks")
                    size += len(chunk)
                    if size > self.limit:
                        raise ValueError("Dataset exceeds the export limit")
                    digest.update(chunk)
                    out.write(chunk)
                out.flush()
                os.fchmod(out.fileno(), 0o400)
                os.fsync(out.fileno())
            snapshot = Snapshot(self.scope, digest.hexdigest(), size)
            try:
                os.link(path, self.root / snapshot.digest)
            except FileExistsError:
                self.verified(snapshot)
            directory = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
            return snapshot

    def verified(self, snapshot):
        if snapshot.scope != self.scope or snapshot.length > self.limit:
            raise ValueError("Dataset outside this grant")
        path = self.root / snapshot.digest
        digest = sha256()
        with open(
            path, "rb", opener=lambda p, flags: os.open(p, flags | os.O_NOFOLLOW)
        ) as data:
            if os.fstat(data.fileno()).st_size != snapshot.length:
                raise ValueError("Dataset length changed")
            for chunk in iter(lambda: data.read(1024 * 1024), b""):
                digest.update(chunk)
        if digest.hexdigest() != snapshot.digest:
            raise ValueError("Dataset checksum mismatch")
        return path
