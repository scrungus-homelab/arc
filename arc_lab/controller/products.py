"""Campaign-scoped views over explicitly released worker tables."""

import argparse
import json
import math
import operator
import os
import re
from pathlib import Path

from psycopg.types.json import Jsonb

from .storage import connect, digest, encode

MAX_BYTES = 1 << 20
MAX_ROW = 8192
MAX_PAGE = 24000
IDENT = re.compile(r"[a-zA-Z][a-zA-Z0-9_]{0,47}")


def migrate(db):
    db.execute("""
        CREATE TABLE IF NOT EXISTS arc_product_version (
            campaign text REFERENCES arc_campaign NOT NULL,
            name text NOT NULL,
            version integer NOT NULL CHECK(version > 0),
            output_id bigint NOT NULL REFERENCES arc_worker_output,
            receipt text UNIQUE NOT NULL,
            metadata jsonb NOT NULL,
            published timestamptz NOT NULL DEFAULT clock_timestamp(),
            revoked timestamptz,
            PRIMARY KEY(campaign,name,version)
        )
    """)


def require(condition, message="invalid data product"):
    if not condition:
        raise ValueError(message)


def unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "duplicate JSON field")
    return result


def parse(raw):
    require(len(raw) <= MAX_BYTES, "table exceeds one MiB")
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=unique)
    except (RecursionError, UnicodeError, json.JSONDecodeError):
        raise ValueError("invalid JSON table") from None


def identifier(value):
    require(type(value) is str and IDENT.fullmatch(value), "invalid name")
    return value


def integer(n, minimum=1):
    require(type(n) is int and minimum <= n <= 2**53 - 1, "invalid integer")
    return n


def schema(spec):
    columns = spec["columns"]
    require(type(columns) is list and 1 <= len(columns) <= 32)
    fields = {}
    for col in columns:
        require(
            type(col) is dict
            and {"name", "type"} <= col.keys() <= {"name", "type", "nullable", "unit"}
        )
        name = identifier(col["name"])
        require(
            name not in fields
            and col["type"] in ("integer", "number", "string", "boolean")
        )
        require(type(col.get("nullable", False)) is bool)
        require(type(col.get("unit", "")) is str and len(col.get("unit", "")) <= 40)
        fields[name] = col
    key = spec.get("key", [])
    require(type(key) is list and len(key) <= len(fields))
    for k in key:
        require(identifier(k) in fields and not fields[k].get("nullable"))
    require(len(set(key)) == len(key))
    return {
        "columns": columns,
        "key": key,
        "schema_version": integer(spec["schema_version"]),
    }


def valid(value, col):
    if value is None:
        return col.get("nullable", False)
    if type(value) is int:
        return col["type"] in ("integer", "number") and abs(value) < 2**53
    if type(value) is float:
        return col["type"] == "number" and math.isfinite(value)
    return (type(value) is str and col["type"] == "string") or (
        type(value) is bool and col["type"] == "boolean"
    )


def table(raw, contract):
    rows = parse(raw)
    require(type(rows) is list and len(rows) <= 10000, "expected up to 10000 rows")
    columns = contract["columns"]
    keys = set()
    for row in rows:
        require(
            type(row) is dict
            and len(row) == len(columns)
            and all(c["name"] in row and valid(row[c["name"]], c) for c in columns),
            "row does not match schema",
        )
        require(len(encode(row)) <= MAX_ROW, "row too large")
        if contract["key"]:
            key = tuple(row[k] for k in contract["key"])
            require(key not in keys, "duplicate row key")
            keys.add(key)
    return rows


def source(db, campaign, output):
    item = db.execute(
        """
        SELECT o.id AS output_id,o.report,o.investigation,o.digest,n.author AS producer,
               w.spec#>>'{snapshot,base}' AS project_revision,a.data
        FROM arc_worker_output o
        JOIN arc_node n ON (n.campaign,n.id)=(o.campaign,o.report)
        JOIN arc_workspace s ON s.attempt=o.attempt AND s.operation=n.operation
        JOIN arc_work w ON w.operation=n.operation AND w.campaign=o.campaign
        JOIN arc_artifact a ON a.digest=o.digest
        WHERE o.campaign=%s AND o.id=%s AND n.kind='report' AND n.status='finished'
          AND s.role='worker' AND s.state IN ('collected','cleaning','removed')
          AND w.state='finished' AND w.cancel_reason IS NULL
          AND o.size<=%s AND octet_length(a.data)<=%s
        """,
        (campaign, integer(output), MAX_BYTES, MAX_BYTES),
    ).fetchone()
    require(item, "eligible worker output unavailable")
    raw = bytes(item.pop("data"))
    require(digest(raw) == item["digest"], "evidence digest mismatch")
    return item, raw


def publish(db, campaign, spec, confirm=None, *, operation=None):
    """The trusted operator reviews all rows. No approval route on the dashboard."""
    require(
        type(spec) is dict
        and spec.keys() - {"key"}
        == {"name", "output_id", "expected_latest", "columns", "schema_version"}
    )
    name = identifier(spec["name"])
    expected = integer(spec["expected_latest"], 0)
    contract = schema(spec)
    item, raw = source(db, campaign, spec["output_id"])
    rows = table(raw, contract)
    meta = dict(**item, **contract, row_count=len(rows), publisher="operator")
    packet = dict(
        stack=os.environ.get("ARC_GIT_STACK", "owner"),
        campaign=campaign,
        name=name,
        version=expected + 1,
        **meta,
    )
    receipt = digest(encode(packet))
    if confirm is None:
        return dict(**packet, rows=rows, review=receipt)
    require(confirm == receipt, "review changed")
    if operation is not None:
        meta.update(publisher="mastermind", publication_operation=str(operation))
        packet.update(meta)
    return commit(db, campaign, name, expected, contract, meta, packet, receipt)


def commit(db, campaign, name, expected, contract, meta, packet, receipt):
    with db.transaction():
        # Serialize only the short commit for this product, never artifact parsing.
        lock(db, campaign, name)
        old = db.execute(
            """SELECT version,receipt,metadata,revoked FROM arc_product_version
            WHERE campaign=%s AND name=%s ORDER BY version DESC LIMIT 1""",
            (campaign, name),
        ).fetchone()
        require(not old or old["revoked"] is None, "product revoked")
        if db.execute(
            "SELECT 1 FROM arc_product_version WHERE receipt=%s", (receipt,)
        ).fetchone():
            return dict(**packet, receipt=receipt)
        require(expected == (old["version"] if old else 0), "latest version changed")
        if old:
            previous = old["metadata"]
            require(
                (previous.keys() & {"input", "snapshot"})
                == (meta.keys() & {"input", "snapshot"}),
                "cannot change product source kind",
            )
            require(
                contract["schema_version"] > previous["schema_version"]
                or all(previous[k] == v for k, v in contract.items()),
                "incompatible schema",
            )
        db.execute(
            "DELETE FROM arc_product_grant WHERE campaign=%s AND name=%s",
            (campaign, name),
        )
        db.execute(
            """INSERT INTO arc_product_version(campaign,name,version,output_id,receipt,metadata)
                      VALUES(%s,%s,%s,%s,%s,%s)""",
            (campaign, name, expected + 1, meta.get("output_id"), receipt, Jsonb(meta)),
        )
    return dict(**packet, receipt=receipt)


def lock(db, campaign, name):
    db.execute(
        "SELECT pg_advisory_xact_lock(hashtextextended(%s, 22))",
        (json.dumps([campaign, name]),),
    )


def revoke(db, campaign, name, receipt):
    with db.transaction():
        lock(db, campaign, identifier(name))
        latest = db.execute(
            """SELECT receipt FROM arc_product_version WHERE campaign=%s AND name=%s
            ORDER BY version DESC LIMIT 1""",
            (campaign, name),
        ).fetchone()
        require(latest and latest["receipt"] == receipt, "latest receipt required")
        db.execute(
            "DELETE FROM arc_product_grant WHERE campaign=%s AND name=%s",
            (campaign, name),
        )
        db.execute(
            """UPDATE arc_product_version SET revoked=now()
            WHERE campaign=%s AND (name=%s OR metadata#>>'{input,name}'=%s)
               AND revoked IS NULL""",
            (campaign, name, name),
        )


def describe(db, campaign, name, version=None):
    row = db.execute(
        """SELECT name,version,published,receipt,metadata FROM arc_product_version
        WHERE campaign=%s AND name=%s AND revoked IS NULL
        AND (%s::bigint IS NULL OR version=%s) ORDER BY version DESC LIMIT 1""",
        (campaign, identifier(name), version, version),
    ).fetchone()
    require(row, "product unavailable")
    return dict(
        name=name,
        version=row["version"],
        published=row["published"].isoformat(),
        receipt=row["receipt"],
        **row["metadata"],
    )


def load(db, campaign, meta):
    if "input" in meta:
        row = db.execute(
            """SELECT a.data FROM arc_product_run r
            JOIN arc_artifact a ON a.digest=r.digest
            WHERE r.campaign=%s AND r.name=%s AND r.id=%s AND r.digest=%s""",
            (campaign, meta["name"], meta["run"], meta["digest"]),
        ).fetchone()
        require(
            row and digest(bytes(row["data"])) == meta["digest"],
            "refresh output unavailable",
        )
        return table(bytes(row["data"]), meta)
    item, raw = source(db, campaign, meta["output_id"])
    require(all(meta[k] == v for k, v in item.items()), "product source changed")
    return table(raw, meta)


def changes(left, right, key):
    require(key, "comparison requires a row key")

    def index(rows):
        return {tuple(row[k] for k in key): row for row in rows}

    a, b = index(left), index(right)
    return [
        {"before": a.get(k), "after": b.get(k)}
        for k in sorted(a.keys() | b.keys())
        if a.get(k) != b.get(k)
    ]


def predicates(meta, filters):
    ops = {k: getattr(operator, k) for k in ("eq", "ne", "lt", "le", "gt", "ge")}
    columns = {c["name"]: c for c in meta["columns"]}
    tests = []
    for item in filters:
        key, op, value = item["column"], item["op"], item["value"]
        col = columns.get(key)
        require(col and valid(value, col), "invalid filter field or type")
        require(
            op in ("eq", "ne") or col["type"] in ("integer", "number"),
            "expected numeric column",
        )
        tests.append((key, ops[op], value))
    return tests


def read(db, campaign, tool, args):
    from .mcp import registry

    require(tool in registry.PRODUCT_READS)
    registry.validate(registry.TOOLS[tool][2]["inputSchema"], args)
    if tool == "data.status":
        from .product_jobs import status

        return {"refresh": status(db, campaign, identifier(args["name"]))}
    if tool == "data.list":
        rows = db.execute(
            """SELECT DISTINCT ON (name) name,version,published,metadata->'row_count' AS row_count
            FROM arc_product_version WHERE campaign=%s AND revoked IS NULL AND name>%s
            ORDER BY name,version DESC LIMIT 26""",
            (campaign, args.get("after", "")),
        ).fetchall()
        return {
            "items": [dict(r, published=r["published"].isoformat()) for r in rows[:25]],
            "next_after": rows[24]["name"] if len(rows) > 25 else None,
        }
    name = identifier(args["name"])
    if tool == "data.versions":
        rows = db.execute(
            """SELECT version,published,metadata->'row_count' AS row_count,
                    metadata->'schema_version' AS schema_version FROM arc_product_version
            WHERE campaign=%s AND name=%s AND revoked IS NULL AND version<%s
            ORDER BY version DESC LIMIT 26""",
            (campaign, name, args.get("before", 2**63 - 1)),
        ).fetchall()
        return {
            "items": [dict(r, published=r["published"].isoformat()) for r in rows[:25]],
            "next_before": rows[24]["version"] if len(rows) > 25 else None,
        }
    meta = describe(db, campaign, name, args.get("version"))
    if tool == "data.describe":
        return {"product": meta}
    tests = predicates(meta, args.get("filters", []))
    fields = args.get("columns", [c["name"] for c in meta["columns"]])
    require(
        len(set(fields)) == len(fields)
        and set(fields) <= {c["name"] for c in meta["columns"]},
        "invalid projection",
    )
    total = meta["row_count"]
    if tool == "data.compare":
        require("snapshot" not in meta, "snapshot comparison unavailable")
        previous = describe(db, campaign, name, args["from_version"])
        require(
            meta["schema_version"] == previous["schema_version"], "incompatible schema"
        )
        rows = changes(
            load(db, campaign, previous), load(db, campaign, meta), meta["key"]
        )
        total = len(rows)
    binding = {
        "campaign": campaign,
        "tool": tool,
        "receipt": meta["receipt"],
        "columns": args.get("columns"),
        "previous": args.get("from_version"),
    }

    if tests:
        binding["filters"] = args["filters"]

    def cursor(offset):
        return str(offset) + "." + digest(encode([binding, offset]))

    start = 0
    if "cursor" in args:
        start = int(args["cursor"].split(".")[0])
        require(
            "version" in args
            and 0 <= start < total
            and args["cursor"] == cursor(start),
            "expired cursor",
        )
    if "snapshot" in meta:
        from . import product_snapshots

        window = product_snapshots.window(db, campaign, meta, start)
    elif tool == "data.compare":
        window = rows[start:]
    else:
        window = load(db, campaign, meta)[start:]
    page = []
    size = 0
    end = start
    for row in window:
        if all(row[k] is not None and op(row[k], value) for k, op, value in tests):
            result = (
                row if tool == "data.compare" else {key: row[key] for key in fields}
            )
            size += len(encode(result)) + 1
            if size > MAX_PAGE:
                break
            page.append(result)
        end += 1
        if len(page) == 50:
            break
    # A page may have been revoked during storage I/O.
    describe(db, campaign, name, meta["version"])
    return {
        "version": meta["version"],
        "rows": page,
        "next_cursor": cursor(end) if end < total else None,
    }


def dashboard(db, query):
    args = dict(query)
    tool = args.pop("tool")
    campaign = args.pop("campaign")
    for k in ("before", "version", "from_version"):
        if k in args:
            args[k] = int(args[k])
    if "columns" in args:
        args["columns"] = args["columns"].split(",")
    return read(db, campaign, tool, args)


def migrate_permissions(db):
    db.execute("""CREATE TABLE IF NOT EXISTS arc_product_grant (
        campaign text REFERENCES arc_campaign NOT NULL, name text NOT NULL,
        review text NOT NULL, spec jsonb NOT NULL, expires timestamptz NOT NULL,
        PRIMARY KEY(campaign,name)
    )""")


def delegate(db, campaign, spec, review):
    packet = publish(db, campaign, spec)
    require(packet["review"] == review, "review changed")
    name = spec["name"]
    with db.transaction():
        lock(db, campaign, name)
        last = db.execute(
            "SELECT version,revoked FROM arc_product_version WHERE campaign=%s AND name=%s ORDER BY version DESC LIMIT 1",
            (campaign, name),
        ).fetchone()
        require(
            (last["version"] if last else 0) == spec["expected_latest"]
            and (not last or not last["revoked"]),
            "latest version changed",
        )
        db.execute(
            """INSERT INTO arc_product_grant VALUES (%s,%s,%s,%s,now()+interval '24 hours')
            ON CONFLICT(campaign,name) DO UPDATE SET review=excluded.review,spec=excluded.spec,expires=excluded.expires""",
            (campaign, name, review, Jsonb(spec)),
        )
    return {"name": name, "review": review}


def pending(db, campaign):
    return {
        "items": db.execute(
            """SELECT name,review,spec->'output_id' AS output_id,expires::text
        FROM arc_product_grant WHERE campaign=%s AND expires>clock_timestamp()
        ORDER BY expires LIMIT 32""",
            (campaign,),
        ).fetchall()
    }


def release(db, campaign, review, operation):
    with db.transaction():
        item = db.execute(
            "SELECT name FROM arc_product_grant WHERE campaign=%s AND review=%s",
            (campaign, review),
        ).fetchone()
        require(item, "no matching delegation")
        lock(db, campaign, item["name"])
        grant = db.execute(
            """DELETE FROM arc_product_grant WHERE campaign=%s AND name=%s AND review=%s
                AND expires>clock_timestamp() RETURNING spec""",
            (campaign, item["name"], review),
        ).fetchone()
        require(grant, "delegation expired")
        result = publish(db, campaign, grant["spec"], review, operation=operation)
        return {key: result[key] for key in ("name", "version", "receipt")}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("campaign")
    parser.add_argument("manifest", type=Path)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--confirm")
    group.add_argument("--delegate", metavar="REVIEW")
    group.add_argument("--withdraw", metavar="REVIEW")
    group.add_argument("--revoke", metavar="LATEST_RECEIPT")
    args = parser.parse_args()
    spec = parse(args.manifest.read_bytes())
    with connect() as db:
        if args.delegate:
            print(json.dumps(delegate(db, args.campaign, spec, args.delegate)))
            return
        if args.withdraw:
            require(
                db.execute(
                    "DELETE FROM arc_product_grant WHERE campaign=%s AND name=%s AND review=%s",
                    (args.campaign, spec["name"], args.withdraw),
                ).rowcount,
                "no matching delegation",
            )
            return
        if args.revoke:
            revoke(db, args.campaign, spec["name"], args.revoke)
            return
        if "snapshot" in spec:
            from . import product_snapshots

            result = product_snapshots.publish(db, args.campaign, spec, args.confirm)
        else:
            result = publish(db, args.campaign, spec, args.confirm)
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
