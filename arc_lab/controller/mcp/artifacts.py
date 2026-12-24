"""Supplementary files are untrusted bytes. Authorise via the owning campaign."""

from .. import mounted
from ..storage import digest, store
from ..workspace import require

QUOTA = 256 << 20


def media_type(data):
    # Only advertise the two interpretations supported by the reader.
    try:
        if b"\0" not in data:
            data.decode("utf-8")
            return "text/plain"
    except UnicodeDecodeError:
        pass
    return "application/octet-stream"


def upload(db, turn, attachments):
    files = mounted.decode_artifacts({"attachments": attachments})
    require(turn["role"] == "worker" and files and turn["investigation"])
    campaign, attempt = turn["campaign"], turn["attempt"]
    old = db.execute(
        "SELECT name,digest FROM arc_worker_output WHERE attempt=%s", (attempt,)
    ).fetchall()
    if old:
        require(
            {r["name"]: r["digest"] for r in old}
            == {n: digest(b) for n, b in files.items()}
        )
    else:
        # The caller holds the campaign lock, including across quota accounting.
        used = db.execute(
            "SELECT coalesce(sum(size),0) AS n FROM arc_worker_output WHERE campaign=%s",
            (campaign,),
        ).fetchone()["n"]
        if used + sum(map(len, files.values())) > QUOTA:
            return {"error": "output quota exceeded"}
        for name, data in files.items():
            db.execute(
                """INSERT INTO arc_worker_output(campaign,attempt,investigation,name,size,digest,media_type)
                VALUES (%s,%s,%s,%s,%s,%s,%s)""",
                (
                    campaign,
                    attempt,
                    turn["investigation"],
                    name,
                    len(data),
                    store(db, data),
                    media_type(data),
                ),
            )
    return {"stored": len(files)}


def publish(db, op, report):
    rows = db.execute(
        """UPDATE arc_worker_output o SET report=%s FROM arc_workspace s
        WHERE s.operation=%s AND s.attempt=o.attempt AND s.role='worker'
        AND s.state='collected' AND o.report IS NULL RETURNING o.id""",
        (report, op),
    ).fetchall()
    if rows:
        db.execute(
            "UPDATE arc_node SET metadata=metadata || jsonb_build_object('file_count',%s::int) WHERE id=%s",
            (len(rows), report),
        )


def page(db, campaign, args):
    rows = db.execute(
        """SELECT id,name,size,digest,media_type FROM arc_worker_output
        WHERE campaign=%s AND report=%s AND id<%s ORDER BY id DESC LIMIT 9""",
        (campaign, args["report_id"], args.get("before", 2**63 - 1)),
    ).fetchall()
    return dict(files=rows[:8], next_before=rows[7]["id"] if len(rows) > 8 else None)


def content(db, campaign, key):
    row = db.execute(
        """SELECT name,digest,data FROM arc_worker_output JOIN arc_artifact USING(digest)
        WHERE campaign=%s AND id=%s AND report IS NOT NULL""",
        (campaign, key),
    ).fetchone()
    require(row is not None)
    data = bytes(row["data"])
    require(digest(data) == row["digest"])
    return row["name"], data


def excerpt(text, args):
    i = args.get("offset", 0)
    require(i <= len(text))
    end = i + args.get("limit", 2048)
    return dict(text=text[i:end], next_offset=end if end < len(text) else None)


def read(db, campaign, args):
    _, data = content(db, campaign, args["id"])
    try:
        text = data.decode()
    except UnicodeDecodeError:
        return {"error": "binary file, attach to an investigation"}
    if "\0" in text:
        return {"error": "binary file, attach to an investigation"}
    return excerpt(text, args)


def attach(db, campaign, ids, files):
    total = sum(map(len, files.values()))
    for key in ids:
        name, data = content(db, campaign, key)
        total += len(data)
        require(name not in files and len(files) < 64 and total <= mounted.MAX_HANDOFF)
        files[name] = data
