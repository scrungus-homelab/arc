"""Offline rehearsal only. Sources must be frozen, regular files on a trusted filesystem."""

import json
import re
import sqlite3
from collections import Counter
from contextlib import closing, contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from psycopg.types.json import Jsonb

from .storage import audit, digest, encode, store


def capture(root, relative):
    p = root / relative
    if (
        not p.is_file()
        or p.resolve() != p
        or not p.is_relative_to(root)
        or ".." in p.parts
    ):
        raise ValueError(f"invalid source path {relative}")
    if any(Path(str(p) + suffix).exists() for suffix in ("-wal", "-shm", "-journal")):
        raise ValueError(f"checkpoint a consistent copy before import: {relative}")
    return p.read_bytes()


@contextmanager
def open_snapshot(data):
    # WAL-mode databases require a file-backed reader even after checkpointing.
    with TemporaryDirectory() as folder:
        snapshot = Path(folder) / "copy.sqlite"
        snapshot.write_bytes(data)
        uri = snapshot.as_uri() + "?mode=ro&immutable=1"
        with closing(sqlite3.connect(uri, uri=True)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA trusted_schema=OFF")
            if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise ValueError("corrupt SQLite source")
            yield db


class Inventory:
    def __init__(self, root):
        self.root = Path(root).resolve(strict=True)
        self.files = {}
        self.records = []
        self.blobs = {}
        self.usage = []
        self.counts = Counter()
        self.blockers = []

    def file(self, p):
        path = str(p)
        self.files[path] = capture(self.root, path)
        return self.files[path]

    def blob(self, data, expected=None):
        key = digest(data)
        if expected is not None and key != expected:
            raise ValueError("source digest mismatch")
        self.blobs[key] = data
        return key

    def database(self, p, *, tables=None):
        """Preserve the original file and index selected history, including duplicate events."""
        path = str(p)
        if path in self.files:
            raise ValueError("duplicate source")
        result = {}
        with open_snapshot(self.file(p)) as db:
            names = [
                r[0]
                for r in db.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
                )
            ]
            for table in names:
                if tables is not None and table not in tables:
                    continue
                if not re.fullmatch("[a-zA-Z0-9_]+", table):
                    raise ValueError("unexpected source relation")
                rows = result[table] = []
                for i, row in enumerate(
                    db.execute(f'SELECT * FROM "{table}" ORDER BY rowid')
                ):
                    item = dict(row)
                    kind = table
                    if table == "loop_events":
                        kind = item["kind"]
                        raw = item["payload"]
                        self.blob(raw, item["sha"])
                        item["payload"] = json.loads(raw)
                    elif table == "blobs":
                        self.blob(item.pop("data"), item["hash"])
                    for k, v in item.items():
                        if isinstance(v, bytes):
                            item[k] = {"artifact": self.blob(v)}
                    rows.append(item)
                    self.records.append((path, table, i, kind, item))
                    self.counts[kind] += 1
        return result

    def verify(self, db, name, report):
        # Compare stored values with the source, not just the INSERT count.
        sources = db.execute(
            "SELECT path,digest FROM arc_source WHERE campaign=%s", (name,)
        ).fetchall()
        if {r["path"]: r["digest"] for r in sources} != report["files"]:
            raise ValueError("archive mismatch")
        hashes = set(report["files"].values()) | set(self.blobs)
        for r in db.execute(
            "SELECT digest,data FROM arc_artifact WHERE digest=ANY(%s)", (list(hashes),)
        ):
            hashes.remove(digest(r["data"]))
        if hashes:
            raise ValueError("missing artifacts")
        history = db.execute(
            """SELECT path,relation,ordinal,kind,record FROM arc_history
                              WHERE campaign=%s ORDER BY path COLLATE "C",relation COLLATE "C",ordinal""",
            (name,),
        ).fetchall()
        if [tuple(r.values()) for r in history] != sorted(self.records):
            raise ValueError("history mismatch")
        usage = db.execute(
            "SELECT operation,role,tokens,receipt FROM arc_usage WHERE campaign=%s",
            (name,),
        ).fetchall()
        if sorted(tuple(r.values()) for r in usage) != sorted(self.usage):
            raise ValueError("usage mismatch")

    def save(self, db, name, repository, pin, *, identity, budget, ceiling, details):
        if not re.fullmatch("[a-z][a-z0-9-]{0,62}", name):
            raise ValueError("invalid campaign name")
        totals = dict(
            spent=sum(u[2] or 0 for u in self.usage),
            unknowns=sum(u[2] is None for u in self.usage),
        )
        report = dict(
            files={k: digest(v) for k, v in self.files.items()},
            counts=dict(self.counts),
            artifacts=len(self.blobs),
            details=details,
            blockers=self.blockers,
            budget=budget,
            ceiling=ceiling,
            **totals,
        )
        fingerprint = digest(encode(report))
        with db.transaction():
            db.execute("SELECT pg_advisory_xact_lock(12401654)")
            old = db.execute(
                "SELECT * FROM arc_campaign WHERE name=%s FOR UPDATE", (name,)
            ).fetchone()
            if old:
                if (
                    old["source_digest"],
                    old["repository"],
                    old["package"],
                    old["original_id"],
                    old["report"],
                ) != (fingerprint, repository, pin, identity, report):
                    raise ValueError("campaign binding or snapshot changed")
            else:
                db.execute(
                    """INSERT INTO arc_campaign(name,repository,original_id,package,mode,config,
                           blockers,budget,ceiling,spent,unknowns,source_digest,report)
                           VALUES (%s,%s,%s,%s,'subscription','{}',%s,%s,%s,%s,%s,%s,%s)""",
                    (
                        name,
                        repository,
                        identity,
                        pin,
                        Jsonb(self.blockers),
                        budget,
                        ceiling,
                        totals["spent"],
                        totals["unknowns"],
                        fingerprint,
                        Jsonb(report),
                    ),
                )
                for path, data in self.files.items():
                    db.execute(
                        "INSERT INTO arc_source VALUES (%s,%s,%s)",
                        (name, path, store(db, data)),
                    )
                for key, data in self.blobs.items():
                    store(db, data, key)
                with db.cursor() as cur:
                    cur.executemany(
                        "INSERT INTO arc_history VALUES (%s,%s,%s,%s,%s,%s)",
                        [
                            (name, p, t, i, k, Jsonb(row))
                            for p, t, i, k, row in self.records
                        ],
                    )
                    cur.executemany(
                        "INSERT INTO arc_usage VALUES (%s,%s,%s,%s,%s)",
                        [
                            (name, op, role, cost, Jsonb(row))
                            for op, role, cost, row in self.usage
                        ],
                    )
                audit(
                    db,
                    "import-" + fingerprint,
                    name,
                    "import",
                    "offline",
                    "frozen snapshot",
                    {"digest": fingerprint},
                )
            self.verify(db, name, report)
            if any(capture(self.root, k) != v for k, v in self.files.items()):
                raise ValueError("source changed during import")
        return dict(
            campaign=name,
            digest=fingerprint,
            action="verified" if old else "imported",
            sources=len(self.files),
            **{k: v for k, v in report.items() if k != "files"},
        )
