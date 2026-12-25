"""Workspace-local encrypted environment. No value-bearing dashboard responses."""

import json
import os
import re
import uuid

from .storage import encode

LOCK = 12401658
RESERVED = re.compile(
    r"^(?:ARC_|CODEX|OPENAI|LD_|DYLD_|PYTHON|BASH|GIT_|NODE_|SSL_|CURL_|"
    r"GLIBC_|OPENSSL|SSLKEYLOG|DYLD_|ZSH|ENVIRONMENT|KRB5|RUST|CARGO|GCONV_|LC_|XDG_|SSH_|PERL|RUBY|JAVA_|NPM_|PIP_|ZDOT|GLOB|"
    r"TMP|BUNDLE_|REQUESTS_|HTTP_|HTTPS_|ALL_PROXY|NO_PROXY|LANG|HOSTNAME|"
    r"SHELLOPTS|ENV$|PATH$|HOME$|SHELL$|USER$|LOGNAME$|CDPATH$|PWD$|OLDPWD$|"
    r"SHLVL$|PAGER$|IFS$|TERM$|TZ$|PS[0-9]$|PROMPT_COMMAND$|EDITOR$|VISUAL$|MAIL|_+)"
)


def enabled():
    return (
        os.getenv("ARC_ROUTED") == "1"
        and os.getenv("ARC_MCP_HOST")
        and os.getenv("ARC_WORKSPACE_TRANSPORT") == "mounted-v1"
        and bool(os.getenv("ARC_ENV_KEY_V1"))
    )


def valid(name):
    return (
        isinstance(name, str)
        and re.fullmatch("[A-Z][A-Z0-9_]{0,63}", name)
        and not RESERVED.match(name)
    )


def cipher():
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    if not enabled():
        raise ValueError("Agent secrets are unavailable.")
    return AESGCM(bytes.fromhex(os.environ["ARC_ENV_KEY_V1"]))


def context(row):
    return encode(
        [
            "arc-env-v1",
            os.environ["ARC_MCP_HOST"],
            str(row["id"]),
            row["name"],
            row["version"],
        ]
    )


def inventory(db):
    rows = db.execute("""SELECT s.id::text AS id, s.name, s.version,
        s.changed::text AS changed, ARRAY(SELECT campaign FROM arc_secret_grant
        g WHERE secret=s.id AND EXISTS(SELECT 1 FROM arc_campaign c WHERE c.name=g.campaign
        AND (c.desired<>'stopped' OR EXISTS(SELECT 1 FROM arc_work w WHERE w.campaign=c.name
        AND w.state NOT IN ('finished','failed')))) ORDER BY campaign) AS campaigns
        FROM arc_secret s ORDER BY s.name""").fetchall()
    hosts = db.execute(
        "SELECT name,external_hosts FROM arc_campaign WHERE external_hosts <> '[]'"
    ).fetchall()
    return {"secrets": rows, "hosts": {r["name"]: r["external_hosts"] for r in hosts}}


def command(db, data):
    if not enabled() or type(data) is not dict:
        raise ValueError("Agent secrets are unavailable.")
    action = data.get("action")
    if action == "list":
        return inventory(db)
    with db.transaction():
        db.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK,))
        if action == "create":
            if not valid(data.get("name")):
                raise ValueError("Use an uppercase, non-reserved environment name.")
            row = dict(id=str(uuid.uuid4()), name=data["name"], version=1)
        elif action in ("replace", "delete"):
            row = db.execute(
                """SELECT id,name,version FROM arc_secret
                WHERE id=%s AND version=%s FOR UPDATE""",
                (str(uuid.UUID(data["id"])), int(data["version"])),
            ).fetchone()
            if not row:
                raise ValueError("Secret changed. Reopen and try again.")
            # Permanently stopped campaigns have no Configure action.
            db.execute(
                """DELETE FROM arc_secret_grant g USING arc_campaign c
                WHERE g.secret=%s AND c.name=g.campaign AND c.desired='stopped'
                AND NOT EXISTS(SELECT 1 FROM arc_work w WHERE w.campaign=c.name
                    AND w.state NOT IN ('finished','failed'))""",
                (row["id"],),
            )
            if db.execute(
                "SELECT 1 FROM arc_secret_grant WHERE secret=%s", (row["id"],)
            ).fetchone():
                raise ValueError(
                    "Remove this key from its campaigns before changing it."
                )
            if action == "replace":
                row["version"] += 1
        else:
            raise ValueError("Unknown secret action.")
        if action == "delete":
            db.execute("DELETE FROM arc_secret WHERE id=%s", (row["id"],))
        else:
            value = data.get("value")
            if (
                not isinstance(value, str)
                or not value
                or "\0" in value
                or len(value.encode()) > 8192
            ):
                raise ValueError("Enter 1 to 8192 bytes without NUL.")
            nonce = os.urandom(12)
            sealed = nonce + cipher().encrypt(nonce, value.encode(), context(row))
            db.execute(
                """INSERT INTO arc_secret(id,name,version,sealed) VALUES(%s,%s,%s,%s)
                ON CONFLICT(id) DO UPDATE SET version=excluded.version,
                sealed=excluded.sealed,changed=now()""",
                (row["id"], row["name"], row["version"], sealed),
            )
        db.execute(
            """INSERT INTO arc_secret_event(actor,action,secret,version)
            VALUES(%s,%s,%s,%s)""",
            (os.environ["ARC_MCP_HOST"], action, row["id"], row["version"]),
        )
        return inventory(db)


def bind(db, campaign, items, hosts=None):
    # control.change already holds the campaign lock and requires paused + drained.
    if not enabled() or type(items) is not list or len(items) > 16:
        raise ValueError("Select at most 16 agent secrets.")
    db.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK,))
    db.execute("DELETE FROM arc_secret_grant WHERE campaign=%s", (campaign,))
    for item in items:
        if type(item) is not dict or set(item) != {"id", "version"}:
            raise ValueError("Invalid secret reference.")
        if not db.execute(
            """INSERT INTO arc_secret_grant(campaign,secret)
            SELECT %s,id FROM arc_secret WHERE id=%s AND version=%s RETURNING secret""",
            (campaign, str(uuid.UUID(item["id"])), int(item["version"])),
        ).fetchone():
            raise ValueError("Secret changed. Reopen and try again.")
    if hosts is not None:
        from .egress import validate
        from psycopg.types.json import Jsonb

        db.execute(
            "UPDATE arc_campaign SET external_hosts=%s WHERE name=%s",
            (Jsonb(validate(hosts)), campaign),
        )
    resolve(db, campaign)


def resolve(db, campaign):
    rows = db.execute(
        """SELECT s.* FROM arc_secret s JOIN arc_secret_grant g
        ON g.secret=s.id WHERE g.campaign=%s ORDER BY s.name""",
        (campaign,),
    ).fetchall()
    values = {}
    for row in rows:
        blob = bytes(row["sealed"])
        if not valid(row["name"]):
            raise ValueError("Reserved environment name.")
        values[row["name"]] = (
            cipher().decrypt(blob[:12], blob[12:], context(row)).decode()
        )
    if len(json.dumps(values).encode()) > 27000:
        raise ValueError("Selected environment exceeds the turn limit.")
    return values


MESSAGES = {
    "Use an uppercase, non-reserved environment name.",
    "Secret changed. Reopen and try again.",
    "Remove this key from its campaigns before changing it.",
    "Enter 1 to 8192 bytes without NUL.",
}
