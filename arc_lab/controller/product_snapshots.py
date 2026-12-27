"""Operator-approved, content-addressed NDJSON on a read-only workspace mount."""

import hashlib
import os
import re
import stat
from contextlib import contextmanager
from pathlib import Path

from . import products as p
from .products import require
from .storage import digest, encode

ROOT = Path("/var/run/arc-snapshots")
MAX_FILE = 1 << 30
BLOCK = 512 << 10
BLOCK_ROWS = 4096


def migrate(db):
    db.execute("""
        ALTER TABLE arc_product_version ALTER COLUMN output_id DROP NOT NULL;
        CREATE TABLE IF NOT EXISTS arc_product_block (
            receipt text REFERENCES arc_product_version(receipt) NOT NULL,
            first_row integer NOT NULL, position bigint NOT NULL,
            size integer NOT NULL, checksum text NOT NULL,
            PRIMARY KEY(receipt,first_row)
        )
    """)


@contextmanager
def opened(campaign, sha):
    require(type(sha) is str and re.fullmatch("[a-f0-9]{64}", sha), "invalid checksum")
    # One flat namespace. Neither the campaign nor a manifest can supply a path.
    path = ROOT / (digest(campaign.encode()) + "-" + sha + ".ndjson")
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as f:
            info = os.fstat(fd)
            require(
                stat.S_ISREG(info.st_mode) and info.st_size <= MAX_FILE,
                "invalid snapshot",
            )
            stamp = (info.st_size, str(info.st_mtime_ns))
            yield f, stamp
            after = path.stat(follow_symlinks=False)
            require(
                os.path.samestat(info, after)
                and stamp == (after.st_size, str(after.st_mtime_ns)),
                "snapshot changed",
            )
    except OSError:
        raise ValueError("snapshot unavailable") from None


def project(line, columns):
    row = p.parse(line)
    require(
        type(row) is dict
        and all(c["name"] in row and p.valid(row[c["name"]], c) for c in columns),
        "snapshot row does not match schema",
    )
    result = {c["name"]: row[c["name"]] for c in columns}
    require(len(encode(result)) <= p.MAX_ROW, "row too large")
    return result


def publish(db, campaign, spec, confirm=None):
    require(
        spec.keys()
        == {"name", "snapshot", "columns", "schema_version", "expected_latest"}
    )
    name = p.identifier(spec["name"])
    expected = p.integer(spec["expected_latest"], 0)
    contract = p.schema(spec)
    sha = spec["snapshot"]
    content = hashlib.sha256()
    blocks = []
    count = position = 0
    with opened(campaign, sha) as (file, (size, modified)):
        while position < size:
            first = count
            block = bytearray()
            while len(block) < BLOCK and count - first < BLOCK_ROWS:
                line = file.readline(p.MAX_ROW + 1)
                if not line:
                    break
                require(len(line) <= p.MAX_ROW, "snapshot line too large")
                project(line, contract["columns"])
                block.extend(line)
                count += 1
            require(
                block and len(blocks) < 16384, "snapshot changed or too many blocks"
            )
            content.update(block)
            blocks.append((first, position, len(block), digest(block)))
            position += len(block)
        require(
            position == size and content.hexdigest() == sha,
            "snapshot checksum mismatch",
        )
    meta = dict(
        **contract,
        row_count=count,
        digest=sha,
        publisher="operator",
        snapshot={"bytes": size, "modified_ns": modified},
    )
    packet = dict(
        stack=os.environ.get("ARC_GIT_STACK", "owner"),
        campaign=campaign,
        name=name,
        version=expected + 1,
        **meta,
    )
    receipt = digest(encode(packet))
    if confirm is None:
        return dict(**packet, review=receipt)
    require(confirm == receipt, "review changed")
    with db.transaction():
        result = p.commit(db, campaign, name, expected, contract, meta, packet, receipt)
        with db.cursor() as cur:
            cur.executemany(
                "INSERT INTO arc_product_block VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                [(receipt, *block) for block in blocks],
            )
    return result


def window(db, campaign, meta, start):
    """Read and verify at most one indexed block, even for a selective filter."""
    with opened(campaign, meta["digest"]) as (file, stamp):
        info = meta["snapshot"]
        require(stamp == (info["bytes"], info["modified_ns"]), "snapshot changed")
        if not meta["row_count"]:
            return []
        block = db.execute(
            """SELECT * FROM arc_product_block
            WHERE receipt=%s AND first_row<=%s ORDER BY first_row DESC LIMIT 1""",
            (meta["receipt"], start),
        ).fetchone()
        require(block, "snapshot index unavailable")
        file.seek(block["position"])
        raw = file.read(block["size"])
        require(digest(raw) == block["checksum"], "snapshot checksum mismatch")
        lines = raw.removesuffix(b"\n").split(b"\n")
        offset = start - block["first_row"]
        require(offset < len(lines), "snapshot index unavailable")
        return (project(line, meta["columns"]) for line in lines[offset:])
