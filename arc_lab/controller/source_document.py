"""Import one read-only source via the authenticated Unix campaign adapter."""

import json
import re
import uuid
from urllib.parse import urlsplit

from psycopg.types.json import Jsonb

from . import agent_env, chat, control, data_jobs, storage


def decode(document, key):
    if not 0 < len(document.encode()) <= 32768:
        raise ValueError
    fields = {}
    for line in document.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        name, sep, value = line.partition("=")
        if not sep or name in fields or not value:
            raise ValueError
        if value.startswith('"'):
            value = json.loads(value)
        if not isinstance(value, str) or not value or "\x00" in value:
            raise ValueError
        fields[name] = value

    if set(fields) == {"HTTPS_URL", "BEARER_TOKEN"}:
        u = urlsplit(fields["HTTPS_URL"])
        if (
            u.scheme != "https"
            or not u.hostname
            or u.username is not None
            or u.query
            or u.fragment
            or u.netloc.endswith(":")
        ):
            raise ValueError
        host, port = u.hostname, u.port or 443
        if not re.fullmatch(r"/[a-zA-Z0-9_./-]{1,500}", u.path):
            raise ValueError
        value = fields["BEARER_TOKEN"]
        description = "HTTPS path " + u.path
    else:
        host = fields.pop("PGHOST")
        port = int(fields.pop("PGPORT", "5432"))
        value = fields.pop("PGPASSWORD")
        if not {"PGUSER", "PGDATABASE"} <= fields.keys() <= {
            "PGUSER",
            "PGDATABASE",
            "PGTABLE",
            "PGSCHEMA",
        } or not all(
            re.fullmatch("[a-zA-Z_][a-zA-Z0-9_]{0,62}", x) for x in fields.values()
        ):
            raise ValueError
        description = f"PostgreSQL database {fields['PGDATABASE']}, user {fields['PGUSER']}, schema {fields.get('PGSCHEMA', 'public')}"
        if "PGTABLE" in fields:
            description += ", table " + fields["PGTABLE"]
    if not 0 < port < 65536 or not re.fullmatch("[a-zA-Z0-9.:-]{1,253}", host):
        raise ValueError
    if ":" in host:
        host = f"[{host}]"
    instruction = f"Use {key} to connect to {host}:{port}. {description}"
    plan = data_jobs.parse(instruction)
    if not plan:
        raise ValueError
    return instruction, plan, value


def receipt(db, name, rid):
    row = db.execute(
        """SELECT state,notice FROM arc_dataset_job WHERE campaign=%s
        AND request=%s AND audience=%s""",
        (name, rid, chat.audience()),
    ).fetchone()
    if not row:
        raise PermissionError
    return row


def submit(db, data):
    """Called inside the adapter's transaction with the matching account and campaign locked."""
    name, rid = data["campaign"], data["request"]
    campaign = db.execute(
        "SELECT * FROM arc_campaign WHERE name=%s FOR NO KEY UPDATE", (name,)
    ).fetchone()
    if (
        not agent_env.enabled()
        or campaign["identity_hold"]
        or campaign["desired"] != "paused"
        or campaign["activity"] in ("queued", "draining")
        or control.active(db, name)
        or campaign["revision"] != int(data["revision"])
    ):
        raise PermissionError
    key = "DATA_READER_" + uuid.UUID(rid).hex[:16].upper()
    body, plan, value = decode(data["document"], key)
    agent_env.command(db, dict(action="create", name=key, value=value))
    db.execute(
        """INSERT INTO arc_dataset_job(request,campaign,revision,plan,state,audience,instruction)
        VALUES(%s,%s,%s,%s,'queued',%s,%s)""",
        (rid, name, campaign["revision"], Jsonb(plan), chat.audience(), body),
    )
    storage.audit(
        db,
        rid,
        name,
        "source_file",
        "unix-assistant",
        "Read campaign dataset",
        {"key": key},
    )
    return receipt(db, name, rid)
